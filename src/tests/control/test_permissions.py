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
# This file contains Apache-licensed contributions copyrighted by: Maico Timmerman, Sohalt, Tobias Kunze,
# jasonwaiting@live.hk, oocf
#
# Unless required by applicable law or agreed to in writing, software distributed under the Apache License 2.0 is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations under the License.

import time
from datetime import timedelta

import pytest
from django.utils.timezone import now

from pretix.base.models import Event, Order, Organizer, Team, User


@pytest.fixture
def env():
    o = Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')
    event = Event.objects.create(
        organizer=o, name='Dummy', slug='dummy',
        date_from=now(), plugins='pretix.plugins.banktransfer'
    )
    user = User.objects.create_user('dummy@dummy.dummy', 'dummy')
    Order.objects.create(
        code='FOO', event=event,
        status=Order.STATUS_PENDING,
        datetime=now(), expires=now() + timedelta(days=10),
        total=0,
        sales_channel=event.organizer.sales_channels.get(identifier="web"),
    )
    Team.objects.create(pk=1, organizer=o)
    return event, user, o


superuser_urls = [
    "global/settings/",
    "logdetail/",
    "logdetail/payment/",
    "logdetail/refund/",
    "users/select2",
    "users/",
    "users/add",
    "users/1/",
    "users/1/impersonate",
    "users/1/reset",
    "users/1/anonymize",
    "users/1/emergencytoken",
    "sudo/sessions/",
]

staff_urls = [
    "global/update/",
    "sudo/",
    "sudo/2/",
]

event_urls = [
    "",
    "comment/",
    "live/",
    "delete/",
    "dangerzone/",
    "cancel/",
    "quickstart/",
    "settings/",
    "settings/plugins",
    "settings/payment",
    "settings/tickets",
    "settings/email",
    "settings/email/setup",
    "settings/cancel",
    "settings/invoice",
    "settings/invoice/preview",
    "settings/widget",
    "settings/tax/",
    "settings/tax/add",
    "settings/tax/1/",
    "settings/tax/1/delete",
    "settings/tax/1/default",
    "items/",
    "items/add",
    "items/1/",
    "items/1/up",
    "items/1/down",
    "items/1/delete",
    "categories/",
    "categories/add",
    "categories/2/",
    "categories/2/up",
    "categories/2/down",
    "categories/2/delete",
    "discounts/",
    "discounts/add",
    "discounts/2/",
    "discounts/2/up",
    "discounts/2/down",
    "discounts/2/delete",
    "questions/",
    "questions/2/delete",
    "questions/2/",
    "questions/add",
    "vouchers/",
    "vouchers/2/delete",
    "vouchers/2/",
    "vouchers/add",
    "vouchers/bulk_add",
    "vouchers/rng",
    "subevents/",
    "subevents/select2",
    "subevents/add",
    "subevents/2/delete",
    "subevents/2/edit",
    "subevents/2/",
    "quotas/",
    "quotas/2/delete",
    "quotas/2/change",
    "quotas/2/",
    "quotas/add",
    "orders/ABC/transition",
    "orders/ABC/resend",
    "orders/ABC/invoice",
    "orders/ABC/extend",
    "orders/ABC/reactivate",
    "orders/ABC/change",
    "orders/ABC/contact",
    "orders/ABC/comment",
    "orders/ABC/locale",
    "orders/ABC/approve",
    "orders/ABC/deny",
    "orders/ABC/checkvatid",
    "orders/ABC/cancellationrequests/1/delete",
    "orders/ABC/payments/1/cancel",
    "orders/ABC/payments/1/confirm",
    "orders/ABC/refund",
    "orders/ABC/refunds/1/cancel",
    "orders/ABC/refunds/1/process",
    "orders/ABC/refunds/1/done",
    "orders/ABC/delete",
    "orders/ABC/sendmail",
    "orders/ABC/1/sendmail",
    "orders/ABC/",
    "orders/",
    "orders/import/",
    "checkins/",
    "checkinlists/",
    "checkinlists/1/",
    "checkinlists/1/change",
    "checkinlists/1/delete",
    "checkinlists/1/bulk_action",
    "waitinglist/",
    "waitinglist/auto_assign",
    "waitinglist/action",
    "invoice/1",
]

