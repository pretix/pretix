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
# This file contains Apache-licensed contributions copyrighted by: Flavia Bastos
#
# Unless required by applicable law or agreed to in writing, software distributed under the Apache License 2.0 is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations under the License.

from datetime import timedelta
from decimal import Decimal

import pytest
from bs4 import BeautifulSoup
from django.core import mail as djmail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.timezone import now
from django_scopes import scopes_disabled

from pretix.base.models import (
    Event, Item, Order, OrderFee, OrderPayment, OrderPosition, OrderRefund,
    Organizer, Quota, Team, User,
)
from pretix.base.services.invoices import generate_invoice
from pretix.plugins.banktransfer.models import BankImportJob, BankTransaction
from pretix.plugins.banktransfer.tasks import process_banktransfers


@pytest.fixture
def env():
    o = Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')
    event = Event.objects.create(
        organizer=o, name='Dummy', slug='dummy',
        date_from=now(), plugins='pretix.plugins.banktransfer,pretix.plugins.paypal2'
    )
    event.settings.invoice_numbers_prefix = 'INV-'
    event.settings.invoice_numbers_counter_length = 3
    user = User.objects.create_user('dummy@dummy.dummy', 'dummy')
    t = Team.objects.create(organizer=event.organizer, all_event_permissions=True)
    t.members.add(user)
    t.limit_events.add(event)
    o1 = Order.objects.create(
        code='1Z3AS', event=event, email='admin@localhost',
        status=Order.STATUS_PENDING,
        datetime=now(), expires=now() + timedelta(days=10),
        total=23,
        sales_channel=o.sales_channels.get(identifier="web"),
    )
    o2 = Order.objects.create(
        code='6789Z', event=event,
        status=Order.STATUS_CANCELED,
        datetime=now(), expires=now() + timedelta(days=10),
        total=23,
        sales_channel=o.sales_channels.get(identifier="web"),
    )
    Order.objects.create(
        code='GS89Z', event=event,
        status=Order.STATUS_CANCELED,
        datetime=now(), expires=now() + timedelta(days=10),
        total=23,
        sales_channel=o.sales_channels.get(identifier="web"),
    )
    quota = Quota.objects.create(name="Test", size=2, event=event)
    item1 = Item.objects.create(event=event, name="Ticket", default_price=23)
    quota.items.add(item1)
    OrderPosition.objects.create(order=o1, item=item1, variation=None, price=23)
    i1 = generate_invoice(o1)
    assert i1.full_invoice_no == 'INV-001'
    i2 = generate_invoice(o2)
    assert i2.full_invoice_no == 'INV-002'
    return event, user, o1, o2


@pytest.mark.django_db
def test_import_csv_file(client, env):
    client.login(email='dummy@dummy.dummy', password='dummy')
    r = client.get('/control/event/dummy/dummy/banktransfer/import/')
    assert r.status_code == 200

    file = SimpleUploadedFile('file.csv', """
Buchungstag;Valuta;Buchungstext;Auftraggeber / Empfänger;Verwendungszweck;Betrag in EUR;
09.04.2015;09.04.2015;SEPA-Überweisung;Karl Kunde;Bestellung 2015ABCDE;23,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMYFGHIJ;42,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY1234S;42,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY1234S;23,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY6789Z;23,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY65892;23,00;

""".encode("utf-8"), content_type="text/csv")

    r = client.post('/control/event/dummy/dummy/banktransfer/import/', {
        'file': file
    })
    doc = BeautifulSoup(r.content, "lxml")
    assert r.status_code == 200
    assert len(doc.select("input[name=date]")) > 0
    data = {
        'payer': [3],
        'reference': [4],
        'date': 1,
        'amount': 5,
        'cols': 7
    }
    for inp in doc.select("input[type=hidden]"):
        data[inp.attrs['name']] = inp.attrs['value']
    for inp in doc.select("textarea"):
        data[inp.attrs['name']] = inp.text
    r = client.post('/control/event/dummy/dummy/banktransfer/import/', data)
    assert '/job/' in r['Location']


@pytest.fixture
def job(env):
    return BankImportJob.objects.create(event=env[0], organizer=env[0].organizer).pk


