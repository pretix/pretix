#
# This file is part of pretix (Community Edition).
#
# Copyright (C) 2014-2020  Raphael Michel and contributors
# Copyright (C) 2020-today pretix GmbH and contributors
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General
# Public License as published by the Free Software Foundation in version 3 of the License.
#
# ADDITIONAL TERMS APPLY: Pursuant to Section 7 of the GNU Affero General Public License, additional terms are
# applicable granting you additional permissions and placing additional restrictions on your usage of this software.
# Please refer to the pretix LICENSE file to obtain the full terms applicable to this work. If you did not receive
# this file, see <https://pretix.eu/about/en/license>.
#
# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU Affero General Public License for more
# details.
#
# You should have received a copy of the GNU Affero General Public License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.
#

# This file is based on an earlier version of pretix which was released under the Apache License 2.0. The full text of
# the Apache License 2.0 can be obtained at <http://www.apache.org/licenses/LICENSE-2.0>.
#
# This file may have since been changed and any changes are released under the terms of AGPLv3 as described above. A
# full history of changes and contributors is available at <https://github.com/pretix/pretix>.
#
# This file contains Apache-licensed contributions copyrighted by: Jakob Schnell
#
# Unless required by applicable law or agreed to in writing, software distributed under the Apache License 2.0 is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations under the License.

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection, connections, transaction
from django.test import Client, RequestFactory
from django.utils.timezone import now
from django_scopes import scope, scopes_disabled
from stripe import Charge, PaymentIntent, error

from pretix.base.models import (
    Event, Order, OrderPayment, OrderRefund, Organizer, Quota, Team, User,
)
from pretix.base.payment import PaymentException
from pretix.plugins.stripe.models import ReferencedStripeObject
from pretix.plugins.stripe.payment import StripeCC


@pytest.fixture
def env(db):
    o = Organizer.objects.create(name='Dummy', slug='dummy')
    with scope(organizer=o):
        event = Event.objects.create(
            organizer=o, name='Dummy', slug='dummy',
            date_from=now(), live=True
        )
        event.settings.set('payment_stripe_publishable_key', 'nokey')
        o1 = Order.objects.create(
            code='FOOBAR', event=event, email='dummy@dummy.test',
            status=Order.STATUS_PENDING,
            datetime=now(), expires=now() + timedelta(days=10),
            total=Decimal('13.37'),
            sales_channel=o.sales_channels.get(identifier="web"),
        )
        yield event, o1


@pytest.fixture(autouse=True)
def no_messages(monkeypatch):
    # Patch out template rendering for performance improvements
    monkeypatch.setattr("django.contrib.messages.api.add_message", lambda *args, **kwargs: None)


@pytest.fixture
def factory():
    return RequestFactory()


class MockedRefunds:
    pass


class MockedCharge:
    status = ''
    paid = False
    id = 'ch_123345345'
    refunds = MockedRefunds()

    def __str__(self):
        return json.dumps({
            'id': self.id,
            'status': self.status,
            'paid': self.paid,
        })

    def refresh(self):
        pass


class MockedAppleDomain:
    livemode = True


def apple_domain_create(**kwargs):
    return MockedAppleDomain()


@pytest.fixture
def card_attempt(env):
    event, order = env
    event.plugins = 'pretix.plugins.stripe'
    event.save()
    event.settings.set('payment_stripe__enabled', True)
    payment = order.payments.create(provider='stripe', amount=order.total, state=OrderPayment.PAYMENT_STATE_CREATED)
    return event, order, payment


def intent(status):
    return PaymentIntent.construct_from({
        'id': 'pi_test', 'status': status, 'amount': 1337, 'currency': 'eur',
        'latest_charge': {'id': 'ch_test', 'paid': True} if status == 'succeeded' else None,
        'next_action': {'type': 'use_stripe_sdk'} if status == 'requires_action' else None,
    }, None)


@pytest.fixture
def card_request(factory, mocker):
    req = factory.post('/', {'stripe_card_payment_method_id': 'pm_test'})
    req.session = {}
    mocker.patch('stripe.PaymentIntent.create', return_value=intent('requires_confirmation'))
    mocker.patch('stripe.PaymentIntent.confirm', return_value=intent('succeeded'))
    mocker.patch('stripe.PaymentIntent.retrieve', side_effect=error.APIConnectionError('Offline'))
    mocker.patch('stripe.PaymentIntent.cancel', return_value=intent('canceled'))
    mocker.patch.object(Order, 'send_mail')
    return req


