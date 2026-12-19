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
# This file contains Apache-licensed contributions copyrighted by: Daniel, Flavia Bastos, Sanket Dasgupta, Tobias Kunze,
# pajowu
#
# Unless required by applicable law or agreed to in writing, software distributed under the Apache License 2.0 is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations under the License.

import datetime

import pytest
from django.core import mail as djmail
from django.utils.timezone import now
from django_scopes import scopes_disabled

from pretix.base.models import Checkin, Item, Order, OrderPosition, Team, User


@pytest.fixture
def logged_in_client(client, event):
    """Returns a logged client"""
    user = User.objects.create_superuser('dummy@dummy.dummy', 'dummy')
    t = Team.objects.create(organizer=event.organizer, all_event_permissions=True)
    t.members.add(user)
    t.limit_events.add(event)
    client.force_login(user)
    return client


@pytest.fixture
def sendmail_url(event):
    """Returns a url for sendmail"""
    url = '/control/event/{orga}/{event}/sendmail/'.format(
        event=event.slug, orga=event.organizer.slug,
    )
    return url


@pytest.fixture
def subevent(event):
    event.has_subevents = True
    event.save()
    se = event.subevents.create(name='se1', date_from=now())
    return se


@pytest.fixture
def waitinglistentry(event, item):
    return event.waitinglistentries.create(
        item=item,
        created=now(),
        email='john@example.org',
    )


@pytest.mark.django_db
def test_sendmail_view(logged_in_client, sendmail_url, expected=200):
    response = logged_in_client.get(sendmail_url + 'orders/')

    assert response.status_code == expected


@pytest.mark.django_db
def test_sendmail_simple_case(logged_in_client, sendmail_url, event, order, pos):
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'orders',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content

    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == [order.email]
    assert djmail.outbox[0].subject == 'Test subject'
    assert 'This is a test file for sending mails.' in djmail.outbox[0].body

    url = sendmail_url + 'history/'
    response = logged_in_client.get(url)

    assert response.status_code == 200
    assert 'Test subject' in response.rendered_content


@pytest.mark.django_db
def test_sendmail_email_not_sent_if_order_not_match(logged_in_client, sendmail_url, event, order, pos):
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'p',
                                      'action': 'send',
                                      'recipients': 'orders',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      },
                                     follow=True)
    assert 'alert-danger' in response.rendered_content

    assert len(djmail.outbox) == 0


@pytest.mark.django_db
def test_sendmail_preview(logged_in_client, sendmail_url, event, order, pos):
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'recipients': 'orders',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'action': 'preview',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'Email preview' in response.rendered_content

    assert len(djmail.outbox) == 0


@pytest.mark.django_db
def test_sendmail_invalid_data(logged_in_client, sendmail_url, event, order, pos):
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'orders',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      },
                                     follow=True)

    assert 'has-error' in response.rendered_content

    assert len(djmail.outbox) == 0


@pytest.mark.django_db
def test_sendmail_multi_locales(logged_in_client, sendmail_url, event, item):
    djmail.outbox = []

    event.settings.set('locales', ['en', 'de'])

    with scopes_disabled():
        o = Order.objects.create(event=event, status=Order.STATUS_PAID,
                                 expires=now() + datetime.timedelta(hours=1),
                                 total=13, code='DUMMY', email='dummy@dummy.test',
                                 datetime=now(),
                                 sales_channel=event.organizer.sales_channels.get(identifier="web"),
                                 locale='de')
        OrderPosition.objects.create(order=o, item=item, price=13)

    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'p',
                                      'action': 'send',
                                      'recipients': 'orders',
                                      'items': item.pk,
                                      'subject_0': 'Test subject',
                                      'message_0': 'Test message',
                                      'subject_1': 'Benutzer',
                                      'message_1': 'Test nachricht',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content

    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == [o.email]
    assert djmail.outbox[0].subject == 'Benutzer'
    assert 'Test nachricht' in djmail.outbox[0].body

    url = sendmail_url + 'history/'
    response = logged_in_client.get(url)

    assert response.status_code == 200
    assert 'Benutzer' in response.rendered_content
    assert 'Test nachricht' in response.rendered_content


@pytest.mark.django_db
def test_sendmail_subevents(logged_in_client, sendmail_url, event, order, pos):
    event.has_subevents = True
    event.save()
    with scopes_disabled():
        se1 = event.subevents.create(name='Subevent FOO', date_from=now())
        se2 = event.subevents.create(name='Bar', date_from=now())
        op = order.positions.last()
    op.subevent = se1
    op.save()

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'orders',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'subevent': se1.pk,
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'orders',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'subevent': se2.pk,
                                      },
                                     follow=True)
    assert len(djmail.outbox) == 0

    url = sendmail_url + 'history/'
    response = logged_in_client.get(url)

    assert response.status_code == 200
    assert 'Subevent FOO' in response.rendered_content