@pytest.fixture
def orga_job(env):
    return BankImportJob.objects.create(organizer=env[0].organizer).pk


@pytest.fixture
def orga_job2(env):
    return BankImportJob.objects.create(organizer=env[0].organizer).pk


@pytest.mark.django_db
def test_mark_paid(env, job):
    djmail.outbox = []
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].subject == 'Payment received for your order: 1Z3AS'


@pytest.mark.django_db
def test_underpaid(env, job):
    djmail.outbox = []
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1Z3AS',
        'date': '2016-01-26',
        'amount': '22.50'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PENDING
    with scopes_disabled():
        p = env[2].payments.last()
        assert p.amount == Decimal('22.50')
        assert p.state == OrderPayment.PAYMENT_STATE_CONFIRMED
        assert env[2].pending_sum == Decimal('0.50')

    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].subject == 'Incomplete payment received: 1Z3AS'
    assert '€0.50' in djmail.outbox[0].body


@pytest.mark.django_db
def test_in_parts(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1Z3AS',
        'date': '2016-01-26',
        'amount': '10.00'
    }])
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1Z3AS',
        'date': '2016-01-26',
        'amount': '13.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID
    with scopes_disabled():
        assert env[2].payments.count() == 2
    assert env[2].pending_sum == Decimal('0.00')


@pytest.mark.django_db
def test_overpaid(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1Z3AS',
        'date': '2016-01-26',
        'amount': '23.50'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID
    with scopes_disabled():
        p = env[2].payments.last()
        assert p.amount == Decimal('23.50')
        assert p.state == OrderPayment.PAYMENT_STATE_CONFIRMED
        assert env[2].pending_sum == Decimal('-0.50')


@pytest.mark.django_db
def test_ignore_canceled(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY6789Z',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[3].refresh_from_db()
    assert env[3].status == Order.STATUS_CANCELED


@pytest.mark.django_db
def test_autocorrection(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY12345',
        'amount': '23.00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_invoice_id(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung INV-001',
        'amount': '23.00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_invoice_id_missing_separator(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung INV001',
        'amount': '23.00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
@pytest.mark.xfail(reason="Never actually worked when there are invoices, keeping as documentation case we ever want to allow this")
def test_invoice_id_missing_zeros(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung INV1',
        'amount': '23.00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_random_spaces(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUM MY123 45NEXTLINE',
        'amount': '23.00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_random_newlines(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUM\nMY123\n 45NEXTLINE',
        'amount': '23.00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_end_comma(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY12345,NEXTLINE',
        'amount': '23.00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_huge_amount(env, job):
    env[2].total = Decimal('23000.00')
    env[2].save()
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY12345',
        'amount': '23.000,00',
        'date': '2016-01-26',
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_mark_paid_organizer(env, orga_job):
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY-1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_incorrect_currency(env, orga_job):
    BankImportJob.objects.filter(pk=orga_job).update(currency='HUF')
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY-1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PENDING


@pytest.mark.django_db
def test_mark_paid_double_reference(env, orga_job):
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY-1234S DUMMY-1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_mark_paid_organizer_dash_in_slug(env, orga_job):
    env[0].slug = "foo-bar"
    env[0].save()
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung FOO-BAR-1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_mark_paid_organizer_dash_in_slug_missing(env, orga_job):
    env[0].slug = "foo-bar"
    env[0].save()
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung FOOBAR1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_mark_paid_organizer_varying_order_code_length(env, orga_job):
    env[2].code = "123412341234"
    env[2].save()
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY-123412341234',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_mark_paid_organizer_weird_slug(env, orga_job):
    env[0].slug = 'du.m-y'
    env[0].save()
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DU.M-Y-1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID


@pytest.mark.django_db
def test_wrong_event_organizer(env, orga_job):
    Event.objects.create(
        organizer=env[0].organizer, name='Wrong', slug='wrong',
        date_from=now(), plugins='pretix.plugins.banktransfer'
    )
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung WRONG-1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PENDING


@pytest.mark.django_db
def test_keep_unmatched(env, orga_job):
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'No useful reference',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        job = BankImportJob.objects.last()
        t = job.transactions.last()
        assert t.state == BankTransaction.STATE_NOMATCH


@pytest.mark.django_db
def test_split_payment_success(env, orga_job):
    with scopes_disabled():
        o4 = Order.objects.create(
            code='99999', event=env[0],
            status=Order.STATUS_PENDING,
            datetime=now(), expires=now() + timedelta(days=10),
            total=12,
            sales_channel=env[0].organizer.sales_channels.get(identifier="web"),
        )
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellungen DUMMY-1Z3AS DUMMY-99999',
        'date': '2016-01-26',
        'amount': '35.00'
    }])
    with scopes_disabled():
        job = BankImportJob.objects.last()
        t = job.transactions.last()
        assert t.state == BankTransaction.STATE_VALID
        env[2].refresh_from_db()
        assert env[2].status == Order.STATUS_PAID
        assert env[2].payments.get().amount == Decimal('23.00')
        o4.refresh_from_db()
        assert o4.status == Order.STATUS_PAID
        assert o4.payments.get().amount == Decimal('12.00')


@pytest.mark.django_db
def test_valid_plus_invalid_match(env, orga_job):
    with scopes_disabled():
        o4 = Order.objects.create(
            code='99999', event=env[0],
            status=Order.STATUS_PAID,
            datetime=now(), expires=now() + timedelta(days=10),
            total=12,
            sales_channel=env[0].organizer.sales_channels.get(identifier="web"),
        )
        o4.payments.create(
            provider='paypal',
            state=OrderPayment.PAYMENT_STATE_CONFIRMED,
            amount=o4.total
        )
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellungen DUMMY-1Z3AS DUMMY-99999',
        'date': '2016-01-26',
        'amount': '2.00'
    }])
    with scopes_disabled():
        job = BankImportJob.objects.last()
        t = job.transactions.last()
        assert t.state == BankTransaction.STATE_NOMATCH