def execute(card_attempt, req):
    event, order, payment = card_attempt
    provider = StripeCC(event)
    assert provider.checkout_prepare(req, {})
    result = provider.execute_payment(req, payment)
    payment.refresh_from_db()
    order.refresh_from_db()
    return result


def sca(payment):
    order = payment.order
    return f'/dummy/dummy/stripe/sca/{order.code}/{order.tagged_secret("plugins:stripe")}/{payment.pk}/'


def change(client, order):
    return client.post(f'/dummy/dummy/order/{order.code}/{order.secret}/pay/change', {
        'payment': 'stripe', 'stripe_card_payment_method_id': 'pm_new',
    })


def webhook(client, status='succeeded', reference='pi_test'):
    payload = {'type': f'payment_intent.{status}', 'data': {'object': {'object': 'payment_intent', 'id': reference}}}
    if reference != 'pi_test':
        payload['data']['object']['metadata'] = PaymentIntent.create.call_args.kwargs['metadata']
    return client.post('/dummy/dummy/stripe/webhook/', payload, content_type='application/json')


def charge(event, refunded=False):
    refunds = [{'id': 're_test', 'amount': 1337, 'status': 'succeeded'}] if refunded else []
    return Charge.construct_from({
        'id': 'ch_test', 'status': 'succeeded', 'metadata': {'event': str(event.pk)},
        'payment_intent': intent('succeeded'), 'amount_refunded': 1337 if refunded else 0,
        'refunds': {'total_count': len(refunds), 'data': refunds}, 'dispute': None,
    }, None)


@pytest.fixture
def lost(card_attempt, card_request):
    PaymentIntent.confirm.side_effect = error.APIConnectionError('Lost confirmation')
    execute(card_attempt, card_request)
    payment = card_attempt[2]
    assert payment.state == OrderPayment.PAYMENT_STATE_PENDING
    assert payment.info_data['id'] == 'pi_test'
    Order.send_mail.assert_not_called()
    PaymentIntent.confirm.side_effect = None
    return card_attempt


@pytest.mark.parametrize('currency,amount', [('EUR', 1337), ('JPY', 13)])
def test_perform_success(card_attempt, card_request, currency, amount, mocker):
    event, order, payment = card_attempt
    PaymentIntent.create.return_value.update({'amount': amount, 'currency': currency.lower()})
    event.currency = currency
    event.save()
    mocker.patch.object(StripeCC, 'is_moto', return_value=True)
    mocker.patch.object(StripeCC, 'api_kwargs', new_callable=mocker.PropertyMock, side_effect=lambda: {'stripe_account': 'acct_test'})
    mocker.patch.object(StripeCC, '_connect_kwargs', return_value={'application_fee_amount': 1})

    def confirm(intent_id, **options):
        payment.refresh_from_db()
        assert payment.state == OrderPayment.PAYMENT_STATE_PENDING
        assert payment.info_data['id'] == intent_id == 'pi_test'
        assert ReferencedStripeObject.objects.get(reference=intent_id).payment_id == payment.pk
        created = PaymentIntent.create.call_args.kwargs
        assert created['confirm'] is False and 'return_url' not in created and options['return_url']
        assert created['amount'] == amount and created['currency'] == currency.lower()
        assert created['payment_method'] == 'pm_test' and created['idempotency_key'] != options['idempotency_key']
        assert created['stripe_account'] == options['stripe_account'] == 'acct_test'
        assert created['application_fee_amount'] == 1 and 'application_fee_amount' not in options
        assert 'payment_method_options' not in created and options['payment_method_options']['card']['moto']
        return intent('succeeded')

    PaymentIntent.confirm.side_effect = confirm
    execute(card_attempt, card_request)
    assert order.status == Order.STATUS_PAID


def test_quota_exceeded_after_confirmation(card_attempt, card_request, mocker):
    mocker.patch.object(OrderPayment, '_mark_paid_inner', side_effect=Quota.QuotaExceededException('Sold out'))
    with pytest.raises(PaymentException, match='Sold out'):
        execute(card_attempt, card_request)
    card_attempt[2].refresh_from_db()
    assert card_attempt[2].state == OrderPayment.PAYMENT_STATE_CONFIRMED
    assert card_attempt[1].status == Order.STATUS_PENDING


