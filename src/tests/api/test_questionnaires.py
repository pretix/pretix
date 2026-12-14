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
# This file contains Apache-licensed contributions copyrighted by: Patrick Arminio, Ture Gjørup, pajowu
#
# Unless required by applicable law or agreed to in writing, software distributed under the Apache License 2.0 is
# distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations under the License.
import copy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock

import pytest
from django_countries.fields import Country
from django_scopes import scopes_disabled
from i18nfield.strings import LazyI18nString

from pretix.base.models import (
    CartPosition, InvoiceAddress, Order, OrderPosition, Question,
    Questionnaire, QuestionnaireRow, QuestionOption,
)
from pretix.base.models.orders import OrderFee


@pytest.fixture
def category(event):
    return event.categories.create(name="Tickets")


@pytest.fixture
def category2(event2):
    return event2.categories.create(name="Tickets2")


@pytest.fixture
def category3(event, item):
    cat = event.categories.create(name="Tickets")
    item.category = cat
    item.save()
    return cat


@pytest.fixture
def order(event, item, taxrule):
    testtime = datetime(2017, 12, 1, 10, 0, 0, tzinfo=timezone.utc)

    with mock.patch('django.utils.timezone.now') as mock_now:
        mock_now.return_value = testtime
        o = Order.objects.create(
            code='FOO', event=event, email='dummy@dummy.test',
            status=Order.STATUS_PENDING, secret="k24fiuwvu8kxz3y1",
            datetime=datetime(2017, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
            expires=datetime(2017, 12, 10, 10, 0, 0, tzinfo=timezone.utc),
            sales_channel=event.organizer.sales_channels.get(identifier="web"),
            total=23, locale='en'
        )
        o.fees.create(fee_type=OrderFee.FEE_TYPE_PAYMENT, value=Decimal('0.25'), tax_rate=Decimal('19.00'),
                      tax_value=Decimal('0.05'), tax_rule=taxrule)
        InvoiceAddress.objects.create(order=o, company="Sample company", country=Country('NZ'))
        return o


@pytest.fixture
def order_position(item, order, taxrule, variations):
    op = OrderPosition.objects.create(
        order=order,
        item=item,
        variation=variations[0],
        tax_rule=taxrule,
        tax_rate=taxrule.rate,
        tax_value=Decimal("3"),
        price=Decimal("23"),
        attendee_name_parts={'full_name': "Peter"},
        secret="z3fsn8jyufm5kpk768q69gkbyr5f4h6w"
    )
    return op


@pytest.fixture
def cart_position(event, item, variations):
    testtime = datetime(2017, 12, 1, 10, 0, 0, tzinfo=timezone.utc)

    with mock.patch('django.utils.timezone.now') as mock_now:
        mock_now.return_value = testtime
        c = CartPosition.objects.create(
            event=event,
            item=item,
            datetime=testtime,
            expires=testtime + timedelta(days=1),
            variation=variations[0],
            price=Decimal("23"),
            cart_id="z3fsn8jyufm5kpk768q69gkbyr5f4h6w"
        )
        return c


@pytest.fixture
def item(event):
    item = event.items.create(name="Budget Ticket", default_price=23)
    item.meta_values.create(property=event.item_meta_properties.first(), value="Tuesday")
    return item


@pytest.fixture
def item2(event):
    return event.items.create(name="Expensive Ticket", default_price=230)


@pytest.fixture
def personalized_item(event, questionnaire, attendee_data_questionnaire):
    item = event.items.create(name="Personalized Ticket", default_price=23, admission=True)
    item.questionnaires.set([attendee_data_questionnaire, questionnaire])
    return item


TEST_ITEM_RES = {
    "name": {"en": "Budget Ticket"},
    "internal_name": None,
    "default_price": "23.00",
    "sales_channels": ["bar", "baz", "web"],
    "all_sales_channels": True,
    "limit_sales_channels": [],
    "category": None,
    "active": True,
    "description": None,
    "free_price": False,
    "tax_rate": "0.00",
    "tax_rule": None,
    "admission": False,
    "personalized": False,
    "issue_giftcard": False,
    "position": 0,
    "generate_tickets": None,
    "allow_waitinglist": True,
    "picture": None,
    "available_from": None,
    "available_until": None,
    "available_from_mode": "hide",
    "available_until_mode": "hide",
    "require_bundling": False,
    "require_voucher": False,
    "hide_without_voucher": False,
    "allow_cancel": True,
    "min_per_order": None,
    "max_per_order": None,
    "hidden_if_available": None,
    "hidden_if_item_available": None,
    "hidden_if_item_available_mode": "hide",
    "checkin_attention": False,
    "checkin_text": None,
    "has_variations": False,
    "require_approval": False,
    "variations": [],
    "addons": [],
    "bundles": [],
    "program_times": [],
    "show_quota_left": None,
    "original_price": None,
    "free_price_suggestion": None,
    "meta_data": {
        "day": "Tuesday"
    },
    "require_membership": False,
    "require_membership_hidden": False,
    "require_membership_types": [],
    "grant_membership_type": None,
    "grant_membership_duration_like_event": True,
    "grant_membership_duration_days": 0,
    "grant_membership_duration_months": 0,
    "media_policy": None,
    "media_type": None,
    "validity_mode": None,
    "validity_fixed_from": None,
    "validity_fixed_until": None,
    "validity_dynamic_duration_minutes": None,
    "validity_dynamic_duration_hours": None,
    "validity_dynamic_duration_days": None,
    "validity_dynamic_duration_months": None,
    "validity_dynamic_start_choice": False,
    "validity_dynamic_start_choice_day_limit": None,
    "questionnaires": [],
}


@pytest.fixture
def orderquestionnaire(event, item):
    questionnaire = event.questionnaires.create(type='order_purchase', internal_name='Order questions')
    return questionnaire


@pytest.fixture
def orderquestion(event, orderquestionnaire):
    q = event.questions.create(container_type=Question.ContainerType.ORDER, internal_name="Order comment", type="S", identifier="COMMENT")
    orderquestionnaire.rows.create(user_datafield=q, label=LazyI18nString('Order comment'), required=False)
    return q


@pytest.fixture
def questionnaire(event, item):
    with scopes_disabled():
        questionnaire = event.questionnaires.create(type='position_purchase', internal_name='Clothes questions')
        questionnaire.items.add(item)
    return questionnaire


@pytest.fixture
def question(event, questionnaire):
    q = event.questions.create(container_type='P', internal_name="T-Shirt size", type="C", identifier="ABC")
    q.options.create(answer="XL", identifier="LVETRWVU")
    questionnaire.rows.create(user_datafield=q, label=LazyI18nString('T-Shirt size'), required=True, help_text={"en": "This is an example question"})
    return q


@pytest.fixture
def attendee_data_questionnaire(event):
    questionnaire = event.questionnaires.create(type='position_purchase', internal_name='Attendee data', compat_personalization=True)
    questionnaire.rows.create(system_datafield='@attendee_name_parts', label=LazyI18nString('Attendee name'))
    return questionnaire


@pytest.fixture
def checkin_questionnaire(event, item):
    with scopes_disabled():
        questionnaire = event.questionnaires.create(type='position_checkin', internal_name='Check-in questions', position=2)
        questionnaire.items.add(item)
    return questionnaire


@pytest.fixture
def checkin_question(event, checkin_questionnaire):
    q = event.questions.create(container_type='P', internal_name="Student ID checked", type="B", identifier="STUDENT")
    checkin_questionnaire.rows.create(user_datafield=q, label=LazyI18nString('Student ID checked'), required=True)
    return q


TEST_POSITION_DATAFIELD_RES = {
    "question": {"en": "T-Shirt size"},
    "type": "C",
    "required": True,
    "items": [],
    "ask_during_checkin": False,
    "show_during_checkin": False,
    "hidden": False,
    "print_on_invoice": False,
    "identifier": "ABC",
    "position": 0,
    "dependency_question": None,
    "dependency_value": None,
    "dependency_values": [],
    "valid_number_min": None,
    "valid_number_max": None,
    "valid_date_min": None,
    "valid_date_max": None,
    "valid_datetime_min": None,
    "valid_datetime_max": None,
    "valid_file_portrait": False,
    "valid_string_length_min": None,
    "valid_string_length_max": None,
    "help_text": {"en": "This is an example question"},
    "options": [
        {
            "id": 0,
            "position": 0,
            "identifier": "LVETRWVU",
            "answer": {"en": "XL"}
        }
    ]
}

TEST_POSITION_CHECKIN_QUESTION_RES = {
    "question": {"en": "Student ID checked"},
    "type": "B",
    "required": True,
    "items": [],
    "ask_during_checkin": True,
    "show_during_checkin": False,
    "hidden": False,
    "print_on_invoice": False,
    "identifier": "STUDENT",
    "position": 0,
    "dependency_question": None,
    "dependency_value": None,
    "dependency_values": [],
    "valid_number_min": None,
    "valid_number_max": None,
    "valid_date_min": None,
    "valid_date_max": None,
    "valid_datetime_min": None,
    "valid_datetime_max": None,
    "valid_file_portrait": False,
    "valid_string_length_min": None,
    "valid_string_length_max": None,
    "help_text": None,
    "options": []
}

TEST_ORDER_DATAFIELD_RES = {
    'internal_name': 'Order comment',
    'identifier': 'COMMENT',
    'type': 'S',
    'show_during_checkin': False,
    'print_on_invoice': False,
    'print_on_invoice_label': None,
    'valid_number_min': None,
    'valid_number_max': None,
    'valid_date_min': None,
    'valid_date_max': None,
    'valid_datetime_min': None,
    'valid_datetime_max': None,
    'valid_string_length_max': None,
    'valid_string_length_min': None,
    'valid_file_portrait': False,
    'options': [],
}

TEST_ATTENDEE_NAME_COMPAT_QUESTION_RES = {
    "question": {"en": "Name"},
    "type": "S",
    "required": False,
    "items": [],
    "ask_during_checkin": False,
    "show_during_checkin": False,
    "hidden": False,
    "print_on_invoice": False,
    "identifier": "@attendee_name_parts:full_name",
    "position": 0,
    "dependency_question": None,
    "dependency_value": None,
    "dependency_values": [],
    "valid_number_min": None,
    "valid_number_max": None,
    "valid_date_min": None,
    "valid_date_max": None,
    "valid_datetime_min": None,
    "valid_datetime_max": None,
    "valid_file_portrait": False,
    "valid_string_length_min": None,
    "valid_string_length_max": None,
    "help_text": None,
    "options": []
}


TEST_DATAFIELD_RES = {
    "internal_name": "T-Shirt size",
    "type": "C",
    "show_during_checkin": False,
    "print_on_invoice": False,
    "print_on_invoice_label": None,
    "identifier": "ABC",
    "valid_number_min": None,
    "valid_number_max": None,
    "valid_date_min": None,
    "valid_date_max": None,
    "valid_datetime_min": None,
    "valid_datetime_max": None,
    "valid_file_portrait": False,
    "valid_string_length_min": None,
    "valid_string_length_max": None,
    "options": [
        {
            "id": 0,
            "position": 0,
            "identifier": "LVETRWVU",
            "answer": {"en": "XL"}
        }
    ]
}


@pytest.mark.django_db
def test_question_list_public_compat(token_client, organizer, event, question, checkin_question, personalized_item, item):
    res = dict(TEST_POSITION_DATAFIELD_RES)
    res["id"] = question.pk
    res["items"] = [item.pk, personalized_item.pk]
    res["options"][0]["id"] = question.options.first().pk

    ch_res = dict(TEST_POSITION_CHECKIN_QUESTION_RES)
    ch_res["id"] = checkin_question.pk
    ch_res["items"] = [item.pk]
    ch_res["position"] = 1

    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/'.format(organizer.slug, event.slug))
    assert resp.status_code == 200
    assert [res, ch_res] == resp.data['results']
    assert 'deprecation_warning' in resp.data

    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/?required=true'.format(
        organizer.slug, event.slug
    ))
    assert [res, ch_res] == resp.data['results']
    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/?ask_during_checkin=false'.format(
        organizer.slug, event.slug
    ))
    assert [res] == resp.data['results']
    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/?identifier=ABC'.format(
        organizer.slug, event.slug
    ))
    assert [res] == resp.data['results']
    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/?required=false'.format(
        organizer.slug, event.slug
    ))
    assert [] == resp.data['results']
    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/?identifier=DEF'.format(
        organizer.slug, event.slug
    ))
    assert [] == resp.data['results']
    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/?ask_during_checkin=true'.format(
        organizer.slug, event.slug
    ))
    ch_res["position"] = 0
    assert [ch_res] == resp.data['results']


