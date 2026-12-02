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
from datetime import datetime, timezone

import pytest
from django_scopes import scopes_disabled


from pretix.base.models import Event, Question, QuestionnaireRow
from pretix.base.models.orders import QuestionAnswer, QuestionnaireRenderer
from pretix.base.models import Organizer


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