@pytest.mark.parametrize('webhook_first', [False, True])
def test_card_declined_during_confirmation(card_attempt, card_request, webhook_first, client, mocker):
    _, order, payment = card_attempt
    if webhook_first:
        # Deliver the webhook after Stripe responds but before the local error handler.
        original = StripeCC._fail_stripe_request

        def fail(provider, payment, message):
            PaymentIntent.retrieve.side_effect = [intent('requires_payment_method')]
            webhook(client, 'payment_failed')
            return original(provider, payment, message)

        mocker.patch.object(StripeCC, '_fail_stripe_request', fail)
    PaymentIntent.confirm.side_effect = error.CardError('Declined', 'card', 'card_declined')
    with pytest.raises(PaymentException, match='Declined'):
        execute(card_attempt, card_request)
    payment.refresh_from_db()
    assert payment.state == OrderPayment.PAYMENT_STATE_FAILED and order.status == Order.STATUS_PENDING
    Order.send_mail.assert_called_once()


@pytest.mark.parametrize('operation', ['create', 'confirm'])
def test_interrupted_payment(card_attempt, card_request, client, operation):
    event, order, payment = card_attempt
    call = getattr(PaymentIntent, operation)
    call.side_effect = SystemExit
    with pytest.raises(SystemExit):
        execute(card_attempt, card_request)
    call.side_effect = None
    payment.refresh_from_db()
    if operation == 'create':
        PaymentIntent.confirm.assert_not_called()
        execute(card_attempt, card_request)
    else:
        assert 'Confirm payment' in StripeCC(event).payment_pending_render(card_request, payment)
        PaymentIntent.retrieve.side_effect = [intent('requires_confirmation')]
        client.get(sca(payment))
        PaymentIntent.create.assert_called_once()
    assert call.call_args_list[0] == call.call_args_list[1]
    order.refresh_from_db()
    assert order.status == Order.STATUS_PAID


@pytest.mark.parametrize('late', [None, error.APIConnectionError('Lost'), error.CardError('Declined', 'card', 'card_declined')])
def test_change_during_create(card_attempt, card_request, late):
    _, order, payment = card_attempt

    def create(**params):
        if late:
            order.payments.update(state=OrderPayment.PAYMENT_STATE_PENDING, info=str(intent('requires_confirmation')))
            raise late
        order.payments.update(state=OrderPayment.PAYMENT_STATE_CANCELED)
        return intent('requires_confirmation')

    PaymentIntent.create.side_effect = create
    execute(card_attempt, card_request)
    assert payment.state == (OrderPayment.PAYMENT_STATE_PENDING if late else OrderPayment.PAYMENT_STATE_CANCELED)
    PaymentIntent.confirm.assert_not_called()
    Order.send_mail.assert_not_called()


@pytest.mark.parametrize('status', ['succeeded', 'requires_payment_method', 'canceled', 'requires_action', 'processing', 'requires_confirmation'])
@pytest.mark.parametrize('invalid', [False, True])
def test_reconcile_confirmation(card_attempt, card_request, status, invalid):
    _, order, payment = card_attempt
    PaymentIntent.confirm.side_effect = error.InvalidRequestError('Invalid', 'param') if invalid else error.APIConnectionError('Lost')
    current = intent(status)
    current.last_payment_error = None
    PaymentIntent.retrieve.side_effect = [current]
    execute(card_attempt, card_request)
    cancel = invalid and status == 'requires_confirmation'
    assert PaymentIntent.cancel.called == cancel
    if status == 'succeeded':
        assert order.status == Order.STATUS_PAID
    elif cancel or status in ('requires_payment_method', 'canceled'):
        assert payment.state == OrderPayment.PAYMENT_STATE_FAILED
        Order.send_mail.assert_called_once()
    else:
        assert payment.state == OrderPayment.PAYMENT_STATE_PENDING
        Order.send_mail.assert_not_called()


def test_lost_cancellation_response(card_attempt, card_request, client):
    PaymentIntent.confirm.side_effect = error.InvalidRequestError('Invalid', 'param')
    PaymentIntent.retrieve.side_effect = [intent('requires_confirmation'), intent('canceled')]
    PaymentIntent.cancel.side_effect = error.APIConnectionError('Lost')
    execute(card_attempt, card_request)
    assert card_attempt[2].state == OrderPayment.PAYMENT_STATE_PENDING
    Order.send_mail.assert_not_called()
    assert webhook(client, 'canceled').status_code == 200
    Order.send_mail.assert_called_once()


