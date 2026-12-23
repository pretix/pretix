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
# This file contains Apache-licensed contributions copyrighted by: Sohalt
#
# Unless required by applicable law or agreed to in writing, software distributed under the Apache License 2.0 is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations under the License.

from datetime import timedelta

import pytest
from bs4 import BeautifulSoup
from django.core import mail as djmail
from django.utils.timezone import now
from django_scopes import scopes_disabled

from pretix.base.models import Event, Organizer, Team, User


@pytest.fixture
def organizer():
    return Organizer.objects.create(name='Dummy', slug='dummy')


@pytest.fixture
def event(organizer):
    event = Event.objects.create(
        organizer=organizer, name='Dummy', slug='dummy',
        date_from=now()
    )
    return event


@pytest.fixture
def admin_team(organizer):
    return Team.objects.create(organizer=organizer, all_organizer_permissions=True, all_event_permissions=True, name='Admin team')


@pytest.fixture
def admin_user(admin_team):
    u = User.objects.create_user('dummy@dummy.dummy', 'dummy')
    admin_team.members.add(u)
    return u


@pytest.mark.django_db
def test_list_of_teams(event, admin_user, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    resp = client.get('/control/organizer/dummy/teams')
    assert 'Admin team' in resp.content.decode()


@pytest.mark.django_db
def test_team_detail_view(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    resp = client.get('/control/organizer/dummy/team/{}/'.format(admin_team.pk))
    assert 'Admin team' in resp.content.decode()
    assert admin_user.email in resp.content.decode()


def _permission_rows(content, panel):
    doc = BeautifulSoup(content, "lxml")
    rows = {}
    for dt in doc.select(".team-permissions > div")[panel].select("dt"):
        dd = dt.find_next_sibling("dd")
        for hidden in dt.select(".sr-only") + dd.select(".sr-only"):
            hidden.decompose()
        rows[dt.get_text(" ", strip=True)] = dd.get_text(" ", strip=True)
    return rows


@pytest.mark.django_db
def test_team_detail_view_all_permissions(organizer, admin_user, client):
    with scopes_disabled():
        team = Team.objects.create(
            organizer=organizer, name='Everything', all_events=True,
            all_event_permissions=True, all_organizer_permissions=True,
        )
    client.login(email='dummy@dummy.dummy', password='dummy')
    content = client.get('/control/organizer/dummy/team/{}/'.format(team.pk)).content.decode()
    assert _permission_rows(content, 0) == {'Permissions': 'All organizer permissions'}
    assert _permission_rows(content, 1) == {
        'Events': 'All events (including newly created ones)',
        'Permissions': 'All event permissions',
    }
    doc = BeautifulSoup(content, "lxml")
    assert not doc.select('.team-permissions .fa-check, .team-permissions .text-success')


@pytest.mark.django_db
def test_team_detail_view_limited_permissions(event, organizer, admin_user, client):
    with scopes_disabled():
        team = Team.objects.create(
            organizer=organizer, name='Limited', all_events=False,
            limit_event_permissions={'event.orders:read': True, 'event.orders:checkin': True},
            limit_organizer_permissions={'organizer.teams:write': True},
        )
        team.limit_events.add(event)
    client.login(email='dummy@dummy.dummy', password='dummy')
    content = client.get('/control/organizer/dummy/team/{}/'.format(team.pk)).content.decode()
    organizer_rows = _permission_rows(content, 0)
    event_rows = _permission_rows(content, 1)
    assert organizer_rows['Teams'] == 'View and change'
    assert organizer_rows['Gift cards'] == 'No access'
    assert organizer_rows['Settings'] == 'View'
    assert event_rows['Events'] == 'Dummy'
    assert event_rows['Orders'] == 'View all and check-in'
    assert '/control/event/dummy/dummy/' in content
    assert not BeautifulSoup(content, "lxml").select('.team-permissions dd.text-muted')


@pytest.mark.django_db
def test_team_detail_view_unmatched_permissions(event, organizer, admin_user, client):
    with scopes_disabled():
        team = Team.objects.create(
            organizer=organizer, name='Odd', all_events=True,
            limit_event_permissions={'event.orders:write': True},
        )
    client.login(email='dummy@dummy.dummy', password='dummy')
    content = client.get('/control/organizer/dummy/team/{}/'.format(team.pk)).content.decode()
    assert _permission_rows(content, 1)['Orders'] == 'Custom'


@pytest.mark.django_db
@pytest.mark.parametrize('all_event_permissions', [True, False])
def test_team_detail_view_no_events(event, organizer, admin_user, client, all_event_permissions):
    with scopes_disabled():
        team = Team.objects.create(
            organizer=organizer, name='Empty', all_events=False,
            all_event_permissions=all_event_permissions,
            limit_event_permissions={'event.orders:read': True},
        )
    client.login(email='dummy@dummy.dummy', password='dummy')
    content = client.get('/control/organizer/dummy/team/{}/'.format(team.pk)).content.decode()
    assert _permission_rows(content, 1) == {'Events': 'No events selected'}
    assert 'Event permissions only apply once events are selected.' not in content


def _team_with_events(organizer, count):
    with scopes_disabled():
        team = Team.objects.create(organizer=organizer, name='Events', all_events=False)
        for i in range(count):
            team.limit_events.add(Event.objects.create(
                organizer=organizer, name=f'Event {i}', slug=f'e{i}', date_from=now() + timedelta(days=i),
            ))
    return team


@pytest.mark.django_db
def test_team_detail_view_ten_events_listed(organizer, admin_user, client):
    team = _team_with_events(organizer, 10)
    client.login(email='dummy@dummy.dummy', password='dummy')
    content = client.get('/control/organizer/dummy/team/{}/'.format(team.pk)).content.decode()
    events_dd = BeautifulSoup(content, "lxml").select(".team-permissions > div")[1].select_one("dd")
    assert [a.get_text(strip=True) for a in events_dd.select("a")] == [f'Event {i}' for i in range(9, -1, -1)]
    assert '10 events' not in content


@pytest.mark.django_db
def test_team_detail_view_many_events(organizer, admin_user, client):
    team = _team_with_events(organizer, 11)
    client.login(email='dummy@dummy.dummy', password='dummy')
    content = client.get('/control/organizer/dummy/team/{}/'.format(team.pk)).content.decode()
    assert _permission_rows(content, 1)['Events'] == '11 events'
    assert 'Event 0' not in content
    events_dd = BeautifulSoup(content, "lxml").select(".team-permissions > div")[1].select_one("dd")
    assert events_dd.select_one("a")['href'] == '/control/organizer/dummy/team/{}/edit#legend-limit_events'.format(team.pk)


@pytest.mark.django_db
def test_team_edit_has_limit_events_anchor(organizer, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    content = client.get('/control/organizer/dummy/team/{}/edit'.format(admin_team.pk)).content.decode()
    assert 'id="legend-limit_events"' in content


@pytest.mark.django_db
def test_team_add_user(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    u = User.objects.create_user('dummy2@dummy.dummy', 'dummy')

    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'user': u.email
    }, follow=True)
    assert 'Admin team' in resp.content.decode()
    assert admin_user.email in resp.content.decode()
    assert u.email in resp.content.decode()
    with scopes_disabled():
        assert u in admin_team.members.all()


@pytest.mark.django_db
def test_team_create_invite(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    djmail.outbox = []

    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'user': 'foo@example.org'
    }, follow=True)
    assert 'Admin team' in resp.content.decode()
    assert admin_user.email in resp.content.decode()
    assert 'foo@example.org' in resp.content.decode()
    with scopes_disabled():
        assert admin_team.invites.first().email == 'foo@example.org'
    assert len(djmail.outbox) == 1


@pytest.mark.django_db
def test_team_create_token(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    djmail.outbox = []

    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'name': 'Test token'
    }, follow=True)
    assert 'Test token' in resp.content.decode()
    with scopes_disabled():
        assert admin_team.tokens.first().name == 'Test token'
        assert admin_team.tokens.first().token in resp.content.decode()