organizer_urls = [
    'organizer/abc/edit',
    'organizer/abc/',
    'organizer/abc/settings/plugins',
    'organizer/abc/settings/plugins/pretix.plugins.sendmail/events',
    'organizer/abc/settings/email',
    'organizer/abc/settings/email/setup',
    'organizer/abc/teams',
    'organizer/abc/team/1/',
    'organizer/abc/team/1/edit',
    'organizer/abc/team/1/delete',
    'organizer/abc/team/add',
    'organizer/abc/outgoingmails',
    'organizer/abc/outgoingmail/bulk_action',
    'organizer/abc/outgoingmail/1/',
    'organizer/abc/devices',
    'organizer/abc/device/add',
    'organizer/abc/device/bulk_edit',
    'organizer/abc/device/1/edit',
    'organizer/abc/device/1/connect',
    'organizer/abc/device/1/revoke',
    'organizer/abc/gates',
    'organizer/abc/gate/add',
    'organizer/abc/gate/1/edit',
    'organizer/abc/gate/1/delete',
    'organizer/abc/properties',
    'organizer/abc/property/add',
    'organizer/abc/property/1/edit',
    'organizer/abc/property/1/delete',
    'organizer/abc/webhooks',
    'organizer/abc/webhook/add',
    'organizer/abc/webhook/1/edit',
    'organizer/abc/webhook/1/logs',
    'organizer/abc/ssoproviders',
    'organizer/abc/ssoprovider/add',
    'organizer/abc/ssoprovider/1/edit',
    'organizer/abc/ssoprovider/1/delete',
    'organizer/abc/customers',
    'organizer/abc/customer/add',
    'organizer/abc/customer/1/',
    'organizer/abc/reusable_media',
    'organizer/abc/reusable_media/add',
    'organizer/abc/reusable_media/1/',
    'organizer/abc/reusable_media/1/edit',
    'organizer/abc/giftcards',
    'organizer/abc/giftcard/add',
    'organizer/abc/giftcard/1/',
    'organizer/abc/giftcard/1/edit',
    'organizer/abc/giftcards/acceptance',
    'organizer/abc/giftcards/acceptance/invite',
]


@pytest.fixture
def perf_patch(monkeypatch):
    # Patch out template rendering for performance improvements
    monkeypatch.setattr("django.template.backends.django.Template.render", lambda *args, **kwargs: "mocked template")


@pytest.mark.django_db
@pytest.mark.parametrize("url", [
    "",
    "settings",
    "admin/",
    "organizers/",
    "organizers/add",
    "organizers/select2",
    "events/",
    "events/add",
] + ['event/dummy/dummy/' + u for u in event_urls] + organizer_urls)
def test_logged_out(client, env, url):
    client.logout()
    response = client.get('/control/' + url)
    assert response.status_code == 302
    assert "/control/login" in response['Location']


@pytest.mark.django_db
@pytest.mark.parametrize("url", superuser_urls)
def test_superuser_required(perf_patch, client, env, url):
    client.login(email='dummy@dummy.dummy', password='dummy')
    env[1].is_staff = True
    env[1].save()
    response = client.get('/control/' + url)
    if response.status_code == 302:
        assert '/sudo/' in response['Location']
    else:
        assert response.status_code == 403
    env[1].staffsession_set.create(date_start=now(), session_key=client.session.session_key)
    response = client.get('/control/' + url)
    assert response.status_code in (200, 302, 404)


@pytest.mark.django_db
@pytest.mark.parametrize("url", staff_urls)
def test_staff_required(perf_patch, client, env, url):
    client.login(email='dummy@dummy.dummy', password='dummy')
    response = client.get('/control/' + url)
    assert response.status_code == 403
    env[1].is_staff = True
    env[1].save()
    response = client.get('/control/' + url)
    assert response.status_code in (200, 302, 404)