def test_resume_during_outage(lost, client, mocker):
    _, order, payment = lost
    message = mocker.patch('pretix.plugins.stripe.views.messages.error')
    assert client.get(sca(payment)).status_code == 302
    message.assert_called_once()
    PaymentIntent.retrieve.side_effect = [intent('succeeded')]
    client.get(sca(payment))
    order.refresh_from_db()
    assert order.status == Order.STATUS_PAID
    PaymentIntent.confirm.assert_called_once()


def test_recover_abandoned_confirmation(lost, client):
    _, order, payment = lost
    # Simulate a killed worker that could not clear its reservation.
    PaymentIntent.retrieve.side_effect = [intent('requires_confirmation'), intent('requires_confirmation')]
    for seconds, attempts in [(60, 1), (-1, 2)]:
        payment.info_data = {**payment.info_data, '_pretix_confirming': now().timestamp() + seconds}
        payment.save(update_fields=['info'])
        client.get(sca(payment))
        assert PaymentIntent.confirm.call_count == attempts
    first, retry = PaymentIntent.confirm.call_args_list
    assert first == retry
    order.refresh_from_db()
    assert order.status == Order.STATUS_PAID


@pytest.mark.parametrize('missing', [False, True])
def test_card_authentication_return(card_attempt, card_request, client, missing):
    _, order, payment = card_attempt
    actions = [intent('requires_action'), intent('requires_action')]
    for index, action in enumerate(actions):
        action.client_secret = 'secret'
        action.next_action.use_stripe_sdk = {'three_d_secure_2_source': f'src_{index}'}
    PaymentIntent.confirm.side_effect = [error.APIConnectionError('Lost') if missing else actions[0], actions[1], intent('succeeded')]
    execute(card_attempt, card_request)
    for action in actions:
        PaymentIntent.retrieve.side_effect = [action, intent('requires_confirmation')]
        assert client.get(sca(payment)).status_code == 200
        assert client.get(sca(payment) + 'return/').status_code == 200
    assert len({call.kwargs['idempotency_key'] for call in PaymentIntent.confirm.call_args_list}) == 3
    order.refresh_from_db()
    assert order.status == Order.STATUS_PAID


@pytest.mark.parametrize('change_to', ['paid', 'canceled', 'payment_canceled', 'partial', 'disabled', 'amount', 'currency'])
def test_changed_order_during_lookup(lost, client, change_to):
    event, order, payment = lost
    if change_to == 'disabled':
        event.settings.set('payment_stripe__enabled', False)

    def retrieve(*args, **kwargs):
        if change_to == 'payment_canceled':
            OrderPayment.objects.filter(pk=payment.pk).update(state=OrderPayment.PAYMENT_STATE_CANCELED)
        elif change_to == 'canceled':
            Order.objects.filter(pk=order.pk).update(status=Order.STATUS_CANCELED)
        elif change_to in ('amount', 'currency'):
            original = intent('requires_confirmation')
            original[change_to] = 2000 if change_to == 'amount' else 'usd'
            return original
        elif change_to != 'disabled':
            order.payments.create(provider='manual', amount=5 if change_to == 'partial' else order.total).confirm()
        return intent('requires_confirmation')

    PaymentIntent.retrieve.side_effect = retrieve
    client.get(sca(payment))
    PaymentIntent.confirm.assert_called_once()  # Only the original request.
    if change_to in ('partial', 'disabled', 'amount', 'currency'):
        payment.refresh_from_db()
        assert payment.state == OrderPayment.PAYMENT_STATE_CANCELED
        Order.send_mail.assert_not_called()


@pytest.mark.parametrize('partial', [False, True])
def test_pending_blocks_retry_until_webhook(lost, client, mocker, partial):
    event, order, payment = lost
    if partial:
        order.payments.create(provider='manual', amount=5).confirm()
    change(client, order)
    assert order.payments.count() == (2 if partial else 1)
    assert order.payments.filter(provider='stripe').get() == payment
    PaymentIntent.retrieve.reset_mock()
    webhook(client, reference='pi_other')
    PaymentIntent.retrieve.assert_not_called()
    PaymentIntent.retrieve.side_effect = [intent('requires_action'), intent('succeeded'), intent('succeeded')]
    mocker.patch('stripe.Charge.retrieve', return_value=charge(event))
    assert webhook(client, 'requires_action').status_code == 200
    for _ in range(2):
        assert webhook(client).status_code == 200
    order.refresh_from_db()
    assert order.status == Order.STATUS_PAID
    Order.send_mail.assert_called_once()