@pytest.mark.django_db
def test_question_detail_public_compat(token_client, organizer, event, question, item):
    res = dict(TEST_POSITION_DATAFIELD_RES)

    res["id"] = question.pk
    res["items"] = [item.pk]
    res["options"][0]["id"] = question.options.first().pk

    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/{}/'.format(organizer.slug, event.slug,
                                                                                   question.pk))
    assert resp.status_code == 200
    del resp.data['deprecation_warning']
    assert res == resp.data


@pytest.mark.django_db
def test_question_list_pretixpos_compat(
        device_client, device, organizer, event, question, attendee_data_questionnaire, questionnaire,
        checkin_question, checkin_questionnaire,
        item, item2, personalized_item
):
    with scopes_disabled():
        device.software_brand = 'pretixPOS'
        device.save()
        questionnaire.position = 1
        questionnaire.save()
    compat_res = dict(TEST_ATTENDEE_NAME_COMPAT_QUESTION_RES)
    compat_res["id"] = QuestionnaireRow.cook_id_from_parts(attendee_data_questionnaire.pk, None, '@attendee_name_parts:full_name')
    compat_res["questionnaire_id"] = attendee_data_questionnaire.pk
    compat_res["items"] = [personalized_item.pk]

    res = dict(TEST_POSITION_DATAFIELD_RES)
    res["id"] = QuestionnaireRow.cook_id_from_parts(questionnaire.pk, question.pk, None)
    res["questionnaire_id"] = questionnaire.pk
    res["items"] = [item.pk, personalized_item.pk]
    res["position"] = 1000000001
    res["options"][0]["id"] = question.options.first().pk

    ch_res = dict(TEST_POSITION_CHECKIN_QUESTION_RES)
    ch_res["id"] = QuestionnaireRow.cook_id_from_parts(checkin_questionnaire.pk, checkin_question.pk, None)
    ch_res["questionnaire_id"] = checkin_questionnaire.pk
    ch_res["items"] = [item.pk]
    ch_res["position"] = 2000000001

    resp = device_client.get('/api/v1/organizers/{}/events/{}/questions/'.format(organizer.slug, event.slug))
    assert resp.status_code == 200
    assert compat_res == resp.data['results'][0]
    assert res == resp.data['results'][1]
    assert [compat_res, res, ch_res] == resp.data['results']

    with scopes_disabled():
        q2 = item2.questionnaires.create(event=event, type='position_purchase', internal_name='Item 2 questions', position=3)
        q2.rows.create(user_datafield=question, label=LazyI18nString('T-Shirt size 2'), required=True, help_text={"en": "This is an example question 2"})

    res2 = dict(res)
    res2["id"] = QuestionnaireRow.cook_id_from_parts(q2.pk, question.pk, None)
    res2["questionnaire_id"] = q2.pk
    res2["items"] = [item2.pk]
    res2["position"] = 3000000001
    res2["question"] = {"en": "T-Shirt size 2"}
    res2["help_text"] = {"en": "This is an example question 2"}

    resp = device_client.get('/api/v1/organizers/{}/events/{}/questions/'.format(organizer.slug, event.slug))
    assert resp.status_code == 200
    assert [compat_res, res, ch_res, res2] == resp.data['results']