@pytest.mark.django_db
def test_team_remove_token(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    with scopes_disabled():
        tk = admin_team.tokens.create(name='Test token')
    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-token': str(tk.pk)
    }, follow=True)
    assert tk.token not in resp.content.decode()
    assert 'Test token' in resp.content.decode()
    tk.refresh_from_db()
    assert not tk.active


@pytest.mark.django_db
def test_team_resend_invite(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    djmail.outbox = []

    inv = admin_team.invites.create(email='foo@example.org')
    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'resend-invite': str(inv.pk)
    }, follow=True)
    assert 'Admin team' in resp.content.decode()
    assert admin_user.email in resp.content.decode()
    assert 'foo@example.org' in resp.content.decode()
    assert len(djmail.outbox) == 1


@pytest.mark.django_db
def test_team_revoke_invite(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    with scopes_disabled():
        inv = admin_team.invites.create(email='foo@example.org')
    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-invite': str(inv.pk)
    }, follow=True)
    assert 'Admin team' in resp.content.decode()
    assert admin_user.email in resp.content.decode()
    with scopes_disabled():
        assert not admin_team.invites.exists()


@pytest.mark.django_db
def test_team_remove_user(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    u = User.objects.create_user('dummy2@dummy.dummy', 'dummy')
    with scopes_disabled():
        admin_team.members.add(u)

    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-member': u.pk
    }, follow=True)
    assert 'Admin team' in resp.content.decode()
    assert admin_user.email in resp.content.decode()
    with scopes_disabled():
        assert u not in admin_team.members.all()
    assert admin_team.all_logentries().count() == 1