@pytest.mark.skipif(connection.vendor != 'postgresql', reason='Requires PostgreSQL row locks')
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize('stage', ['confirm', 'retrieve', 'cancel'])
def test_concurrent_manual_payment(card_attempt, card_request, client, mocker, stage):
    event, order, payment = card_attempt
    order.positions.create(item=event.items.create(name='Ticket', default_price=order.total), price=order.total, positionid=1)
    mocker.patch.object(StripeCC, 'payment_form_render', return_value='')
    admin = Client()
    user = User.objects.create_user('admin@example.org', 'test')
    team = Team.objects.create(organizer=event.organizer, all_event_permissions=True, all_organizer_permissions=True)
    team.members.add(user)
    team.limit_events.add(event)
    admin.force_login(user)
    token = team.tokens.create(name='test').token

    @scopes_disabled()
    def concurrent_request():
        try:
            # A different connection must be able to lock all three rows during Stripe I/O.
            with transaction.atomic():
                for obj in (order, payment, event):
                    type(obj).objects.select_for_update(nowait=True, of=('self',)).get(pk=obj.pk)
            response = admin.post(f'/control/event/dummy/dummy/orders/{order.code}/transition', {
                'amount': str(order.total), 'payment_date': now().date().isoformat(), 'status': 'p',
            })
            assert response.status_code == 302
            response = Client().post(f'/api/v1/organizers/dummy/events/dummy/orders/{order.code}/mark_paid/',
                                     HTTP_AUTHORIZATION=f'Token {token}')
            assert response.status_code == 400
            assert 'pending' in response.json()['detail']
            assert not order.payments.filter(provider='manual').exists()
            if stage == 'confirm':
                assert Client().get(sca(payment)).status_code == 302
                PaymentIntent.confirm.assert_called_once()
                assert webhook(Client()).status_code == 200
                assert order.payments.get().state == OrderPayment.PAYMENT_STATE_CONFIRMED
        finally:
            connections.close_all()

    def stripe_call(*args, **kwargs):
        assert not connection.in_atomic_block
        assert getattr(PaymentIntent, stage).call_count == 1
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(concurrent_request).result(timeout=10)
        return intent('canceled' if stage == 'cancel' else 'succeeded')

    PaymentIntent.retrieve.side_effect = [intent('requires_confirmation'), intent('succeeded')]
    mocker.patch('stripe.Charge.retrieve', return_value=charge(event))
    if stage == 'retrieve':
        PaymentIntent.confirm.side_effect = error.APIConnectionError('Lost response')
    elif stage == 'cancel':
        PaymentIntent.confirm.return_value = intent('requires_action')
    getattr(PaymentIntent, stage).side_effect = stripe_call
    execute(card_attempt, card_request)
    if stage == 'cancel':
        change(client, order)
        payment.refresh_from_db()
        assert payment.state == OrderPayment.PAYMENT_STATE_CANCELED
        assert order.payments.count() == 2
    else:
        assert order.status == Order.STATUS_PAID
        Order.send_mail.assert_called_once()


@pytest.mark.parametrize('offline', [False, True])
def test_switch_during_authentication(card_attempt, card_request, client, mocker, offline):
    event, order, payment = card_attempt
    order.positions.create(item=event.items.create(name='Ticket', default_price=order.total), price=order.total, positionid=1)
    mocker.patch.object(StripeCC, 'payment_form_render', return_value='')
    PaymentIntent.confirm.return_value = intent('requires_action')
    execute(card_attempt, card_request)
    if offline:
        PaymentIntent.cancel.side_effect = error.APIConnectionError('Lost')
    change(client, order)
    PaymentIntent.cancel.assert_called_once()
    payment.refresh_from_db()
    assert payment.state == (OrderPayment.PAYMENT_STATE_PENDING if offline else OrderPayment.PAYMENT_STATE_CANCELED)
    assert order.payments.count() == (1 if offline else 2)
    PaymentIntent.retrieve.side_effect = [intent('canceled')]
    assert webhook(client, 'canceled').status_code == 200
    payment.refresh_from_db()
    assert payment.state == OrderPayment.PAYMENT_STATE_CANCELED
    Order.send_mail.assert_not_called()