@pytest.mark.django_db
def test_order_datafield_list(token_client, organizer, event, orderquestion, item):
    res = copy.copy(TEST_ORDER_DATAFIELD_RES)
    res['id'] = orderquestion.pk

    resp = token_client.get('/api/v1/organizers/{}/events/{}/datafields/order/'.format(organizer.slug, event.slug))
    assert resp.status_code == 200
    assert [res] == resp.data['results']

    resp = token_client.get('/api/v1/organizers/{}/events/{}/datafields/order/?identifier=COMMENT'.format(
        organizer.slug, event.slug
    ))
    assert [res] == resp.data['results']
    resp = token_client.get('/api/v1/organizers/{}/events/{}/datafields/order/?identifier=DEF'.format(
        organizer.slug, event.slug
    ))
    assert [] == resp.data['results']


@pytest.mark.django_db
def test_order_datafield_update_by_identifier(token_client, organizer, event, orderquestion):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/datafields/order/{}/'.format(organizer.slug, event.slug, orderquestion.identifier),
        {
            "internal_name": "What's your shoe size?",
            "type": "N",
        },
        format='json'
    )
    assert resp.status_code == 200
    with scopes_disabled():
        orderquestion = Question.objects.get(pk=resp.data['id'])
    assert orderquestion.internal_name == "What's your shoe size?"
    assert orderquestion.type == "N"


