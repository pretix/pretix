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
import importlib
import json
from datetime import datetime, timezone

import pytest
from django_scopes import scopes_disabled
from django_test_migrations import sql
from django_test_migrations.contrib.unittest_case import MigratorTestCase

from pretix.base.models import Event, Organizer, Question, QuestionnaireRow
from pretix.base.models.orders import QuestionAnswer, QuestionnaireRenderer


@pytest.fixture
@scopes_disabled()
def organizer():
    return Organizer.objects.create(name='Dummy', slug='dummy', plugins='pretix.plugins.banktransfer')


@pytest.fixture
@scopes_disabled()
def event(organizer):
    e = Event.objects.create(
        organizer=organizer, name='Dummy', slug='dummy',
        date_from=datetime(2017, 12, 27, 10, 0, 0, tzinfo=timezone.utc),
        plugins='pretix.plugins.banktransfer,pretix.plugins.ticketoutputpdf,tests.testdummy',
        is_public=True
    )
    e.settings.timezone = 'Europe/Berlin'
    return e


@pytest.mark.django_db
def test_questionnaire_renderer(event):
    with scopes_disabled():
        q1 = event.questions.create(type=Question.TYPE_BOOLEAN)
        q2 = event.questions.create(type=Question.TYPE_STRING)
        q3 = event.questions.create(type=Question.TYPE_STRING)
    qrows = [
        QuestionnaireRow(pk=1, user_datafield=q1, required=False),
        QuestionnaireRow(pk=2, user_datafield=q2, required=True, dependency_values=['True']),
    ]
    qrows[1].dependency_question = qrows[0]

    renderer = QuestionnaireRenderer(qrows, {}, [QuestionAnswer(question=q1, answer='False'), QuestionAnswer(question=q3, answer='meow')])
    assert not renderer.row_is_required(qrows[0])
    assert not renderer.row_is_required(qrows[1])
    assert renderer.asked_questions == {q1.pk}

    renderer = QuestionnaireRenderer(qrows, {}, [QuestionAnswer(question=q1, answer='True'), QuestionAnswer(question=q3, answer='meow')])
    assert not renderer.row_is_required(qrows[0])
    assert renderer.row_is_required(qrows[1])
    assert renderer.asked_questions == {q1.pk, q2.pk}
    assert len(renderer.leftovers) == 1
    assert renderer.leftovers[0].user_datafield == q3
    assert renderer.leftovers[0].answer.answer == 'meow'


UNSET_SYSTEM_QUESTION_ORDER = {
    'attendee_name_parts': 0,
    'attendee_email': 0,
    'company': 0,
    'street': 0,
    'zipcode': 0,
    'city': 0,
    'country': 0,
}


def test_migration_fakequestions():
    migration_module = importlib.import_module('pretix.base.migrations.0312_questionnaire_questionnairechild')
    fqs = migration_module.get_fake_questions({
        'system_question_order': json.dumps(UNSET_SYSTEM_QUESTION_ORDER), 'attendee_data_explanation_text': {'en': 'Some explanation text'},
        'attendee_names_asked': 'True', 'attendee_names_required': 'False', 'attendee_emails_asked': 'True', 'attendee_emails_required': 'True',
    }, [])
    fqs = sorted(fqs, key=lambda fq: fq.position)
    assert [fq.id for fq in fqs] == [None, '@attendee_name_parts', '@attendee_email']
    assert fqs[0].help_text['en'] == 'Some explanation text'


def no_op(*args, **kwargs):
    pass

sql.flush_django_migrations_table = no_op