@pytest.mark.django_db
@pytest.mark.parametrize("url", event_urls)
def test_wrong_event(perf_patch, client, env, url):
    event2 = Event.objects.create(
        organizer=env[2], name='Dummy', slug='dummy2',
        date_from=now(), plugins='pretix.plugins.banktransfer'
    )
    t = Team.objects.create(pk=2, organizer=env[2], all_event_permissions=True)
    t.members.add(env[1])
    t.limit_events.add(event2)

    client.login(email='dummy@dummy.dummy', password='dummy')
    response = client.get('/control/event/dummy/dummy/' + url)
    # These permission violations do not yield a 403 error, but
    # a 404 error to prevent information leakage
    assert response.status_code == 404


HTTP_POST = "post"
HTTP_GET = "get"

event_permission_urls = [
    ("event.settings.general:write", "live/", 200, HTTP_GET),
    ("event.settings.general:write", "delete/", 200, HTTP_GET),
    ("event.settings.general:write", "dangerzone/", 200, HTTP_GET),
    ("event.settings.general:write", "quickstart/", 302, HTTP_GET),  # 302 because other permissions are missing
    ("event.settings.general:write", "settings/", 200, HTTP_GET),
    # ("event.settings.payment:write", "settings/payment", 200, HTTP_GET),  GET allowed also with other permissions
    ("event.settings.payment:write", "settings/payment", 200, HTTP_POST),
    ("event.settings.payment:write", "settings/payment/banktransfer", 200, HTTP_GET),
    ("event.settings.general:write", "settings/tickets", 200, HTTP_GET),
    ("event.settings.general:write", "settings/email", 200, HTTP_GET),
    ("event.settings.general:write", "settings/email/setup", 200, HTTP_GET),
    ("event.settings.general:write", "settings/cancel", 200, HTTP_GET),
    ("event.settings.general:write", "settings/widget", 200, HTTP_GET),
    ("event.settings.invoicing:write", "settings/invoice", 200, HTTP_GET),
    ("event.settings.invoicing:write", "settings/invoice/preview", 200, HTTP_GET),
    ("event.settings.tax:write", "settings/tax/", 200, HTTP_GET),
    ("event.settings.tax:write", "settings/tax/1/", 404, HTTP_GET),
    ("event.settings.tax:write", "settings/tax/add", 200, HTTP_GET),
    ("event.settings.tax:write", "settings/tax/1/delete", 404, HTTP_GET),
    ("event.settings.tax:write", "settings/tax/1/default", 404, HTTP_POST),
    ("event.settings.general:write", "comment/", 405, HTTP_GET),
    (None, "items/", 200, HTTP_GET),
    ("event.items:write", "items/add", 200, HTTP_GET),
    ("event.items:write", "items/1/up", 404, HTTP_POST),
    ("event.items:write", "items/1/down", 404, HTTP_POST),
    ("event.items:write", "items/reorder/2/", 400, HTTP_POST),
    ("event.items:write", "items/1/delete", 404, HTTP_GET),
    (None, "categories/", 200, HTTP_GET),
    # We don't have to create categories and similar objects
    # for testing this, it is enough to test that a 404 error
    # is returned instead of a 403 one.
    ("event.items:write", "categories/2/", 404, HTTP_GET),
    ("event.items:write", "categories/2/delete", 404, HTTP_GET),
    ("event.items:write", "categories/2/up", 404, HTTP_POST),
    ("event.items:write", "categories/2/down", 404, HTTP_POST),
    ("event.items:write", "categories/reorder", 400, HTTP_POST),
    ("event.items:write", "categories/add", 200, HTTP_GET),
    (None, "questions/", 200, HTTP_GET),
    (None, "questions/2/", 404, HTTP_GET),
    ("event.items:write", "questions/2/delete", 404, HTTP_GET),
    ("event.items:write", "questions/add", 200, HTTP_GET),
    (None, "questionnaires/", 200, HTTP_GET),
    (None, "quotas/", 200, HTTP_GET),
    ("event.items:write", "quotas/2/change", 404, HTTP_GET),
    ("event.items:write", "quotas/2/delete", 404, HTTP_GET),
    ("event.items:write", "quotas/add", 200, HTTP_GET),
    (None, "discounts/", 200, HTTP_GET),
    ("event.items:write", "discounts/2/", 404, HTTP_GET),
    ("event.items:write", "discounts/2/delete", 404, HTTP_GET),
    ("event.items:write", "discounts/2/up", 404, HTTP_POST),
    ("event.items:write", "discounts/2/down", 404, HTTP_POST),
    ("event.items:write", "discounts/reorder", 400, HTTP_POST),
    ("event.items:write", "discounts/add", 200, HTTP_GET),
    (None, "subevents/", 200, HTTP_GET),
    (None, "subevents/2/", 404, HTTP_GET),
    ("event.subevents:write", "subevents/2/edit", 404, HTTP_GET),
    ("event.subevents:write", "subevents/2/edit", 404, HTTP_POST),
    ("event.subevents:write", "subevents/2/delete", 404, HTTP_GET),
    ("event.subevents:write", "subevents/add", 200, HTTP_GET),
    ("event.subevents:write", "subevents/bulk_add", 200, HTTP_GET),
    ("event.subevents:write", "subevents/bulk_action", 302, HTTP_POST),
    ("event.subevents:write", "subevents/bulk_edit", 404, HTTP_POST),
    ("event.orders:read", "orders/overview/", 200, HTTP_GET),
    ("event.orders:read", "orders/", 200, HTTP_GET),
    ("event.orders:read", "orders/FOO/", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/extend", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/reactivate", 302, HTTP_GET),
    ("event.orders:write", "orders/FOO/contact", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/transition", 405, HTTP_GET),
    ("event.orders:write", "orders/FOO/checkvatid", 405, HTTP_GET),
    ("event.orders:write", "orders/FOO/resend", 405, HTTP_GET),
    ("event.orders:write", "orders/FOO/invoice", 405, HTTP_GET),
    ("event.orders:write", "orders/FOO/change", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/approve", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/deny", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/delete", 302, HTTP_GET),
    ("event.orders:write", "orders/FOO/comment", 405, HTTP_GET),
    ("event.orders:write", "orders/FOO/locale", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/sendmail", 200, HTTP_GET),
    ("event.orders:write", "orders/FOO/1/sendmail", 404, HTTP_GET),
    ("event.orders:write", "orders/import/", 200, HTTP_GET),
    ("event.orders:write", "orders/import/0ab7b081-92d3-4480-82de-2f8b056fd32f/", 404, HTTP_GET),
    ("event.orders:read", "orders/FOO/answer/5/", 404, HTTP_GET),
    ("event:cancel", "cancel/", 200, HTTP_GET),
    ("event.vouchers:write", "vouchers/add", 200, HTTP_GET),
    ("event.vouchers:write", "vouchers/bulk_add", 200, HTTP_GET),
    ("event.vouchers:read", "vouchers/", 200, HTTP_GET),
    ("event.vouchers:read", "vouchers/tags/", 200, HTTP_GET),
    ("event.vouchers:read", "vouchers/1234/", 404, HTTP_GET),
    ("event.vouchers:write", "vouchers/1234/", 404, HTTP_POST),
    ("event.vouchers:write", "vouchers/1234/delete", 404, HTTP_GET),
    ("event.orders:read", "waitinglist/", 200, HTTP_GET),
    ("event.orders:write", "waitinglist/auto_assign", 405, HTTP_GET),
    ("event.orders:write", "waitinglist/action", 405, HTTP_GET),
    ("event.orders:read", "checkins/", 200, HTTP_GET),
    ("event.orders:read", "checkinlists/", 200, HTTP_GET),
    ("event.orders:read", "checkinlists/1/", 404, HTTP_GET),
    ("event.orders:write", "checkinlists/1/bulk_action", 404, HTTP_POST),
    ("event.orders:checkin", "checkinlists/1/bulk_action", 404, HTTP_POST),
    ("event.orders:checkin", "checkinlists/1/bulk_revert", 404, HTTP_POST),
    ("event.orders:read", "checkinlists/1/simulator", 404, HTTP_POST),
    ("event.settings.general:write", "checkinlists/add", 200, HTTP_GET),
    ("event.settings.general:write", "checkinlists/1/change", 404, HTTP_GET),
    ("event.settings.general:write", "checkinlists/1/delete", 404, HTTP_GET),

    # bank transfer
    ("event.orders:write", "banktransfer/import/", 200, HTTP_GET),
    ("event.orders:write", "banktransfer/job/1/", 404, HTTP_GET),
    ("event.orders:write", "banktransfer/action/", 200, HTTP_GET),
    ("event.orders:write", "banktransfer/refunds/", 200, HTTP_GET),
    ("event.orders:write", "banktransfer/export/1/", 404, HTTP_GET),
    ("event.orders:write", "banktransfer/sepa-export/1/", 404, HTTP_GET),
]


@pytest.mark.django_db
@pytest.mark.parametrize("perm,url,code,http_method", event_permission_urls)
def test_wrong_event_permission(perf_patch, client, env, perm, url, code, http_method):
    t = Team(
        pk=2, organizer=env[2], all_events=True
    )
    if not perm:
        pytest.skip()
    t.all_event_permissions = False
    t.limit_event_permissions.pop(perm, None)
    t.save()
    t.members.add(env[1])
    client.login(email='dummy@dummy.dummy', password='dummy')
    if http_method and http_method == HTTP_POST:
        response = client.post('/control/event/dummy/dummy/' + url)
    else:
        response = client.get('/control/event/dummy/dummy/' + url)
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("perm,url,code,http_method", event_permission_urls)
def test_limited_event_permission_for_other_event(perf_patch, client, env, perm, url, code, http_method):
    event2 = Event.objects.create(
        organizer=env[2], name='Dummy', slug='dummy2',
        date_from=now(), plugins='pretix.plugins.banktransfer'
    )
    t = Team.objects.create(pk=2, organizer=env[2], all_event_permissions=True)
    t.members.add(env[1])
    t.limit_events.add(event2)

    client.login(email='dummy@dummy.dummy', password='dummy')
    if http_method and http_method == HTTP_POST:
        response = client.post('/control/event/dummy/dummy/' + url)
    else:
        response = client.get('/control/event/dummy/dummy/' + url)
    assert response.status_code == 404


@pytest.mark.django_db
def test_current_permission(client, env):
    t = Team(
        pk=2, organizer=env[2], all_events=True
    )
    setattr(t, 'event.settings.general:write', True)
    t.all_event_permissions = False
    t.limit_event_permissions['event.settings.general:write'] = True
    t.save()
    t.members.add(env[1])

    client.login(email='dummy@dummy.dummy', password='dummy')
    response = client.get('/control/event/dummy/dummy/settings/')
    assert response.status_code == 200
    t.limit_event_permissions.pop('event.settings.general:write', None)
    t.save()
    response = client.get('/control/event/dummy/dummy/settings/')
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("perm,url,code,http_method", event_permission_urls)
def test_correct_event_permission_all_events(perf_patch, client, env, perm, url, code, http_method):
    t = Team(pk=2, organizer=env[2], all_events=True)
    t.all_event_permissions = False
    t.limit_event_permissions[perm] = True
    t.save()
    t.members.add(env[1])
    client.login(email='dummy@dummy.dummy', password='dummy')
    session = client.session
    session['pretix_auth_login_time'] = int(time.time())
    session.save()
    if http_method and http_method == HTTP_POST:
        response = client.post('/control/event/dummy/dummy/' + url)
    else:
        response = client.get('/control/event/dummy/dummy/' + url)
    assert response.status_code == code


@pytest.mark.django_db
@pytest.mark.parametrize("perm,url,code,http_method", event_permission_urls)
def test_correct_event_permission_limited(perf_patch, client, env, perm, url, code, http_method):
    t = Team(pk=2, organizer=env[2])
    t.all_event_permissions = False
    t.limit_event_permissions[perm] = True
    t.save()
    t.members.add(env[1])
    t.limit_events.add(env[0])
    client.login(email='dummy@dummy.dummy', password='dummy')
    session = client.session
    session['pretix_auth_login_time'] = int(time.time())
    session.save()
    if http_method and http_method == HTTP_POST:
        response = client.post('/control/event/dummy/dummy/' + url)
    else:
        response = client.get('/control/event/dummy/dummy/' + url)
    assert response.status_code == code


@pytest.mark.django_db
@pytest.mark.parametrize("url", organizer_urls)
def test_wrong_organizer(perf_patch, client, env, url):
    client.login(email='dummy@dummy.dummy', password='dummy')
    response = client.get('/control/' + url)
    # These permission violations do not yield a 403 error, but
    # a 404 error to prevent information leakage
    assert response.status_code == 404


organizer_permission_urls = [
    ("organizer.teams:write", "organizer/dummy/teams", 200),
    ("organizer.teams:write", "organizer/dummy/team/add", 200),
    ("organizer.teams:write", "organizer/dummy/team/1/", 200),
    ("organizer.teams:write", "organizer/dummy/team/1/edit", 200),
    ("organizer.teams:write", "organizer/dummy/team/1/delete", 200),
    ("organizer.settings.general:write", "organizer/dummy/edit", 200),
    ("organizer.settings.general:write", "organizer/dummy/settings/plugins", 200),
    ("organizer.settings.general:write", "organizer/dummy/settings/plugins/pretix.plugins.sendmail/events", 200),
    ("organizer.settings.general:write", "organizer/dummy/settings/email", 200),
    ("organizer.settings.general:write", "organizer/dummy/settings/email/setup", 200),
    ("organizer.outgoingmails:read", "organizer/dummy/outgoingmails", 200),
    ("organizer.outgoingmails:read", "organizer/dummy/outgoingmail/1/", 404),
    ("organizer.outgoingmails:read", "organizer/dummy/outgoingmail/bulk_action", 405),
    ("organizer.devices:read", "organizer/dummy/devices", 200),
    ("organizer.devices:read", "organizer/dummy/devices/select2", 200),
    ("organizer.devices:write", "organizer/dummy/device/add", 200),
    ("organizer.devices:write", "organizer/dummy/device/1/edit", 404),
    ("organizer.devices:write", "organizer/dummy/device/1/connect", 404),
    ("organizer.devices:write", "organizer/dummy/device/1/revoke", 404),
    ("organizer.devices:read", "organizer/dummy/gates", 200),
    ("organizer.devices:read", "organizer/dummy/gates/select2", 200),
    ("organizer.devices:write", "organizer/dummy/gate/add", 200),
    ("organizer.devices:write", "organizer/dummy/gate/1/edit", 404),
    ("organizer.devices:write", "organizer/dummy/gate/1/delete", 404),
    ("organizer.settings.general:write", "organizer/dummy/properties", 200),
    ("organizer.settings.general:write", "organizer/dummy/property/add", 200),
    ("organizer.settings.general:write", "organizer/dummy/property/1/edit", 404),
    ("organizer.settings.general:write", "organizer/dummy/property/1/delete", 404),
    ("organizer.settings.general:write", "organizer/dummy/channels", 200),
    ("organizer.settings.general:write", "organizer/dummy/channel/add", 200),
    ("organizer.settings.general:write", "organizer/dummy/channel/web/edit", 200),
    ("organizer.settings.general:write", "organizer/dummy/channel/web/delete", 200),
    ("organizer.settings.general:write", "organizer/dummy/membershiptypes", 200),
    ("organizer.settings.general:write", "organizer/dummy/membershiptype/add", 200),
    ("organizer.settings.general:write", "organizer/dummy/membershiptype/1/edit", 404),
    ("organizer.settings.general:write", "organizer/dummy/membershiptype/1/delete", 404),
    ("organizer.settings.general:write", "organizer/dummy/ssoproviders", 200),
    ("organizer.settings.general:write", "organizer/dummy/ssoprovider/add", 200),
    ("organizer.settings.general:write", "organizer/dummy/ssoprovider/1/edit", 404),
    ("organizer.settings.general:write", "organizer/dummy/ssoprovider/1/delete", 404),
    ("organizer.customers:read", "organizer/dummy/customers", 200),
    ("organizer.customers:write", "organizer/dummy/customer/ABC/edit", 404),
    ("organizer.customers:write", "organizer/dummy/customer/ABC/anonymize", 404),
    ("organizer.customers:write", "organizer/dummy/customer/ABC/membership/add", 404),
    ("organizer.customers:write", "organizer/dummy/customer/ABC/membership/1/edit", 404),
    ("organizer.customers:read", "organizer/dummy/customer/ABC/", 404),
    ("organizer.reusablemedia:read", "organizer/dummy/reusable_media", 200),
    ("organizer.reusablemedia:write", "organizer/dummy/reusable_media/1/edit", 404),
    ("organizer.reusablemedia:read", "organizer/dummy/reusable_media/1/", 404),
    ("organizer.giftcards:read", "organizer/dummy/giftcards", 200),
    ("organizer.giftcards:write", "organizer/dummy/giftcard/add", 200),
    ("organizer.giftcards:read", "organizer/dummy/giftcard/1/", 404),
    ("organizer.giftcards:write", "organizer/dummy/giftcard/1/edit", 404),
    ("organizer.settings.general:write", "organizer/dummy/giftcards/acceptance", 200),
    ("organizer.settings.general:write", "organizer/dummy/giftcards/acceptance/invite", 200),

    # bank transfer
    ("event.orders:write", "organizer/dummy/banktransfer/import/", 200),
    ("event.orders:write", "organizer/dummy/banktransfer/job/1/", 404),
    ("event.orders:write", "organizer/dummy/banktransfer/action/", 200),
    # ("event.orders:write", "organizer/dummy/banktransfer/refunds/", 200), special case, tested in plugin tests
    # ("event.orders:write", "organizer/dummy/banktransfer/export/1/", 404), special case, tested in plugin tests
    ("event.orders:write", "organizer/dummy/banktransfer/sepa-export/1/", 404),
]


@pytest.mark.django_db
@pytest.mark.parametrize("perm,url,code", organizer_permission_urls)
def test_wrong_organizer_permission(perf_patch, client, env, perm, url, code):
    t = Team(pk=2, organizer=env[2], all_events=True)
    t.all_organizer_permissions = False
    t.limit_organizer_permissions.pop(perm, None)
    t.all_event_permissions = False
    t.limit_event_permissions.pop(perm, None)
    t.save()
    t.members.add(env[1])
    client.login(email='dummy@dummy.dummy', password='dummy')
    response = client.get('/control/' + url)
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("perm,url,code", organizer_permission_urls)
def test_correct_organizer_permission(perf_patch, client, env, perm, url, code):
    t = Team(pk=2, organizer=env[2], all_events=True)
    if perm.startswith("event."):
        t.all_organizer_permissions = False
        t.all_event_permissions = False
        t.limit_event_permissions[perm] = True
    else:
        t.all_organizer_permissions = False
    t.limit_organizer_permissions[perm] = True
    t.save()
    t.members.add(env[1])
    client.login(email='dummy@dummy.dummy', password='dummy')
    client.session['pretix_auth_login_time'] = int(time.time())
    client.session.save()
    response = client.get('/control/' + url)
    assert response.status_code == code