@pytest.mark.parametrize(
    "container_urlpart,container_type",
    [
        ('order', 'O'),
        ('position', 'P'),
    ]
)
@pytest.mark.django_db
def test_datafield_create(token_client, organizer, event, event2, item, container_urlpart, container_type):
    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/datafields/{}/'.format(organizer.slug, event.slug, container_urlpart),
        {
            "internal_name": "What's your name?",
            "type": "S",
            "identifier": None
        },
        format='json'
    )
    assert resp.status_code == 201
    with scopes_disabled():
        question = Question.objects.get(pk=resp.data['id'])
        assert question.container_type == container_type
        assert question.internal_name == "What's your name?"
        assert question.type == "S"
        assert question.identifier is not None

    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/datafields/{}/'.format(organizer.slug, event.slug, container_urlpart),
        {
            "internal_name": "What's your name?",
            "type": "S",
            "identifier": question.identifier
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.content.decode() == '{"identifier":["This identifier is already used for a different question."]}'

    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/datafields/{}/'.format(organizer.slug, event.slug, container_urlpart),
        {
            "internal_name": "What's your name?",
            "type": "S",
            "identifier": None,
        },
        format='json'
    )
    assert resp.status_code == 201
    with scopes_disabled():
        question = Question.objects.get(pk=resp.data['id'])
        assert question.container_type == container_type
        assert question.internal_name == "What's your name?"
        assert question.type == "S"
        assert question.identifier is not None


@pytest.mark.django_db
def test_position_datafield_list(token_client, organizer, event, question, item):
    res = dict(TEST_DATAFIELD_RES)
    res["id"] = question.pk
    res["options"][0]["id"] = question.options.first().pk

    resp = token_client.get('/api/v1/organizers/{}/events/{}/datafields/position/'.format(organizer.slug, event.slug))
    assert resp.status_code == 200
    assert [res] == resp.data['results']

    resp = token_client.get('/api/v1/organizers/{}/events/{}/datafields/position/?identifier=ABC'.format(
        organizer.slug, event.slug
    ))
    assert [res] == resp.data['results']
    resp = token_client.get('/api/v1/organizers/{}/events/{}/datafields/position/?identifier=DEF'.format(
        organizer.slug, event.slug
    ))
    assert [] == resp.data['results']