@pytest.mark.django_db
def test_split_payment_mismatch(env, orga_job):
    with scopes_disabled():
        o4 = Order.objects.create(
            code='99999', event=env[0],
            status=Order.STATUS_PENDING,
            datetime=now(), expires=now() + timedelta(days=10),
            total=12,
            sales_channel=env[0].organizer.sales_channels.get(identifier="web"),
        )
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellungen DUMMY-1Z3AS DUMMY-99999',
        'date': '2016-01-26',
        'amount': '36.00'
    }])
    with scopes_disabled():
        job = BankImportJob.objects.last()
        t = job.transactions.last()
        assert t.state == BankTransaction.STATE_NOMATCH
        env[2].refresh_from_db()
        assert env[2].status == Order.STATUS_PENDING
        o4.refresh_from_db()
        assert o4.status == Order.STATUS_PENDING


@pytest.mark.django_db
def test_import_very_long_csv_file(client, env):
    client.login(email='dummy@dummy.dummy', password='dummy')
    r = client.get('/control/event/dummy/dummy/banktransfer/import/')
    assert r.status_code == 200

    payload = """
Buchungstag;Valuta;Buchungstext;Auftraggeber / Empfänger;Verwendungszweck;Betrag in EUR;
09.04.2015;09.04.2015;SEPA-Überweisung;Karl Kunde;Bestellung 2015ABCDE;23,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMYFGHIJ;42,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY1234S;42,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY1234S;23,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY6789Z;23,00;
09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY6789Z;23,00;
"""
    payload += "09.04.2015;09.04.2015;SEPA-Überweisung;Karla Kundin;Bestellung DUMMY6789Z;23,00;\n" * 1000

    file = SimpleUploadedFile('file.csv', payload.encode("utf-8"), content_type="text/csv")

    r = client.post('/control/event/dummy/dummy/banktransfer/import/', {
        'file': file
    })
    doc = BeautifulSoup(r.content, "lxml")
    assert r.status_code == 200
    assert len(doc.select("input[name=date]")) > 0
    data = {
        'payer': [3],
        'reference': [4],
        'date': 1,
        'amount': 5,
        'cols': 7
    }
    for inp in doc.select("input[type=hidden]"):
        data[inp.attrs['name']] = inp.attrs['value']
    for inp in doc.select("textarea"):
        data[inp.attrs['name']] = inp.text
    r = client.post('/control/event/dummy/dummy/banktransfer/import/', data)
    assert '/job/' in r['Location']


