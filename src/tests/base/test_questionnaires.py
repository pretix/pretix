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
from collections import namedtuple
from datetime import datetime, timezone

import pytest
from django.core.exceptions import ValidationError
from django_scopes import scopes_disabled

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


def test_migration_regrouping():
    migration_module = importlib.import_module('pretix.base.migrations.0312_questionnaire_questionnairechild')
    mock_question = namedtuple('mock_question', [
        'id', 'position', 'question', 'help_text', 'required', 'dependency_question_id', 'dependency_values', 'items_list'
    ])
    # mock_item_info = namedtuple('mock_item_info', ['id', 'internal_name', 'name', 'personalized'])
    qs = migration_module.get_fake_questions({
        'system_question_order': json.dumps(UNSET_SYSTEM_QUESTION_ORDER), 'attendee_data_explanation_text': {'en': 'Some explanation text'},
        'attendee_names_asked': 'True', 'attendee_names_required': 'False', 'attendee_emails_asked': 'True', 'attendee_emails_required': 'True',
    }, [migration_module.DUMMY_PERSONALIZED])
    qs += [
        mock_question(1, 0, 'Shirt?', '', False, None, [], [migration_module.DUMMY_UNASSIGNED]),
        mock_question(2, 1, 'Shirt size', '', True, 1, ['True'], [migration_module.DUMMY_UNASSIGNED]),
    ]
    questionnaires = list(migration_module.group_item_questionnaires(migration_module.build_qrow_candidates(qs)))
    assert len(questionnaires) == 2
    questions, item_infos = questionnaires[1]
    assert [fq.id for fq in questions] == [None, '@attendee_name_parts', '@attendee_email']
    assert questions[0].help_text['en'] == 'Some explanation text'
    assert item_infos == [migration_module.DUMMY_PERSONALIZED]

    questions, item_infos = questionnaires[0]
    assert [fq.id for fq in questions] == [1, 2]
    assert item_infos == [migration_module.DUMMY_UNASSIGNED]


@pytest.mark.django_db
@scopes_disabled()
def test_questionnairerow_save_validation(event):
    question = event.questions.create(internal_name='meow', type='S')
    questionnaire = event.questionnaires.create(internal_name='test', type='position_purchase')
    with pytest.raises(ValidationError, match='both system_datafield and user_datafield'):
        questionnaire.rows.create(user_datafield=question, system_datafield=QuestionnaireRow.SystemDatafield.ATTENDEE_NAME_PARTS, label='foo')
    questionnaire.rows.create(user_datafield=question, label='foo')
    questionnaire.rows.create(system_datafield=QuestionnaireRow.SystemDatafield.ATTENDEE_NAME_PARTS, label='bar')