@pytest.mark.django_db
def test_position_datafield_update_by_identifier(token_client, organizer, event, question):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/datafields/position/{}/'.format(organizer.slug, event.slug, question.identifier),
        {
            "internal_name": "What's your shoe size?",
            "type": "N",
        },
        format='json'
    )
    assert resp.status_code == 200
    with scopes_disabled():
        question = Question.objects.get(pk=resp.data['id'])
    assert question.internal_name == "What's your shoe size?"
    assert question.type == "N"


@pytest.mark.django_db
def test_position_datafield_update_by_id(token_client, organizer, event, question):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/datafields/position/{}/'.format(organizer.slug, event.slug, question.id),
        {
            "internal_name": "What's your shoe size?",
            "type": "N",
        },
        format='json'
    )
    assert resp.status_code == 200
    with scopes_disabled():
        question = Question.objects.get(pk=resp.data['id'])
    assert question.internal_name == "What's your shoe size?"
    assert question.type == "N"


@pytest.mark.django_db
def test_position_datafield_update_type_changes(token_client, organizer, event, question):
    # Allowed because no answers exist
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/datafields/position/{}/'.format(organizer.slug, event.slug, question.identifier),
        {
            "type": "B",
        },
        format='json'
    )
    assert resp.status_code == 200

    with scopes_disabled():
        question.answers.create(answer="12")

    # Allowed change
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/datafields/position/{}/'.format(organizer.slug, event.slug, question.pk),
        {
            "type": "S",
        },
        format='json'
    )
    assert resp.status_code == 200

    # Forbidden change
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/datafields/position/{}/'.format(organizer.slug, event.slug, question.pk),
        {
            "type": "B",
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.content.decode() == ('{"type":["The system already contains answers to this question that are not '
                                     'compatible with changing the type of question without data loss. Consider hiding '
                                     'this question and creating a new one instead."]}')


@pytest.mark.django_db
def test_position_datafield_update_options(token_client, organizer, event, question, item):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/datafields/position/{}/'.format(organizer.slug, event.slug, question.pk),
        {
            "options": [
            ]
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.content.decode() == '{"non_field_errors":["Updating options via PATCH/PUT is not supported. Please use the dedicated nested endpoint."]}'


@pytest.mark.django_db
def test_position_datafield_delete(token_client, organizer, event, question):
    resp = token_client.delete('/api/v1/organizers/{}/events/{}/datafields/position/{}/'.format(organizer.slug, event.slug, question.pk))
    assert resp.status_code == 204
    with scopes_disabled():
        assert not event.questions.filter(pk=question.id).exists()


@pytest.mark.django_db
def test_questionnaire_create(token_client, organizer, event, question, item, item2):
    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/questionnaires/'.format(organizer.slug, event.slug),
        {
            "internal_name": "Example",
            "type": "position_purchase",
            "items": [item.pk],  # duplicate
            "rows": [{
                "datafield": question.identifier,
                "label": {"en": "A question"},
                "required": True,
            }]
        },
        format='json'
    )
    assert resp.status_code == 400

    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/questionnaires/'.format(organizer.slug, event.slug),
        {
            "internal_name": "Example",
            "type": "position_purchase",
            "items": [item2.pk],
            "rows": [{
                "datafield": question.identifier,
                "label": {"en": "A question"},
                "required": True,
            }]
        },
        format='json'
    )
    assert resp.status_code == 201