def test_refund_lookup_retry(lost, card_request, client, mocker):
    event, order, payment = lost
    PaymentIntent.retrieve.side_effect = [intent('succeeded'), intent('succeeded')]
    mocker.patch('stripe.Charge.retrieve', side_effect=[error.APIConnectionError('Offline'), charge(event, True)])
    assert webhook(client).status_code == 500
    assert webhook(client).status_code == 200
    payment.refresh_from_db()
    assert payment.refunds.get().amount == payment.amount
    assert 'Confirm payment' not in StripeCC(event).payment_pending_render(card_request, payment)
    Order.send_mail.assert_not_called()


@pytest.mark.parametrize('refunded', [False, True])
def test_webhook_before_confirmation_response(card_attempt, card_request, client, mocker, refunded):
    event, order, payment = card_attempt
    PaymentIntent.retrieve.side_effect = [intent('succeeded')]
    mocker.patch('stripe.Charge.retrieve', return_value=charge(event, refunded))

    def confirm(*args, **kwargs):
        assert webhook(client).status_code == 200
        return intent('succeeded' if refunded else 'processing')

    PaymentIntent.confirm.side_effect = confirm
    execute(card_attempt, card_request)
    assert order.status == (Order.STATUS_PENDING if refunded else Order.STATUS_PAID)
    assert Order.send_mail.call_count == (0 if refunded else 1)


@pytest.mark.parametrize('new_attempt', [False, True])
def test_payment_starts_during_method_change(card_attempt, client, mocker, new_attempt):
    _, order, payment = card_attempt
    if new_attempt:
        payment.state = OrderPayment.PAYMENT_STATE_FAILED
        payment.save()

    def start_payment(*args, **kwargs):
        if new_attempt:
            order.payments.create(provider='stripe', amount=order.total, state=OrderPayment.PAYMENT_STATE_PENDING)
        else:
            OrderPayment.objects.filter(pk=payment.pk).update(state=OrderPayment.PAYMENT_STATE_PENDING)
        return True

    mocker.patch.object(StripeCC, 'order_change_allowed', side_effect=start_payment)
    mocker.patch.object(StripeCC, 'payment_form_render', return_value='')
    assert change(client, order).status_code == 302
    assert order.payments.last().state == OrderPayment.PAYMENT_STATE_PENDING
    assert order.payments.count() == (2 if new_attempt else 1)


@pytest.mark.django_db
def test_perform_card_error(env, factory, monkeypatch):
    event, order = env

    def paymentintent_create(**kwargs):
        raise error.CardError(message='Foo', param='foo', code=100)

    monkeypatch.setattr("stripe.ApplePayDomain.create", apple_domain_create)
    monkeypatch.setattr("stripe.PaymentIntent.create", paymentintent_create)
    prov = StripeCC(event)
    req = factory.post('/', {
        'stripe_card_payment_method_id': 'pm_189fTT2eZvKYlo2CvJKzEzeu',
        'stripe_card_last4': '4242',
        'stripe_card_brand': 'Visa'
    })
    req.session = {}
    prov.checkout_prepare(req, {})
    assert 'payment_stripe_card_payment_method_id' in req.session
    with pytest.raises(PaymentException):
        payment = order.payments.create(
            provider='stripe', amount=order.total, state=OrderPayment.PAYMENT_STATE_CREATED
        )
        prov.execute_payment(req, payment)
    payment.refresh_from_db()
    assert payment.state == OrderPayment.PAYMENT_STATE_FAILED
    order.refresh_from_db()
    assert order.status == Order.STATUS_PENDING


@pytest.mark.django_db
def test_perform_stripe_error(env, factory, monkeypatch):
    event, order = env

    def paymentintent_create(**kwargs):
        assert kwargs['confirm'] is False
        raise error.APIConnectionError('Lost creation response')

    monkeypatch.setattr("stripe.ApplePayDomain.create", apple_domain_create)
    monkeypatch.setattr("stripe.PaymentIntent.create", paymentintent_create)
    prov = StripeCC(event)
    req = factory.post('/', {
        'stripe_card_payment_method_id': 'pm_189fTT2eZvKYlo2CvJKzEzeu',
        'stripe_card_last4': '4242',
        'stripe_card_brand': 'Visa'
    })
    req.session = {}
    prov.checkout_prepare(req, {})
    assert 'payment_stripe_card_payment_method_id' in req.session
    with pytest.raises(PaymentException):
        payment = order.payments.create(
            provider='stripe', amount=order.total, state=OrderPayment.PAYMENT_STATE_CREATED
        )
        prov.execute_payment(req, payment)
    payment.refresh_from_db()
    assert payment.state == OrderPayment.PAYMENT_STATE_FAILED
    order.refresh_from_db()
    assert order.status == Order.STATUS_PENDING