@pytest.mark.django_db
def test_pending_paypal_drop_fee(env, job):
    with scopes_disabled():
        fee = env[2].fees.create(
            fee_type=OrderFee.FEE_TYPE_PAYMENT, value=Decimal('2.00')
        )
        env[2].total += Decimal('2.00')
        env[2].save()
        p = env[2].payments.create(
            provider='paypal',
            state=OrderPayment.PAYMENT_STATE_CREATED,
            fee=fee,
            amount=env[2].total
        )
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    assert env[2].status == Order.STATUS_PAID
    with scopes_disabled():
        assert env[2].fees.count() == 0
    assert env[2].total == Decimal('23.00')
    p.refresh_from_db()
    assert p.state == OrderPayment.PAYMENT_STATE_CANCELED


@pytest.mark.django_db
def test_pending_paypal_replace_fee_included(env, job):
    with scopes_disabled():
        env[0].settings.set('payment_banktransfer__fee_abs', '1.00')
        fee = env[2].fees.create(
            fee_type=OrderFee.FEE_TYPE_PAYMENT, value=Decimal('2.00')
        )
        env[2].total += Decimal('2.00')
        env[2].save()
        env[2].payments.create(
            provider='paypal',
            state=OrderPayment.PAYMENT_STATE_PENDING,
            fee=fee,
            amount=env[2].total
        )
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1234S',
        'date': '2016-01-26',
        'amount': '24.00'
    }])
    with scopes_disabled():
        env[2].refresh_from_db()
        assert env[2].status == Order.STATUS_PAID
        assert env[2].fees.count() == 1
        assert env[2].fees.last().value == Decimal('1.00')
        assert env[2].total == Decimal('24.00')


@pytest.mark.django_db
def test_pending_paypal_replace_fee_missing(env, job):
    env[0].settings.set('payment_banktransfer__fee_abs', '1.00')
    with scopes_disabled():
        fee = env[2].fees.create(
            fee_type=OrderFee.FEE_TYPE_PAYMENT, value=Decimal('2.00')
        )
        env[2].total += Decimal('2.00')
        env[2].save()
        env[2].payments.create(
            provider='paypal',
            state=OrderPayment.PAYMENT_STATE_PENDING,
            fee=fee,
            amount=env[2].total
        )
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()
    with scopes_disabled():
        assert env[2].status == Order.STATUS_PENDING
        assert env[2].fees.count() == 1
        assert env[2].fees.last().value == Decimal('1.00')
        assert env[2].total == Decimal('24.00')


@pytest.mark.django_db
def test_refund_handling_no_payments(env, orga_job):
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY-1234S',
        'date': '2016-01-26',
        'amount': '-23.00'
    }])
    with scopes_disabled():
        env[2].refresh_from_db()
        assert env[2].status == Order.STATUS_PENDING
        assert env[2].payments.count() == 0
        r = env[2].refunds.get()
        assert r.state == OrderRefund.REFUND_STATE_EXTERNAL
        assert r.amount == Decimal("23.00")


@pytest.mark.django_db
def test_refund_handling_refund_for_payment(env, orga_job, orga_job2):
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY-1234S',
        'date': '2016-01-26',
        'amount': '13.00'
    }])
    with scopes_disabled():
        env[2].refresh_from_db()
        assert env[2].status == Order.STATUS_PENDING
        p = env[2].payments.get()

    process_banktransfers(orga_job2, [{
        'payer': 'Karla Kundin',
        'reference': 'Erstattung DUMMY-1234S',
        'date': '2016-01-27',
        'amount': '-13.00'
    }])
    with scopes_disabled():
        env[2].refresh_from_db()
        assert env[2].status == Order.STATUS_PENDING
        assert env[2].payments.count() == 1
        r = env[2].refunds.get()
        assert r.state == OrderRefund.REFUND_STATE_EXTERNAL
        assert r.payment == p
        assert r.amount == Decimal("13.00")