@pytest.mark.django_db
def test_questionnaire_update(token_client, organizer, event, question, questionnaire, orderquestionnaire):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, orderquestionnaire.pk),
        {
            "internal_name": "The new name 1",
        },
        format='json'
    )
    assert resp.status_code == 200, resp.data
    with scopes_disabled():
        orderquestionnaire.refresh_from_db()
    assert orderquestionnaire.internal_name == "The new name 1"

    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "internal_name": "The new name 2",
            "all_sales_channels": False,
            "limit_sales_channels": ["web"],
        },
        format='json'
    )
    assert resp.status_code == 200, resp.data
    with scopes_disabled():
        questionnaire.refresh_from_db()
        assert questionnaire.internal_name == "The new name 2"
        assert not questionnaire.all_sales_channels
        assert questionnaire.limit_sales_channels.get().identifier == "web"

    # Only datafield is not OK, always requires a label
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC"},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400, resp.data
    assert resp.data == {"rows": [{"label": ["This field is required."]}]}

    # Only label is generally OK, but we want to see datafield=None explicitly so users do not mistake it as a partial update
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400, resp.data
    assert resp.data == {"rows": [{"datafield": ["This field is required."]}]}

    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC", "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 200, resp.data
    with scopes_disabled():
        row = questionnaire.rows.get()
        assert row.label == {"en": "abc"}
        assert not row.help_text

    # Only label is OK if datafield is set to None
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"label": {"en": "abc"}, "datafield": None},
            ],
        },
        format='json'
    )
    assert resp.status_code == 200, resp.data
    with scopes_disabled():
        row = questionnaire.rows.get()
        assert row.label == {"en": "abc"}
        assert row.user_datafield is None
        assert row.system_datafield is None
        assert not row.help_text

    # Only help_text is generally OK, but we want to see datafield=None and label=None explicitly so users do not mistake it as a partial update
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"help_text": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400, resp.data
    assert resp.data == {"rows": [{"datafield": ["This field is required."], "label": ["This field is required."]}]}

    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"help_text": {"en": "abc"}, "label": None, "datafield": None},
                {"help_text": {"en": "def"}, "label": None, "datafield": None},
            ],
        },
        format='json'
    )
    assert resp.status_code == 200, resp.data
    with scopes_disabled():
        row = questionnaire.rows.first()
        assert row.help_text == {"en": "abc"}
        assert row.user_datafield is None
        assert row.system_datafield is None
        assert not row.label

    # Partial update removes missing rows, only updates the ones given
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"help_text": {"en": "abc"}, "label": None, "datafield": None},
            ],
        },
        format='json'
    )
    assert resp.status_code == 200, resp.data
    with scopes_disabled():
        assert questionnaire.rows.count() == 1