@pytest.mark.django_db
def test_perform_failed(env, factory, monkeypatch):
    event, order = env
    event.settings.set('payment_stripe__enabled', True)

    def paymentintent_create(**kwargs):
        assert kwargs['amount'] == 1337
        assert kwargs['currency'] == 'eur'
        assert kwargs['payment_method'] == 'pm_189fTT2eZvKYlo2CvJKzEzeu'
        return intent('requires_confirmation')

    def paymentintent_confirm(intent_id, **kwargs):
        return PaymentIntent.construct_from({'id': intent_id, 'status': 'failed', 'last_payment_error': {'message': 'Foo'}}, None)

    monkeypatch.setattr("stripe.PaymentIntent.confirm", paymentintent_confirm)
    monkeypatch.setattr("stripe.ApplePayDomain.create", apple_domain_create)
    monkeypatch.setattr("stripe.PaymentIntent.create", paymentintent_create)
    prov = StripeCC(event)
    req = factory.post('/', {
        'stripe_card_payment_method_id': 'pm_189fTT2eZvKYlo2CvJKzEzeu',
        'stripe_card_last4': '4242',
        'stripe_card_brand': 'Visa'
    })
    req.session = {}
    prov.checkout_prepare(req, {})
    assert 'payment_stripe_card_payment_method_id' in req.session
    with pytest.raises(PaymentException):
        payment = order.payments.create(
            provider='stripe', amount=order.total, state=OrderPayment.PAYMENT_STATE_CREATED
        )
        prov.execute_payment(req, payment)
    payment.refresh_from_db()
    assert payment.state == OrderPayment.PAYMENT_STATE_FAILED
    order.refresh_from_db()
    assert order.status == Order.STATUS_PENDING


@pytest.mark.django_db
def test_refund_success(env, factory, monkeypatch):
    event, order = env

    def refund_create(*args, **kwargs):
        r = MockedCharge()
        r.id = 'foo'
        r.status = 'succeeded'
        return r

    def charge_retr(*args, **kwargs):
        c = MockedCharge()
        c.refunds.create = refund_create
        return c

    monkeypatch.setattr("stripe.ApplePayDomain.create", apple_domain_create)
    monkeypatch.setattr("stripe.Charge.retrieve", charge_retr)
    monkeypatch.setattr("stripe.Refund.create", refund_create)
    order.status = Order.STATUS_PAID
    p = order.payments.create(provider='stripe_cc', amount=order.total, info=json.dumps({
        'id': 'ch_123345345'
    }))
    order.save()
    prov = StripeCC(event)
    refund = order.refunds.create(
        provider='stripe_cc', amount=order.total, payment=p,
    )
    prov.execute_refund(refund)
    refund.refresh_from_db()
    assert refund.state == OrderRefund.REFUND_STATE_DONE


@pytest.mark.django_db
def test_refund_unavailable(env, factory, monkeypatch):
    event, order = env

    def refund_create(*args, **kwargs):
        raise error.APIConnectionError(message='Foo')

    def charge_retr(*args, **kwargs):
        c = MockedCharge()
        c.refunds.create = refund_create
        return c

    monkeypatch.setattr("stripe.ApplePayDomain.create", apple_domain_create)
    monkeypatch.setattr("stripe.Charge.retrieve", charge_retr)
    monkeypatch.setattr("stripe.Refund.create", refund_create)
    order.status = Order.STATUS_PAID
    p = order.payments.create(provider='stripe_cc', amount=order.total, info=json.dumps({
        'id': 'ch_123345345'
    }))
    order.save()
    prov = StripeCC(event)
    refund = order.refunds.create(
        provider='stripe_cc', amount=order.total, payment=p
    )
    with pytest.raises(PaymentException):
        prov.execute_refund(refund)
    refund.refresh_from_db()
    assert refund.state != OrderRefund.REFUND_STATE_DONE