@pytest.mark.django_db
def test_sendmail_placeholder(logged_in_client, sendmail_url, event, order, pos):
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'recipients': 'orders',
                                      'items': pos.item_id,
                                      'subject_0': '{code} Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'action': 'preview',
                                      },
                                     follow=True)

    assert response.status_code == 200
    assert 'F8VVL' in response.rendered_content

    assert len(djmail.outbox) == 0


@pytest.mark.django_db
def test_sendmail_attendee_mails(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
    p = pos
    p.attendee_email = 'attendee@dummy.test'
    p.save()

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'attendees',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_both_mails(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
    p = pos
    p.attendee_email = 'attendee@dummy.test'
    p.save()

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'both',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    assert djmail.outbox[0].to == ['attendee@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body
    assert djmail.outbox[1].to == ['dummy@dummy.test']
    assert '/ticket/' not in djmail.outbox[1].body
    assert '/order/' in djmail.outbox[1].body


@pytest.mark.django_db
def test_sendmail_both_but_same_address(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
    p = pos
    p.attendee_email = 'dummy@dummy.test'
    p.save()

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'both',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['dummy@dummy.test']
    assert '/ticket/' not in djmail.outbox[0].body
    assert '/order/' in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_fallback(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
    p = pos
    p.attendee_email = None
    p.save()

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'attendees',
                                      'items': pos.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['dummy@dummy.test']
    assert '/ticket/' not in djmail.outbox[0].body
    assert '/order/' in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_product_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        i2 = Item.objects.create(name='Test item', event=event, default_price=13)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        order.positions.create(
            item=i2, price=0, attendee_email='attendee2@dummy.test'
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': i2.pk,
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee2@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_addon_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        order.positions.create(
            item=addon, price=0, attendee_email='add-on-attendee@dummy.test', addon_to=p
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': addon.pk,
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['add-on-attendee@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_ticket_and_addon_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        order.positions.create(
            item=addon, price=0, attendee_email='add-on-attendee@dummy.test', addon_to=p
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': {addon.pk, p.item_id},
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    for msg in djmail.outbox:
        assert msg.to in [['attendee1@dummy.test'], ['add-on-attendee@dummy.test']]
        assert '/ticket/' in msg.body
        assert '/order/' not in msg.body


@pytest.mark.django_db
def test_sendmail_attendee_ticket_and_same_addon_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        order.positions.create(
            item=addon, price=0, attendee_email='attendee1@dummy.test', addon_to=p
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': {addon.pk, p.item_id},
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee1@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_addon_unpersonalized_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        order.positions.create(
            item=addon, price=0, addon_to=p
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': addon.pk,
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee1@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_ticket_and_addon_unp_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        order.positions.create(
            item=addon, price=0, addon_to=p
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': {addon.pk, p.item_id},
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee1@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_ticket_unp_and_addon_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        order.positions.create(
            item=addon, price=0, attendee_email='add-on-attendee@dummy.test', addon_to=pos
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': {addon.pk, pos.item_id},
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    for msg in djmail.outbox:
        assert msg.to in [[order.email], ['add-on-attendee@dummy.test']]
        if msg.to == [order.email]:
            assert '/ticket/' not in msg.body
            assert '/order/' in msg.body
        else:
            assert msg.to == ['add-on-attendee@dummy.test']
            assert '/ticket/' in msg.body
            assert '/order/' not in msg.body


@pytest.mark.django_db
def test_sendmail_attendee_addon_unp_unp_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        order.positions.create(
            item=addon, price=0, addon_to=pos
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': addon.pk,
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == [order.email]
    assert '/ticket/' not in djmail.outbox[0].body
    assert '/order/' in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_and_addon_unp_unp_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        order.positions.create(
            item=addon, price=0, addon_to=pos
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': {addon.pk, pos.item_id},
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == [order.email]
    assert '/ticket/' not in djmail.outbox[0].body
    assert '/order/' in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_two_addons_one_unp_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        order.positions.create(
            item=addon, price=0, attendee_email='add-on-attendee@dummy.test', addon_to=p
        )
        order.positions.create(
            item=addon, price=0, addon_to=p
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': addon.pk,
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    for msg in djmail.outbox:
        assert msg.to in [['attendee1@dummy.test'], ['add-on-attendee@dummy.test']]
        assert '/ticket/' in msg.body
        assert '/order/' not in msg.body


@pytest.mark.django_db
def test_sendmail_attendee_and_two_addons_one_unp_filter(logged_in_client, sendmail_url, event, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        addon = Item.objects.create(name='Test addon', event=event, default_price=12)
        order.positions.create(
            item=addon, price=0, attendee_email='add-on-attendee@dummy.test', addon_to=p
        )
        order.positions.create(
            item=addon, price=0, addon_to=p
        )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': {addon.pk, p.item_id},
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    for msg in djmail.outbox:
        assert msg.to in [['attendee1@dummy.test'], ['add-on-attendee@dummy.test']]
        assert '/ticket/' in msg.body
        assert '/order/' not in msg.body


@pytest.mark.django_db
def test_sendmail_attendee_subevent_filter(logged_in_client, sendmail_url, event, item, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        event.has_subevents = True
        event.save()
        se1 = event.subevents.create(name='Subevent FOO', date_from=now())
        se2 = event.subevents.create(name='Bar', date_from=now())
        pos.attendee_email = 'attendee1@dummy.test'
        pos.subevent = se1
        pos.save()
        with scopes_disabled():
            order.positions.create(
                item=item, price=0, attendee_email='attendee2@dummy.test', subevent=se2
            )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': item.pk,
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          'subevent': se2.pk,
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee2@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_subevent_range_filter(logged_in_client, sendmail_url, event, item, order, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        event.has_subevents = True
        event.save()
        se1 = event.subevents.create(name='Subevent FOO', date_from=datetime.datetime(2023, 7, 6, 1, 2, 3, tzinfo=event.timezone))
        se2 = event.subevents.create(name='Bar', date_from=datetime.datetime(2023, 8, 9, 1, 2, 3, tzinfo=event.timezone))
        pos.attendee_email = 'attendee1@dummy.test'
        pos.subevent = se1
        pos.save()
        with scopes_disabled():
            order.positions.create(
                item=item, price=0, attendee_email='attendee2@dummy.test', subevent=se2
            )

        djmail.outbox = []
        response = logged_in_client.post(sendmail_url + 'orders/',
                                         {'sendto': 'na',
                                          'action': 'send',
                                          'recipients': 'attendees',
                                          'items': item.pk,
                                          'subject_0': 'Test subject',
                                          'message_0': 'This is a test file for sending mails.',
                                          'subevents_from_0': '2023-07-01',
                                          'subevents_from_1': '00:00:00',
                                          'subevents_to_0': '2023-08-01',
                                          'subevents_to_1': '00:00:00',
                                          },
                                         follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee1@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body


@pytest.mark.django_db
def test_sendmail_attendee_checkin_filter(logged_in_client, sendmail_url, event, order, checkin_list, item, pos):
    with scopes_disabled():
        qaire = event.get_or_create_default_questionnaire()
        qaire.rows.create(label='Email', system_datafield='@attendee_email', required=False)
        chkl2 = event.checkin_lists.create(name="Test Checkinlist 2", all_products=True)
        p = pos
        p.attendee_email = 'attendee1@dummy.test'
        p.save()
        pos2 = order.positions.create(item=item, price=0, attendee_email='attendee2@dummy.test')
        Checkin.objects.create(position=pos2, list=chkl2)

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'attendees',
                                      'items': pos2.item_id,
                                      'filter_checkins': 'on',
                                      'checkin_lists': [chkl2.id],
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.'
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee2@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'attendees',
                                      'items': pos2.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'filter_checkins': 'on',
                                      'not_checked_in': 'on',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == ['attendee1@dummy.test']
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body

    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'attendees',
                                      'items': pos2.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'filter_checkins': 'on',
                                      'checkin_lists': [chkl2.id],
                                      'not_checked_in': 'on',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    assert djmail.outbox[0].to == ['attendee1@dummy.test']
    assert djmail.outbox[1].to == ['attendee2@dummy.test']

    # Test that filtering is ignored if filter_checkins is not set
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'attendees',
                                      'items': pos2.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'not_checked_in': 'on',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body
    assert '/ticket/' in djmail.outbox[1].body
    assert '/order/' not in djmail.outbox[1].body
    to_emails = set(*zip(*[mail.to for mail in djmail.outbox]))
    assert to_emails == {'attendee1@dummy.test', 'attendee2@dummy.test'}

    # Test that filtering is ignored if filter_checkins is not set
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'orders/',
                                     {'sendto': 'na',
                                      'action': 'send',
                                      'recipients': 'attendees',
                                      'items': pos2.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      'checkin_lists': [chkl2.id],
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content
    assert len(djmail.outbox) == 2
    assert '/ticket/' in djmail.outbox[0].body
    assert '/order/' not in djmail.outbox[0].body
    assert '/ticket/' in djmail.outbox[1].body
    assert '/order/' not in djmail.outbox[1].body
    to_emails = set(*zip(*[mail.to for mail in djmail.outbox]))
    assert to_emails == {'attendee1@dummy.test', 'attendee2@dummy.test'}


@pytest.mark.django_db
def test_waitinglist_sendmail_simple_case(logged_in_client, sendmail_url, event, waitinglistentry):
    djmail.outbox = []
    response = logged_in_client.post(sendmail_url + 'waitinglist/',
                                     {'action': 'send',
                                      'items': waitinglistentry.item_id,
                                      'subject_0': 'Test subject',
                                      'message_0': 'This is a test file for sending mails.',
                                      },
                                     follow=True)
    assert response.status_code == 200
    assert 'alert-success' in response.rendered_content

    assert len(djmail.outbox) == 1
    assert djmail.outbox[0].to == [waitinglistentry.email]
    assert djmail.outbox[0].subject == 'Test subject'
    assert 'This is a test file for sending mails.' in djmail.outbox[0].body

    url = sendmail_url + 'history/'
    response = logged_in_client.get(url)

    assert response.status_code == 200
    assert 'Test subject' in response.rendered_content