@pytest.mark.django_db
def test_questionnaire_update_circular_dependency(token_client, organizer, event, question, questionnaire):
    with scopes_disabled():
        event.questions.create(container_type='P', internal_name="T-Shirt size", type="B", identifier="FOO")
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC", "dependency_datafield": "FOO", "label": {"en": "abc"}},
                {"datafield": "FOO", "dependency_datafield": "ABC", "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.content.decode() == '{"non_field_errors":["A question can only depend on a previous question from the same questionnaire."]}'


@pytest.mark.django_db
def test_questionnaire_self_dependency(token_client, organizer, event, question, questionnaire):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC", "dependency_datafield": "ABC", "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.content.decode() == '{"non_field_errors":["A question can only depend on a previous question from the same questionnaire."]}'


@pytest.mark.django_db
def test_questionnaire_update_dependency_values_choice(token_client, organizer, event, question, questionnaire):
    with scopes_disabled():
        event.questions.create(container_type='P', internal_name="Question 2", type="S", identifier="Q2")
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC", "label": {"en": "abc"}},
                {"datafield": "Q2", "dependency_datafield": "ABC", "dependency_values": ["a"], "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.data == {"rows": [{}, {"dependency_values": ["Dependency values must be any of LVETRWVU."]}]}

    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC", "label": {"en": "abc"}},
                {"datafield": "Q2", "dependency_datafield": "ABC", "dependency_values": ["LVETRWVU"], "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 200
    question.refresh_from_db()
    with scopes_disabled():
        assert questionnaire.rows.get(user_datafield__identifier='Q2').dependency_values == ["LVETRWVU"]


@pytest.mark.django_db
def test_questionnaire_update_dependency_values_bool(token_client, organizer, event, question, questionnaire):
    with scopes_disabled():
        event.questions.create(container_type='P', internal_name="Are you sure?", type="B", identifier="Q1")
        event.questions.create(container_type='P', internal_name="Question 2", type="S", identifier="Q2")
        event.questions.create(container_type='P', internal_name="Question 3", type="S", identifier="Q3")
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "Q1", "label": {"en": "abc"}},
                {"datafield": "Q2", "dependency_datafield": "Q1", "dependency_values": ["a", "b"], "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.data == {"rows": [{}, {"dependency_values": ['Dependency values for boolean questions must be "True" and/or "False".']}]}

    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "Q1", "label": {"en": "abc"}},
                {"datafield": "Q2", "dependency_datafield": "Q1", "dependency_values": ["True"], "label": {"en": "abc"}},
                {"datafield": "Q3", "dependency_datafield": "Q1", "dependency_values": ["False"], "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 200
    question.refresh_from_db()
    with scopes_disabled():
        assert questionnaire.rows.get(user_datafield__identifier='Q2').dependency_values == ["True"]
        assert questionnaire.rows.get(user_datafield__identifier='Q3').dependency_values == ["False"]


@pytest.mark.django_db
def test_questionnaire_forbid_unknown_field(token_client, organizer, event, question, questionnaire):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "FOO", "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.data == {'rows': [{'datafield': ['Object with identifier=FOO does not exist.']}]}


@pytest.mark.django_db
def test_questionnaire_forbid_field_twice(token_client, organizer, event, question, questionnaire):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC", "label": {"en": "abc"}},
                {"datafield": "ABC", "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert any('twice' in s for s in resp.data['non_field_errors'])


@pytest.mark.django_db
@pytest.mark.parametrize('questionnaires,expect_code,expect_message', [
    ([('position_purchase', True, ['A', 'B'], ['FOO', 'BAR'])], 201, ''),
    ([('position_purchase', True, ['A'], ['FOO']), ('position_purchase', True, ['B'], ['FOO'])], 201, ''),
    ([('position_purchase', True, ['A', 'B'], ['NOPE'])], 400, 'Object with identifier=NOPE does not exist.'),

    # prevent same question on same products
    ([('position_purchase', True, ['A', 'B'], ['FOO', 'FOO'])], 400, 'added twice'),
    ([('position_purchase', True, ['A', 'B'], ['FOO']), ('position_purchase', True, ['B'], ['FOO'])], 400, 'added twice'),

    # allow same question on same products if different questionnaire type
    ([('position_purchase', True, ['A', 'B'], ['FOO']), ('position_checkin', True, ['B'], ['FOO'])], 201, ''),

    # allow same question on same products if sales channels are non-overlapping
    ([('position_purchase', ['web'], ['A', 'B'], ['FOO']), ('position_purchase', ['api.testsc'], ['B'], ['FOO'])], 201, ''),
    ([('position_purchase', ['web'], ['A', 'B'], ['FOO']), ('position_purchase', ['api.testsc', 'web'], ['B'], ['FOO'])], 400, 'added twice'),

    # prevent same question on order-level
    ([('order_purchase', True, [], ['OLQ1', 'OLQ1'])], 400, 'added twice'),
    ([('order_purchase', True, [], ['OLQ1']), ('order_purchase', True, [], ['OLQ1'])], 400, 'added twice'),
    ([('order_purchase', True, [], ['OLQ1']), ('order_purchase', True, [], ['OLQ2'])], 201, ''),
])
def test_questionnaire_combinations(token_client, organizer, event, question, questionnaires, expect_code, expect_message):
    with scopes_disabled():
        my_items = {
            "A": event.items.create(name="A", default_price='1.00'),
            "B": event.items.create(name="B", default_price='2.00'),
        }
        event.questions.create(internal_name='FOO', identifier='FOO', type='S')
        event.questions.create(internal_name='BAR', identifier='BAR', type='S')
        event.questions.create(internal_name='OLQ1', identifier='OLQ1', type='S', container_type='O')
        event.questions.create(internal_name='OLQ2', identifier='OLQ2', type='S', container_type='O')
        organizer.sales_channels.create(identifier='api.testsc', type='api', label='testsc')
    responses = []
    for q_type, sales_channels, items, questions in questionnaires:
        all_sales_channels = sales_channels is True
        limit_sales_channels = [] if sales_channels is True else sales_channels
        resp = token_client.post(
            '/api/v1/organizers/{}/events/{}/questionnaires/'.format(organizer.slug, event.slug),
            {
                "type": q_type,
                "internal_name": "meow",
                "all_sales_channels": all_sales_channels,
                "limit_sales_channels": limit_sales_channels,
                "items": [my_items[key].pk for key in items],
                "rows": [{"datafield": ident, "label": "beep"} for ident in questions],
            },
            format='json'
        )
        responses.append(resp)
        print(resp.status_code, resp.text)
    assert any(expect_message in resp.text for resp in responses)
    if 200 <= expect_code <= 299:
        assert all(resp.status_code == expect_code for resp in responses)
    else:
        assert any(resp.status_code == expect_code for resp in responses)


@pytest.mark.django_db
def test_questionnaire_forbid_checkin_dependency(token_client, organizer, event, question, questionnaire):
    with scopes_disabled():
        event.questions.create(container_type='P', internal_name="Are you sure?", type="B", identifier="FOO")
        questionnaire.type = 'position_checkin'
        questionnaire.save()
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "ABC", "label": {"en": "abc"}},
                {"datafield": "FOO", "dependency_datafield": "ABC", "dependency_values": ["LVETRWVU"], "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.data == {"non_field_errors": ["Dependencies are not supported during check-in."]}


@pytest.mark.django_db
def test_questionnaire_unsupported_dependency_types(token_client, organizer, event, question, questionnaire):
    with scopes_disabled():
        event.questions.create(container_type='P', internal_name="A string field", type="S", identifier="FOO")
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "rows": [
                {"datafield": "FOO", "label": {"en": "abc"}},
                {"datafield": "ABC", "dependency_datafield": "FOO", "dependency_values": ["LVETRWVU"], "label": {"en": "abc"}},
            ],
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.data == {"non_field_errors": ["A question can only depend on a boolean or choice question."]}


@pytest.mark.django_db
def test_questionnaire_forbid_container_type_change(token_client, organizer, event, question, questionnaire, orderquestionnaire):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, orderquestionnaire.pk),
        {
            "type": "position_purchase",
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.data == {"type": "Cannot change container part of type field"}

    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "type": "order_purchase",
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.data == {"type": "Cannot change container part of type field"}

    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
        {
            "type": "position_hidden",
        },
        format='json'
    )
    assert resp.status_code == 200


@pytest.mark.django_db
def test_questionnaire_delete(token_client, organizer, event, question, questionnaire):
    resp = token_client.delete(
        '/api/v1/organizers/{}/events/{}/questionnaires/{}/'.format(organizer.slug, event.slug, questionnaire.pk),
    )
    assert resp.status_code == 204
    with scopes_disabled():
        assert not Questionnaire.objects.filter(pk=questionnaire.pk).exists()


@pytest.fixture
def option(question):
    return question.options.create(answer='M', identifier='ABCDEFG', position=1)


TEST_OPTIONS_RES = {
    "identifier": "ABCDEFG",
    "answer": {"en": "M"},
    "position": 1
}


@pytest.mark.django_db
def test_options_list(token_client, organizer, event, question, option):
    res = dict(TEST_OPTIONS_RES)
    res["id"] = option.pk
    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/{}/options/'.format(
        organizer.slug, event.slug, question.pk)
    )
    assert resp.status_code == 200
    assert res['identifier'] == resp.data['results'][1]['identifier']
    assert res['answer'] == resp.data['results'][1]['answer']


@pytest.mark.django_db
def test_options_detail(token_client, organizer, event, question, option):
    res = dict(TEST_OPTIONS_RES)
    res["id"] = option.pk
    resp = token_client.get('/api/v1/organizers/{}/events/{}/questions/{}/options/{}/'.format(
        organizer.slug, event.slug, question.pk, option.pk
    ))
    assert resp.status_code == 200
    assert res == resp.data


@pytest.mark.django_db
def test_options_create(token_client, organizer, event, question):
    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/questions/{}/options/'.format(organizer.slug, event.slug, question.pk),
        {
            "identifier": "DFEMJWMJ",
            "answer": "A",
            "position": 0
        },
        format='json'
    )
    assert resp.status_code == 201
    with scopes_disabled():
        option = QuestionOption.objects.get(pk=resp.data['id'])
    assert option.answer == "A"

    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/questions/{}/options/'.format(organizer.slug, event.slug, question.pk),
        {
            "identifier": "DFEMJWMJ",
            "answer": "A",
            "position": 0
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.content.decode() == '{"identifier":["The identifier \\"DFEMJWMJ\\" is already used for a different option."]}'


@pytest.mark.django_db
def test_options_update(token_client, organizer, event, question, option):
    resp = token_client.patch(
        '/api/v1/organizers/{}/events/{}/questions/{}/options/{}/'.format(organizer.slug, event.slug, question.pk, option.pk),
        {
            "answer": "B",
        },
        format='json'
    )
    assert resp.status_code == 200
    with scopes_disabled():
        a = QuestionOption.objects.get(pk=option.pk)
    assert a.answer == "B"


@pytest.mark.django_db
def test_options_delete(token_client, organizer, event, question, option):
    resp = token_client.delete('/api/v1/organizers/{}/events/{}/questions/{}/options/{}/'.format(
        organizer.slug, event.slug, question.pk, option.pk
    ))
    assert resp.status_code == 204
    with scopes_disabled():
        assert not question.options.filter(pk=option.id).exists()


@pytest.mark.django_db
def test_datafield_create_with_option(token_client, organizer, event, item):
    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/datafields/position/'.format(organizer.slug, event.slug),
        {
            "internal_name": "What's your name?",
            "type": "S",
            "identifier": None,
            "options": [
                {
                    "identifier": None,
                    "answer": {"en": "A"},
                    "position": 0,
                },
                {
                    "identifier": None,
                    "answer": {"en": "B"},
                    "position": 1,
                },
            ]
        },
        format='json'
    )
    assert resp.status_code == 201
    with scopes_disabled():
        question = Question.objects.get(pk=resp.data['id'])
        assert str(question.options.first().answer) == "A"
        assert question.options.first().identifier is not None
        assert str(question.options.last().answer) == "B"
        assert 2 == question.options.count()

    resp = token_client.post(
        '/api/v1/organizers/{}/events/{}/datafields/position/'.format(organizer.slug, event.slug),
        {
            "internal_name": "What's your name?",
            "type": "S",
            "identifier": None,
            "options": [
                {
                    "identifier": "ABC",
                    "answer": {"en": "A"},
                    "position": 0,
                },
                {
                    "identifier": "ABC",
                    "answer": {"en": "B"},
                    "position": 1,
                },
            ]
        },
        format='json'
    )
    assert resp.status_code == 400
    assert resp.content.decode() == '{"options":["The identifier \\"ABC\\" is already used for a different option."]}'