class TestDirectMigration(MigratorTestCase):

    migrate_from = ('pretixbase', '0311_fix_unshredded_invoices')
    migrate_to = ('pretixbase', '0313_alter_item_personalized_and_more')

    def prepare(self):
        """Prepare some data before the migration."""
        Organizer = self.old_state.apps.get_model('pretixbase', 'Organizer')
        Event_SettingsStore = self.old_state.apps.get_model('pretixbase', 'Event_SettingsStore')
        with scopes_disabled():
            organizer = Organizer.objects.create(slug='migtest')
            event = organizer.events.create(slug='noitems')
            Event_SettingsStore.objects.create(object=event, key='attendee_data_explanation_text',
                                               value='{"en":"Some explanation text"}')
            Event_SettingsStore.objects.create(object=event, key='attendee_names_asked', value='True')
            Event_SettingsStore.objects.create(object=event, key='attendee_emails_asked', value='True')
            Event_SettingsStore.objects.create(object=event, key='attendee_emails_required', value='True')
            event.questions.create(question='Shirt size', type='S', required=False)

            event = organizer.events.create(slug='onlypersonalized')
            Event_SettingsStore.objects.create(object=event, key='attendee_data_explanation_text',
                                               value='{"en":"Some explanation text"}')
            Event_SettingsStore.objects.create(object=event, key='attendee_names_asked', value='True')
            Event_SettingsStore.objects.create(object=event, key='attendee_emails_asked', value='True')
            Event_SettingsStore.objects.create(object=event, key='attendee_emails_required', value='True')
            q = event.questions.create(question='Shirt size', type='S', required=False)
            i1 = event.items.create(name='Regular ticket', price='20.00', admission=True, personalized=True)
            i2 = event.items.create(name='Discount ticket', price='10.00', admission=True, personalized=True)
            q.items.set([i1, i2])

    def test_migration_main0313(self):
        Event = self.new_state.apps.get_model('pretixbase', 'Event')
        QuestionnaireRow = self.new_state.apps.get_model('pretixbase', 'QuestionnaireRow')
        Event_SettingsStore = self.new_state.apps.get_model('pretixbase', 'Event_SettingsStore')
        with scopes_disabled():
            e1 = Event.objects.get(slug='noitems')
            assert e1.questionnaires.count() == 2
            assert QuestionnaireRow.objects.filter(questionnaire__event=e1).count() == 4

            assert QuestionnaireRow.objects.filter(questionnaire__event=e1).values_list('label', flat=True) == ['', 'Attendee name', 'Attendee email', 'Shirt size']
            assert QuestionnaireRow.objects.filter(questionnaire__event=e1).values_list('help_text', flat=True) == ['{"en":"Some explanation text"}', '', '', '']

            e2 = Event.objects.get(slug='onlypersonalized')
            q = e2.questionnaires.get()
            assert q.compat_personalization is True
            assert q.rows.count() == 4
            assert q.items.count() == 2


@pytest.mark.django_db()
def test_migration_grouping(migrator):
    old_state = migrator.apply_initial_migration(('pretixbase', '0311_fix_unshredded_invoices'))
    Organizer = old_state.apps.get_model('pretixbase', 'Organizer')
    Event_SettingsStore = old_state.apps.get_model('pretixbase', 'Event_SettingsStore')
    with scopes_disabled():
        organizer = Organizer.objects.create(slug='migtest')
        event = organizer.events.create(slug='noitems')
        Event_SettingsStore.objects.create(object=event, key='attendee_data_explanation_text',
                                           value='{"en":"Some explanation text"}')
        Event_SettingsStore.objects.create(object=event, key='attendee_names_asked', value='True')
        Event_SettingsStore.objects.create(object=event, key='attendee_emails_asked', value='True')
        Event_SettingsStore.objects.create(object=event, key='attendee_emails_required', value='True')
        event.questions.create(question='Shirt size', type='S', required=False)

        event = organizer.events.create(slug='onlypersonalized')
        Event_SettingsStore.objects.create(object=event, key='attendee_data_explanation_text',
                                           value='{"en":"Some explanation text"}')
        Event_SettingsStore.objects.create(object=event, key='attendee_names_asked', value='True')
        Event_SettingsStore.objects.create(object=event, key='attendee_emails_asked', value='True')
        Event_SettingsStore.objects.create(object=event, key='attendee_emails_required', value='True')
        q = event.questions.create(question='Shirt size', type='S', required=False)
        i1 = event.items.create(name='Regular ticket', price='20.00', admission=True, personalized=True)
        i2 = event.items.create(name='Discount ticket', price='10.00', admission=True, personalized=True)
        q.items.set([i1, i2])

    #migrator.migrate('pretixbase', '0312_questionnaire_questionnairerow')
    new_state = migrator.apply_tested_migration(('pretixbase', '0313_alter_item_personalized_and_more'))
    Event = new_state.apps.get_model('pretixbase', 'Event')
    QuestionnaireRow = new_state.apps.get_model('pretixbase', 'QuestionnaireRow')
    Event_SettingsStore = new_state.apps.get_model('pretixbase', 'Event_SettingsStore')
    with scopes_disabled():
        e1 = Event.objects.get(slug='noitems')
        assert e1.questionnaires.count() == 2
        assert QuestionnaireRow.objects.filter(questionnaire__event=e1).count() == 4

        assert QuestionnaireRow.objects.filter(questionnaire__event=e1).values_list('label', flat=True) == ['', 'Attendee name', 'Attendee email', 'Shirt size']
        assert QuestionnaireRow.objects.filter(questionnaire__event=e1).values_list('help_text', flat=True) == ['{"en":"Some explanation text"}', '', '', '']

        e2 = Event.objects.get(slug='onlypersonalized')
        q = e2.questionnaires.get()
        assert q.compat_personalization is True
        assert q.rows.count() == 4
        assert q.items.count() == 2

