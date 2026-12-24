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
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core import mail as djmail
from django.test import Client
from django.utils.timezone import now
from django_scopes import scope

from pretix.base.models import CartPosition, Event, Item, Organizer, Quota
from pretix.base.services.orders import _perform_order
from pretix.testutils.sessions import get_cart_session_key

manual_payment = [{
    "id": "test1",
    "provider": "manual",
    "max_value": None,
    "min_value": None,
    "multi_use_supported": False,
    "info_data": {},
}]

default_params = [
    (False, 1, ['order@dummy.test', 'ticket@dummy.test', 'attendee@dummy.test'], ['order@dummy.test']),
    (True, 1, ['order@dummy.test', 'order@dummy.test', 'order@dummy.test'], ['order@dummy.test']),
    (True, 2, ['order@dummy.test', 'ticket@dummy.test', 'ticket@dummy.test'], ['order@dummy.test', 'ticket@dummy.test']),
    (True, 2, ['order@dummy.test', 'order@dummy.test', 'attendee@dummy.test'], ['order@dummy.test', 'attendee@dummy.test']),
    (True, 2, ['order@dummy.test', 'ticket@dummy.test', 'order@dummy.test'], ['order@dummy.test', 'ticket@dummy.test']),
    (True, 3, ['order@dummy.test', 'ticket@dummy.test', 'attendee@dummy.test'], ['order@dummy.test', 'ticket@dummy.test', 'attendee@dummy.test']),
]


@pytest.fixture
def event():
    o = Organizer.objects.create(name='Testorganizer', slug='torga')
    e = Event.objects.create(
        organizer=o, name='Testevent', slug='tevent',
        date_from=now() + timedelta(days=1),
        is_public=True, live=True
    )
    e.settings.timezone = 'Europe/Berlin'
    with scope(organizer=o):
        yield e


@pytest.fixture
def quota(event):
    return Quota.objects.create(event=event, name='Tickets', size=100)


@pytest.fixture
def ticket(event, quota):
    ticket = Item.objects.create(event=event, name='Early-bird ticket', default_price=Decimal('23.00'), admission=True)
    quota.items.add(ticket)
    return ticket


@pytest.fixture
def addon(event, quota):
    addon = Item.objects.create(event=event, name='Add-on ticket', default_price=Decimal('3.00'), admission=True)
    quota.items.add(addon)
    return addon


@pytest.mark.django_db
@pytest.mark.parametrize('send_to_attendees,amount_mails,mails_to,expected_recipients', default_params)
def test_order_placed(event, ticket, addon, send_to_attendees, amount_mails, mails_to, expected_recipients):
    client = Client()
    session = client.session
    session_key = get_cart_session_key(client, event)
    session.save()
    djmail.outbox = []

    event.settings.mail_send_order_placed_attendee = send_to_attendees

    p1 = CartPosition.objects.create(
        event=event, cart_id=session_key, expires=now() + timedelta(minutes=10),
        item=ticket, attendee_email=mails_to[1], price=Decimal('23.00'),
    )
    p2 = CartPosition.objects.create(
        event=event, cart_id=session_key, expires=now() + timedelta(minutes=10),
        item=addon, addon_to=p1, attendee_email=mails_to[2], price=Decimal('3.00'),
    )

    _perform_order(event, manual_payment, [p1.pk, p2.pk], mails_to[0], 'en', None, {}, 'web')

    assert len(djmail.outbox) == amount_mails

    _recipients = [mail.to[0] for mail in djmail.outbox]
    assert set(expected_recipients) == set(_recipients)


# todo
#         self.settings.mail_send_order_free_attendee = True
#         self.settings.mail_send_order_paid_attendee = True
#         self.settings.mail_send_order_approved_attendee = True
#         self.settings.mail_send_order_approved_free_attendee = True
#         self.settings.mail_send_download_reminder_attendee = True
@pytest.mark.django_db
@pytest.mark.parametrize('send_to_attendees,amount_mails,mails_to,expected_recipients', default_params)
def test_order_free(event, ticket, addon, send_to_attendees, amount_mails, mails_to, expected_recipients):
    pass  # todo


@pytest.mark.django_db
@pytest.mark.parametrize('send_to_attendees,amount_mails,mails_to,expected_recipients', default_params)
def test_order_confirmed(event, ticket, addon, send_to_attendees, amount_mails, mails_to, expected_recipients):
    pass  # todo


@pytest.mark.django_db
@pytest.mark.parametrize('send_to_attendees,amount_mails,mails_to,expected_recipients', default_params)
def test_order_approved(event, ticket, addon, send_to_attendees, amount_mails, mails_to, expected_recipients):
    pass  # todo


@pytest.mark.django_db
@pytest.mark.parametrize('send_to_attendees,amount_mails,mails_to,expected_recipients', default_params)
def test_download_reminder(event, ticket, addon, send_to_attendees, amount_mails, mails_to, expected_recipients):
    pass  # todo


@pytest.mark.django_db
@pytest.mark.parametrize('send_to_attendees,amount_mails,mails_to,expected_recipients', default_params)
def test_order_changed(event, ticket, addon, send_to_attendees, amount_mails, mails_to, expected_recipients):
    pass  # todo


@pytest.mark.django_db
@pytest.mark.parametrize('send_to_attendees,amount_mails,mails_to,expected_recipients', default_params)
def test_order_cancelled(event, ticket, addon, send_to_attendees, amount_mails, mails_to, expected_recipients):
    pass  # todo