@pytest.mark.django_db
def test_team_remove_unknown_user(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    u = User.objects.create_user('dummy2@dummy.dummy', 'dummy')

    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-member': u.pk
    }, follow=True)
    assert 'Admin team' in resp.content.decode()
    assert admin_team.all_logentries().count() == 0


@pytest.mark.django_db
def test_team_remove_last_admin(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-member': admin_user.pk
    }, follow=True)
    assert 'alert-danger' in resp.content.decode()
    with scopes_disabled():
        assert admin_user in admin_team.members.all()

    t2 = Team.objects.create(organizer=event.organizer, name='Admin team 2')
    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-member': admin_user.pk
    }, follow=True)
    assert 'alert-danger' in resp.content.decode()
    with scopes_disabled():
        assert admin_user in admin_team.members.all()

    t2.members.add(admin_user)
    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-member': admin_user.pk
    }, follow=True)
    assert 'alert-danger' in resp.content.decode()
    with scopes_disabled():
        assert admin_user in admin_team.members.all()

    t2.limit_organizer_permissions = {"organizer.teams:write": True}
    t2.save()
    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'remove-member': admin_user.pk
    }, follow=True)
    assert 'alert-danger' not in resp.content.decode()
    with scopes_disabled():
        assert admin_user not in admin_team.members.all()