@pytest.mark.django_db
def test_refund_handling_pending_refund(env, orga_job, orga_job2):
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY-1234S',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        env[2].refresh_from_db()
        assert env[2].status == Order.STATUS_PAID
        env[2].status = Order.STATUS_PENDING
        env[2].save()
        r = env[2].refunds.create(
            state=OrderRefund.REFUND_STATE_CREATED,
            provider="manual",
            amount="23.00",
        )

    process_banktransfers(orga_job2, [{
        'payer': 'Karla Kundin',
        'reference': 'Erstattung DUMMY-1234S',
        'date': '2016-01-27',
        'amount': '-23.00'
    }])
    with scopes_disabled():
        env[2].refresh_from_db()
        r.refresh_from_db()
        assert env[2].payments.count() == 1
        assert r.state == OrderRefund.REFUND_STATE_DONE


@pytest.mark.django_db
def test_ignore_by_checksum(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY6789Z',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        assert BankTransaction.objects.count() == 1

    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung    DUMMY6789Z',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        assert BankTransaction.objects.count() == 1

    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung    DUMMY6789Z',
        'date': '2016-01-27',
        'amount': '23.00'
    }])
    with scopes_disabled():
        assert BankTransaction.objects.count() == 2


@pytest.mark.django_db
def test_ignore_by_external_id(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY6789Z',
        'external_id': 'abcd12345',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        assert BankTransaction.objects.count() == 1

    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Completely different reference because banks are weird',
        'external_id': 'abcd12345',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        assert BankTransaction.objects.count() == 1

    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Same ID with different amount because banks are weird',
        'external_id': 'abcd12345',
        'date': '2016-01-26',
        'amount': '24.00'
    }])
    with scopes_disabled():
        assert BankTransaction.objects.count() == 2


@pytest.mark.django_db
def test_ambigious_date_without_region(env, job):
    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1Z3AS',
        'date': '03/05/2016',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()

    with scopes_disabled():
        assert env[2].payments.last().info_data["date"] == "2016-03-05"


@pytest.mark.django_db
def test_ambigious_date_with_region(env, job):
    env[0].settings.region = "GB"

    process_banktransfers(job, [{
        'payer': 'Karla Kundin',
        'reference': 'Bestellung DUMMY1Z3AS',
        'date': '03/05/2016',
        'amount': '23.00'
    }])
    env[2].refresh_from_db()

    with scopes_disabled():
        assert env[2].payments.last().info_data["date"] == "2016-05-03"


@pytest.mark.django_db
def test_event_name_prefix_contains_dash(env, orga_job):
    event, user, o1, o2 = env
    slugs = ['dummy-2', 'dummy2345']
    for slug in slugs:
        event = Event.objects.create(
            organizer=event.organizer, name=slug.upper(), slug=slug,
            date_from=now(), plugins='pretix.plugins.banktransfer,pretix.plugins.paypal2'
        )
    with scopes_disabled():
        o1.event = Event.objects.get(slug="dummy2345")
        o1.save()
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': f'DUMMY2345-{o1.code}',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        job = BankImportJob.objects.last()
        t = job.transactions.last()
        assert t.state == BankTransaction.STATE_VALID


@pytest.mark.xfail
@pytest.mark.django_db
def test_event_name_prefix_multiple_dashes(env, orga_job):
    # We decided to ignore the case of multiple events where the event slugs only differ in dashes
    # for now. If we change that, switch this test case from xfail to regular test.

    event, user, o1, o2 = env
    slugs = ['dummy-2', 'dummy--2', 'dummy2345']
    for slug in slugs:
        event = Event.objects.create(
            organizer=event.organizer, name=slug.upper(), slug=slug,
            date_from=now(), plugins='pretix.plugins.banktransfer,pretix.plugins.paypal2'
        )

    with scopes_disabled():
        o1.event = Event.objects.get(slug="dummy-2")
        o1.save()
    process_banktransfers(orga_job, [{
        'payer': 'Karla Kundin',
        'reference': f'DUMMY2-{o1.code}',
        'date': '2016-01-26',
        'amount': '23.00'
    }])
    with scopes_disabled():
        job = BankImportJob.objects.last()
        t = job.transactions.last()
        assert t.state == BankTransaction.STATE_VALID