@pytest.mark.django_db
def test_create_team(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    r = client.post('/control/organizer/dummy/team/add', {
        'name': 'Foo',
        'organizer_organizer.events': "create",
        'organizer_organizer.settings.general': "EMPTY",
        'organizer_organizer.teams': "EMPTY",
        'organizer_organizer.giftcards': "EMPTY",
        'organizer_organizer.customers': "EMPTY",
        'organizer_organizer.reusablemedia': "EMPTY",
        'organizer_organizer.devices': "EMPTY",
        'organizer_organizer.seatingplans': "EMPTY",
        'organizer_organizer.outgoingmails': "EMPTY",
        'event_event.settings.general': "write",
        'event_event.settings.payment': "EMPTY",
        'event_event.settings.tax': "EMPTY",
        'event_event.settings.invoicing': "EMPTY",
        'event_event.subevents': "EMPTY",
        'event_event.items': "EMPTY",
        'event_event.orders': "EMPTY",
        'event_event.vouchers': "EMPTY",
        'event_event': "EMPTY",
        'limit_events': str(event.pk),
    }, follow=True)
    assert 'alert-success' in r.content.decode()
    with scopes_disabled():
        t = Team.objects.last()
        assert not t.all_event_permissions
        assert t.limit_event_permissions == {"event.settings.general:write": True}
        assert not t.all_organizer_permissions
        assert t.limit_organizer_permissions == {"organizer.events:create": True}
        assert list(t.limit_events.all()) == [event]
        assert list(t.members.all()) == [admin_user]


@pytest.mark.django_db
def test_update_team(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    r = client.post('/control/organizer/dummy/team/{}/edit'.format(admin_team.pk), {
        'name': 'Admin',
        'limit_events': str(event.pk),
        'all_event_permissions': 'on',
        'all_organizer_permissions': '',
        'organizer_organizer.events': "EMPTY",
        'organizer_organizer.settings.general': "EMPTY",
        'organizer_organizer.teams': "write",
        'organizer_organizer.giftcards': "EMPTY",
        'organizer_organizer.customers': "EMPTY",
        'organizer_organizer.reusablemedia': "EMPTY",
        'organizer_organizer.devices': "EMPTY",
        'organizer_organizer.seatingplans': "EMPTY",
        'organizer_organizer.outgoingmails': "EMPTY",
        'event_event.settings.general': "write",
        'event_event.settings.payment': "EMPTY",
        'event_event.settings.tax': "EMPTY",
        'event_event.settings.invoicing': "EMPTY",
        'event_event.subevents': "EMPTY",
        'event_event.items': "EMPTY",
        'event_event.orders': "EMPTY",
        'event_event.vouchers': "EMPTY",
        'event_event': "EMPTY",
    }, follow=True)
    assert 'alert-success' in r.content.decode()
    admin_team.refresh_from_db()
    assert admin_team.all_event_permissions
    assert admin_team.limit_event_permissions == {}
    assert not admin_team.all_organizer_permissions
    assert admin_team.limit_organizer_permissions == {"organizer.teams:write": True}
    with scopes_disabled():
        assert list(admin_team.limit_events.all()) == [event]


@pytest.mark.django_db
def test_update_last_team_to_be_no_admin(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    resp = client.post('/control/organizer/dummy/team/{}/edit'.format(admin_team.pk), {
        'name': 'Admin',
        'organizer_organizer.events': "write",
        'organizer_organizer.settings.general': "EMPTY",
        'organizer_organizer.teams': "EMPTY",
        'organizer_organizer.giftcards': "EMPTY",
        'organizer_organizer.customers': "EMPTY",
        'organizer_organizer.reusablemedia': "EMPTY",
        'organizer_organizer.devices': "EMPTY",
        'organizer_organizer.seatingplans': "EMPTY",
        'event_event.settings.general': "write",
        'event_event.settings.payment': "EMPTY",
        'event_event.settings.tax': "EMPTY",
        'event_event.settings.invoicing': "EMPTY",
        'event_event.subevents': "EMPTY",
        'event_event.items': "EMPTY",
        'event_event.orders': "EMPTY",
        'event_event.vouchers': "EMPTY",
        'event_event': "EMPTY",
    }, follow=True)
    assert 'alert-danger' in resp.content.decode()


@pytest.mark.django_db
def test_remove_team(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    with scopes_disabled():
        t2 = Team.objects.create(organizer=event.organizer, name='Admin team 2')
    resp = client.post('/control/organizer/dummy/team/{}/delete'.format(t2.pk), {}, follow=True)
    with scopes_disabled():
        assert Team.objects.count() == 1
    assert 'alert-success' in resp.content.decode()


@pytest.mark.django_db
def test_remove_last_admin_team(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')

    resp = client.post('/control/organizer/dummy/team/{}/delete'.format(admin_team.pk), {}, follow=True)
    with scopes_disabled():
        assert Team.objects.count() == 1
    assert 'alert-danger' in resp.content.decode()


@pytest.mark.django_db
def test_resend_invalid_invite(event, admin_user, admin_team, client):
    client.login(email='dummy@dummy.dummy', password='dummy')
    djmail.outbox = []

    with scopes_disabled():
        inv = admin_team.invites.create(email='foo@example.org')
    resp = client.post('/control/organizer/dummy/team/{}/'.format(admin_team.pk), {
        'resend-invite': inv.pk + 1
    }, follow=True)
    assert b'alert-danger' in resp.content
    assert b'Invalid invite selected.' in resp.content
    assert len(djmail.outbox) == 0


@pytest.mark.django_db
def test_invite_invalid_token(event, admin_team, client):
    with scopes_disabled():
        i = admin_team.invites.create(email='foo@bar.com')
    resp = client.get('/control/invite/foo{}bar'.format(i.token), follow=True)
    assert b'alert-danger' in resp.content
    assert b'invalid link' in resp.content


@pytest.mark.django_db
def test_invite_existing_team_member(event, admin_team, client):
    u = User.objects.create_user('dummy2@dummy.dummy', 'dummy')
    with scopes_disabled():
        admin_team.members.add(u)
        client.login(email='dummy2@dummy.dummy', password='dummy')
        i = admin_team.invites.create(email='foo@bar.com')
    resp = client.get('/control/invite/{}'.format(i.token), follow=True)
    assert b'alert-danger' in resp.content
    assert b'already are part of' in resp.content


@pytest.mark.django_db
def test_invite_authenticated(event, admin_team, client):
    u = User.objects.create_user('dummy2@dummy.dummy', 'dummy')
    client.login(email='dummy2@dummy.dummy', password='dummy')
    with scopes_disabled():
        i = admin_team.invites.create(email='foo@bar.com')
    resp = client.get('/control/invite/{}'.format(i.token), follow=True)
    assert b'alert-success' in resp.content
    with scopes_disabled():
        assert u in admin_team.members.all()
        assert not admin_team.invites.exists()


@pytest.mark.django_db
def test_invite_new_user(event, admin_team, client):
    with scopes_disabled():
        i = admin_team.invites.create(email='foo@bar.com')
    resp = client.get('/control/invite/{}'.format(i.token), follow=True)
    assert b'<form' in resp.content
    resp = client.post('/control/invite/{}'.format(i.token), {
        'email': 'dummy@example.org',
        'password': 'asdsdgfgjh1234567',
        'password_repeat': 'asdsdgfgjh1234567'
    }, follow=True)

    assert b'alert-success' in resp.content
    with scopes_disabled():
        assert admin_team.members.filter(email='dummy@example.org').exists()
        assert not admin_team.invites.exists()
