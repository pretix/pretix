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
import json
import logging
from collections import Counter, defaultdict
from contextlib import nullcontext
from datetime import timedelta
from decimal import Decimal

import pycountry
from django.conf import settings
from django.core.exceptions import ValidationError as BaseValidationError
from django.db import models
from django.db.models import F, Q
from django.utils.encoding import force_str
from django.utils.timezone import now
from django.utils.translation import gettext_lazy
from django_countries.fields import Country
from django_scopes import scopes_disabled
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.fields import get_attribute
from rest_framework.relations import SlugRelatedField
from rest_framework.reverse import reverse
from rest_framework.serializers import ListSerializer

from pretix.api.auth.utils import get_session_key_for_api_request
from pretix.api.serializers import CompatDecimalField, CompatibleJSONField
from pretix.api.serializers.event import SubEventSerializer
from pretix.api.serializers.fields import (
    PrimaryKeyScopedRelatedField, SlugScopedRelatedField,
)
from pretix.api.serializers.forms import form_field_to_serializer_field
from pretix.api.serializers.i18n import I18nAwareModelSerializer
from pretix.api.serializers.item import (
    InlineItemVariationSerializer, ItemSerializer, POSCompatQuestionSerializer,
)
from pretix.api.signals import order_api_details, orderposition_api_details
from pretix.base.decimal import round_decimal
from pretix.base.i18n import language
from pretix.base.invoicing.transmission import get_transmission_types
from pretix.base.media import MEDIA_TYPES
from pretix.base.models import (
    CachedFile, Checkin, Customer, Device, GiftCard, Invoice, InvoiceAddress,
    InvoiceLine, Item, ItemVariation, Order, OrderPosition, Question,
    QuestionAnswer, QuestionnaireRow, ReusableMedium, SalesChannel, Seat,
    SubEvent, TaxRule, Voucher,
)
from pretix.base.models.orders import (
    BlockedTicketSecret, CartPosition, OrderFee, OrderPayment, OrderRefund,
    PrintLog, RevokedTicketSecret, Transaction,
)
from pretix.base.payment import GiftCardPayment, PaymentException
from pretix.base.pdf import get_images, get_variables
from pretix.base.services.cart import error_messages
from pretix.base.services.locking import LOCK_TRUST_WINDOW, lock_objects
from pretix.base.services.pricing import (
    apply_discounts, apply_rounding, get_line_price, get_listed_price,
    is_included_for_free,
)
from pretix.base.services.quotas import QuotaAvailability
from pretix.base.settings import (
    COUNTRIES_WITH_STATE_IN_ADDRESS, PERSON_NAME_SALUTATIONS,
    PERSON_NAME_SCHEMES, PERSON_NAME_TITLE_GROUPS, ROUNDING_MODES,
)
from pretix.base.signals import register_ticket_outputs
from pretix.helpers.countries import CachedCountries
from pretix.multidomain.urlreverse import eventreverse_absolute
from pretix.testutils.queries import assert_num_queries

logger = logging.getLogger(__name__)


class CompatibleCountryField(serializers.Field):
    countries = CachedCountries()
    default_error_messages = {
        'invalid_choice': gettext_lazy('"{input}" is not a valid choice.')
    }

    def to_internal_value(self, data):
        country = self.countries.alpha2(data)
        if data and not country:
            country = self.countries.by_name(force_str(data))
            if not country:
                self.fail("invalid_choice", input=data)
        return {self.field_name: Country(country)}

    def to_representation(self, instance: InvoiceAddress):
        if instance.country:
            return str(instance.country)
        elif hasattr(instance, 'country_old'):
            return instance.country_old


class CountryField(serializers.Field):
    def to_internal_value(self, data):
        return {self.field_name: Country(data)}

    def to_representation(self, src):
        return str(src) if src else None


class TransmissionInfoSerializer(serializers.Serializer):
    def __init__(self, *args, transmission_type, **kwargs):
        super().__init__(*args, **kwargs)
        for k, v in transmission_type.invoice_address_form_fields.items():
            self.fields[k] = form_field_to_serializer_field(v)
            self.fields[k].required = False  # invoice_address_form_fields_required is checked by parent serializer


class InvoiceAddressSerializer(I18nAwareModelSerializer):
    country = CompatibleCountryField(source='*')
    name = serializers.CharField(required=False)

    class Meta:
        model = InvoiceAddress
        fields = ('last_modified', 'is_business', 'company', 'name', 'name_parts', 'street', 'zipcode', 'city', 'country',
                  'state', 'vat_id', 'vat_id_validated', 'custom_field', 'internal_reference', 'transmission_type',
                  'transmission_info')
        read_only_fields = ('last_modified',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for v in self.fields.values():
            v.required = False
            v.allow_blank = True

    def validate(self, data):
        if data.get('name') and data.get('name_parts'):
            raise ValidationError(
                {'name': ['Do not specify name if you specified name_parts.']}
            )

        if data.get('name_parts') and not isinstance(data.get('name_parts'), dict):
            raise ValidationError({'name_parts': ['Invalid data type']})

        if data.get('name_parts') and '_scheme' not in data.get('name_parts'):
            data['name_parts']['_scheme'] = self.context['request'].event.settings.name_scheme

        if data.get('country'):
            if not pycountry.countries.get(alpha_2=data.get('country').code):
                raise ValidationError(
                    {'country': ['Invalid country code.']}
                )

        if data.get('state'):
            cc = str(data.get('country') or self.instance.country or '')
            if cc not in COUNTRIES_WITH_STATE_IN_ADDRESS:
                raise ValidationError(
                    {'state': ['States are not supported in country "{}".'.format(cc)]}
                )
            if not pycountry.subdivisions.get(code=cc + '-' + data.get('state')):
                raise ValidationError(
                    {'state': ['"{}" is not a known subdivision of the country "{}".'.format(data.get('state'), cc)]}
                )

        if data.get("transmission_type"):
            for t in get_transmission_types():
                if data.get("transmission_type") == t.identifier:
                    if not t.is_available(self.context["request"].event, data.get("country"), data.get("is_business")):
                        raise ValidationError({
                            "transmission_type": "The selected transmission type is not available for this country or address type."
                        })

                    ts = TransmissionInfoSerializer(transmission_type=t, data=data.get("transmission_info") or {})
                    try:
                        ts.is_valid(raise_exception=True)
                    except ValidationError as e:
                        raise ValidationError(
                            {"transmission_info": e.detail}
                        )
                    data["transmission_info"] = ts.validated_data

                    required_fields = t.invoice_address_form_fields_required(data.get("country"), data.get("is_business"))
                    for r in required_fields:
                        if r in self.fields:
                            if not data.get(r):
                                raise ValidationError(
                                    {r: "This field is required for the selected type of invoice transmission."}
                                )
                        else:
                            if not ts.validated_data.get(r):
                                raise ValidationError(
                                    {"transmission_info": {r: "This field is required for the selected type of invoice transmission."}}
                                )
                    break  # do not call else branch of for loop
                elif t.is_exclusive(self.context["request"].event, data.get("country"), data.get("is_business")):
                    if t.is_available(self.context["request"].event, data.get("country"), data.get("is_business")):
                        raise ValidationError({
                            "transmission_type": "The transmission type '%s' must be used for this country or address type." % (
                                t.identifier,
                            )
                        })
            else:
                raise ValidationError(
                    {"transmission_type": "Unknown transmission type."}
                )

        return data


class AnswerQuestionOptionsIdentifierField(serializers.Field):
    default_error_messages = {
        'invalid_choice': gettext_lazy('"{input}" is not a valid choice.')
    }

    def to_representation(self, instance: QuestionAnswer):
        if isinstance(instance, WrappedModel) or instance.pk:
            return [o.identifier for o in instance.options.all()]
        return []

    def to_internal_value(self, data):
        if not isinstance(data, list):
            self.fail('invalid_choice', input=data)
        if not all(isinstance(i, str) for i in data):
            self.fail('invalid_choice', input=data)
        return {self.field_name: data}


class InlineSeatSerializer(I18nAwareModelSerializer):

    class Meta:
        model = Seat
        fields = ('id', 'name', 'seat_guid', 'zone_name', 'row_name', 'row_label', 'seat_label', 'seat_number')


class MixedAnswerListSerializer(ListSerializer):
    def __init__(self, instance=None, *args, **kwargs):
        super().__init__(instance.answers if instance else None, *args, **kwargs)

    def get_value(self, dictionary):
        return dictionary

    def to_representation(self, data):
        try:
            answers_qs = get_attribute(data, ['answers'])
        except (KeyError, AttributeError):
            return None
        answers = super().to_representation(answers_qs)
        if self.is_compat_request():
            self.add_compat_answers(answers, data)
        return answers

    def is_compat_request(self):
        if request := self.context.get('request'):
            if 'compat_answers' in request.query_params:
                return request.query_params.get('compat_answers').lower() == 'true'
            return (isinstance(request.auth, Device) and (request.auth.software_brand or '').startswith('pretixPOS'))

    def add_compat_answers(self, answers, container_obj):
        answers_dict = {answer["question"]: answer for answer in answers}
        for qc in getattr(container_obj, 'relevant_questionnaires', QuestionnaireRow.objects.filter(
                Q(system_datafield__isnull=False) | Q(user_datafield_id__isnull=False),
                questionnaire__items__id=container_obj.item_id
        )):
            if qc.user_datafield_id:
                if answer := answers_dict.get(qc.user_datafield_id):
                    answer = dict(answer)
                    answer["question"] = qc.cooked_id
                    answer["questionnaire_id"] = qc.questionnaire_id
                    answers.append(answer)
            elif qc.system_datafield and (sys_answer := container_obj.system_answers[qc.system_datafield]) is not None:
                if qc.system_datafield == QuestionnaireRow.SystemDatafield.ATTENDEE_NAME_PARTS:
                    name_parts = container_obj.attendee_name_parts
                    if 'event' in self.context:
                        settings = self.context['event'].settings
                    elif isinstance(container_obj, Order):
                        settings = container_obj.event.settings
                    elif isinstance(container_obj, OrderPosition):
                        settings = container_obj.order.event.settings
                    else:
                        raise ValidationError("Unknown container object")
                    for k, v, w, *__ in PERSON_NAME_SCHEMES.get(settings.name_scheme)['fields']:
                        if k in name_parts:
                            options = []
                            options_ident = []
                            try:
                                if k == "salutation":
                                    salutation_keys = [key for key, value in PERSON_NAME_SALUTATIONS]
                                    options = [salutation_keys.index(name_parts[k]) + 1]
                                    options_ident = [name_parts[k]]
                                elif k == "title" and settings.name_scheme_titles:
                                    options = [PERSON_NAME_TITLE_GROUPS.get(settings.name_scheme_titles)[1].index(name_parts[k]) + 1]
                                    options_ident = [name_parts[k]]
                            except ValueError:
                                pass
                            answers.append({
                                "question": QuestionnaireRow.cook_id_from_parts(qc.questionnaire_id, None, f'{qc.system_datafield}:{k}'),
                                "answer": name_parts[k],
                                "question_identifier": f'{qc.system_datafield}:{k}',
                                "datafield": f'{qc.system_datafield}:{k}',
                                "options": options,
                                "option_identifiers": options_ident,
                                "questionnaire_id": qc.questionnaire_id,
                            })
                else:
                    answers.append({
                        "question": qc.cooked_id,
                        "answer": sys_answer,
                        "question_identifier": f'{qc.system_datafield}',
                        "datafield": f'{qc.system_datafield}',
                        "options": [],
                        "option_identifiers": [],
                        "questionnaire_id": qc.questionnaire_id,
                    })

    def to_internal_value(self, data):
        result = {}
        if 'answers' in data:
            answers = super().to_internal_value(data['answers'])
            result['answers'] = []
            for answer in answers:
                if type(answer) is tuple:
                    k, v = answer
                    if k == 'attendee_name_parts':
                        result.setdefault(k, {}).update(v)  # merge dicts
                    else:
                        result[k] = v
                else:
                    result['answers'].append(answer)
        return result

    def run_child_validation(self, data):
        answer = data
        if "question" in answer:
            try:
                _qid, dfid, sys_df = QuestionnaireRow.uncook_id(answer["question"])
            except (ValueError, KeyError):
                raise ValidationError({"question": "Invalid question ID"})
        elif "datafield" in answer and answer["datafield"] in QuestionnaireRow.SYSTEM_DATAFIELD_NUMBERS:
            _qid, dfid, sys_df = None, None, answer["datafield"]  # noqa: F841
        else:
            return super().run_child_validation(answer)

        if self.context.get('allowed_datafields') and (dfid or sys_df.split(':')[0]) not in self.context.get('allowed_datafields'):
            raise ValidationError(f"Unexpected data field {dfid or sys_df}")
        if dfid is not None:
            answer["question"] = dfid
            return super().run_child_validation(answer)
        else:
            return self.parse_system_datafield_answer(sys_df, answer)

    def parse_system_datafield_answer(self, sys_df, answer):
        settings = self.context['event'].settings
        if sys_df == "@country":
            country = Country(answer["answer"])
            if not country.name:
                raise ValidationError({"answer": "Data field @country needs a valid country code."})
            return ('country', country)
        elif sys_df == "@attendee_name_parts:salutation":
            valid_salutations = dict(PERSON_NAME_SALUTATIONS)
            if "options" in answer and len(answer["options"]) == 1 and answer["options"][0] <= len(PERSON_NAME_SALUTATIONS):
                salutation = PERSON_NAME_SALUTATIONS[answer["options"][0] - 1][0]
            elif "option_identifiers" in answer and len(answer["option_identifiers"]) == 1 and answer["option_identifiers"][0] in valid_salutations:
                salutation = answer["option_identifiers"][0]
            else:
                raise ValidationError("Data field @attendee_name_parts:salutation requires valid options")
            return ('attendee_name_parts', {'salutation': salutation})
        elif sys_df == "@attendee_name_parts:title" and settings.name_scheme_titles:
            valid_titles = PERSON_NAME_TITLE_GROUPS.get(settings.name_scheme_titles)[1]
            if "options" in answer and len(answer["options"]) == 1 and answer["options"][0] <= len(valid_titles):
                title = valid_titles[answer["options"][0] - 1]
            elif "option_identifiers" in answer and len(answer["option_identifiers"]) == 1 and answer["option_identifiers"][0] in valid_titles:
                title = answer["option_identifiers"][0]
            else:
                raise ValidationError("Data field @attendee_name_parts:title requires valid options")
            return ('attendee_name_parts', {'title': title})
        elif sys_df.startswith("@attendee_name_parts:"):
            return ('attendee_name_parts', {sys_df[len("@attendee_name_parts:"):]: answer["answer"]})
        elif sys_df == "@attendee_name_parts":
            raise ValidationError('Unexpected data field @attendee_name_parts, use parts instead ("@attendee_name_parts:{part}")')
        else:
            return (sys_df[1:], answer["answer"])


class OrderAnswerListSerializer(ListSerializer):

    def update(self, instance, validated_data):
        instance.set_answers(validated_data)


class AnswerSerializer(I18nAwareModelSerializer):
    """
    (De)serializes answer objects referencing a data field either via the `datafield` (identifier) or the `question` (pk)
    field. The `question` field is deprecated. For new APIs, use NewAnswerSerializer instead, which only supports `datafield`.
    """
    question = PrimaryKeyScopedRelatedField(queryset=lambda event, **kw: event.positiondatafields, required=False)
    datafield = SlugScopedRelatedField(slug_field='identifier', source='question', queryset=lambda event, **kw: event.positiondatafields, required=False)
    question_identifier = serializers.SlugRelatedField(slug_field='identifier', source='question', read_only=True)
    option_identifiers = AnswerQuestionOptionsIdentifierField(source='*', required=False)

    ignore_extraneous_options_field = False
    allow_empty = False

    def to_representation(self, instance):
        r = super().to_representation(instance)
        if r['answer'].startswith('file://') and instance.orderposition:
            r['answer'] = reverse('api-v1:orderposition-answer', kwargs={
                'organizer': instance.orderposition.order.event.organizer.slug,
                'event': instance.orderposition.order.event.slug,
                'pk': instance.orderposition.pk,
                'question': instance.question_id,
            }, request=self.context['request'])
        elif r['answer'].startswith('file://') and instance.order:
            r['answer'] = reverse('api-v1:order-answer', kwargs={
                'organizer': instance.order.event.organizer.slug,
                'event': instance.order.event.slug,
                'code': instance.order.code,
                'question': instance.question_id,
            }, request=self.context['request'])
        return r

    class Meta:
        model = QuestionAnswer
        fields = ('datafield', 'answer', 'options', 'option_identifiers', 'question', 'question_identifier')

    def _handle_file_upload(self, data):
        data['options'] = []
        data.pop('option_identifiers', None)
        if self.allow_empty and not data['answer']:
            return data
        if data['answer'] == 'file:keep':
            return data

        # Instead of file:keep, clients can also mirror the current value so they don't need to know about question types
        if data['answer'].startswith('http') and self.parent and self.parent.parent and self.parent.parent.instance:
            try:
                a = self.parent.parent.instance.answers.get(question=data['question'])
                if data['answer'] == self.to_representation(a)['answer']:
                    return {**data, 'answer': 'file:keep'}
            except QuestionAnswer.DoesNotExist:
                pass

        try:
            cf = CachedFile.objects.get(
                file__isnull=False,
                pk=data['answer'][len("file:"):],
            )
            if cf.session_key == "api-upload-<class 'django.contrib.auth.models.AnonymousUser'>-None":
                # OK, backwards-compatibility of a security bug fixed 2026-09, delete this at some point, but should
                # also be harmless because all files with this key are expired one day after deployment of this fix
                # and no new files with this key are created
                pass
            elif cf.session_key != get_session_key_for_api_request(self.context["request"]):
                raise ValidationError('The submitted file ID "{fid}" was not found.'.format(fid=data['answer']))
        except (ValidationError, BaseValidationError, IndexError):  # invalid uuid
            raise ValidationError('The submitted file ID "{fid}" was not found.'.format(fid=data['answer']))
        except CachedFile.DoesNotExist:
            raise ValidationError('The submitted file ID "{fid}" was not found.'.format(fid=data['answer']))

        allowed_types = (
            'image/png', 'image/jpeg', 'image/gif', 'application/pdf'
        )
        if cf.type not in allowed_types:
            raise ValidationError('The submitted file "{fid}" has a file type that is not allowed in this field.'.format(fid=data))
        if cf.file.size > settings.FILE_UPLOAD_MAX_SIZE_OTHER:
            raise ValidationError('The submitted file "{fid}" is too large to be used in this field.'.format(fid=data))

        data['answer'] = cf.file
        return data

    def validate(self, data):
        if not data.get('question'):
            raise ValidationError('Data field not specified.')
        elif data.get('question').type == Question.TYPE_FILE:
            return self._handle_file_upload(data)
        elif data.get('question').type in (Question.TYPE_CHOICE, Question.TYPE_CHOICE_MULTIPLE):
            if not data.get('options') and not data.get("option_identifiers"):
                if self.allow_empty:
                    data['answer'] = None
                    return data
                else:
                    raise ValidationError(
                        'You need to specify either options or option_identifiers if the data field is of a choice type.'
                    )
            if 'options' in data and "option_identifiers" in data:
                raise ValidationError(
                    'You need to specify either options or option_identifiers, not both.'
                )
            if data.get('question').type == Question.TYPE_CHOICE and len(data.get('options') or data.get('option_identifiers')) > 1:
                raise ValidationError(
                    'You can specify at most one option for this data field.'
                )
            if 'options' in data:
                for o in data.get('options'):
                    if o.question_id != data.get('question').pk:
                        raise ValidationError({
                            'options': 'The specified option {opt} does not belong to this data field.'.format(opt=o.pk)
                        })
                data['answer'] = ", ".join([str(o) for o in data['options']])
            elif 'option_identifiers' in data:
                opt_cache = {o.identifier: o for o in data['question'].options.filter(identifier__in=data.get('option_identifiers'))}
                for o in data.get('option_identifiers'):
                    if o not in opt_cache:
                        raise ValidationError({
                            'option_identifiers': 'The specified option "{opt}" does not belong to this data field.'.format(opt=o)
                        })
                data['options'] = list(opt_cache.values())
                del data['option_identifiers']
                data['answer'] = ", ".join([str(o) for o in data['options']])
        else:
            if (data.get('options') or data.get('option_identifiers')) and not self.ignore_extraneous_options_field:
                raise ValidationError(
                    'You should not specify options if the data field is not of a choice type.'
                )

            if data.get('question').type == Question.TYPE_BOOLEAN:
                if data.get('answer') in ['true', 'True', '1', 'TRUE']:
                    data['answer'] = 'True'
                elif data.get('answer') in ['false', 'False', '0', 'FALSE']:
                    data['answer'] = 'False'
                else:
                    raise ValidationError(
                        'Please specify "true" or "false" for boolean data fields.'
                    )
            elif data.get('question').type == Question.TYPE_NUMBER:
                serializers.DecimalField(
                    max_digits=50,
                    decimal_places=25
                ).to_internal_value(data.get('answer'))
            elif data.get('question').type == Question.TYPE_DATE:
                data['answer'] = serializers.DateField().to_internal_value(data.get('answer'))
            elif data.get('question').type == Question.TYPE_TIME:
                data['answer'] = serializers.TimeField().to_internal_value(data.get('answer'))
            elif data.get('question').type == Question.TYPE_DATETIME:
                data['answer'] = serializers.DateTimeField().to_internal_value(data.get('answer'))

        data.pop('option_identifiers', None)
        return data


class OptionalAnswerSerializer(AnswerSerializer):
    """
    Used for deserializing the legacy dict format of answers during redeem/checkin.
    'answer' is optional to allow sending an empty answer for non-required questions.
    """
    answer = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    allow_empty = True


class NewAnswerSerializer(AnswerSerializer):
    """
    AnswerSerializer without the legacy `question` and `question_identifier` fields. Currently used
    for order-level answers, as they were newly added and don't need compatibility with old clients.
    """
    question = None
    question_identifier = None

    class Meta:
        model = QuestionAnswer
        fields = ('datafield', 'answer', 'options', 'option_identifiers')


class NewOptionalAnswerSerializer(NewAnswerSerializer):
    """
    Like OptionalAnswerSerializer, but without legacy `question` and `question_identifier` fields.
    Used for deserializing answers during redeem/checkin when using the new list-of-dicts format of answers.
    'answer' is optional to allow sending an empty answer for non-required questions.
    """
    answer = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    allow_empty = True


class OrderAnswerSerializer(NewAnswerSerializer):
    """
    AnswerSerializer for order-level answers.
    Without the legacy `question` and `question_identifier` fields, as order answers were newly added and therefore
    don't need compatibility with old clients.
    """
    datafield = SlugScopedRelatedField(slug_field='identifier', source='question', queryset=lambda event, **kw: event.orderdatafields, required=False)


class InlineCheckinSerializer(I18nAwareModelSerializer):
    device_id = serializers.SlugRelatedField(
        source='device',
        slug_field='device_id',
        read_only=True,
    )

    class Meta:
        model = Checkin
        fields = ('id', 'datetime', 'list', 'auto_checked_in', 'gate', 'device', 'device_id', 'type')


class CheckinSerializer(I18nAwareModelSerializer):
    device_id = serializers.SlugRelatedField(
        source='device',
        slug_field='device_id',
        read_only=True,
    )

    class Meta:
        model = Checkin
        fields = (
            'id', 'successful', 'error_reason', 'error_explanation', 'position', 'datetime', 'list', 'created',
            'auto_checked_in', 'gate', 'device', 'device_id', 'type'
        )


class PrintLogSerializer(serializers.ModelSerializer):
    device_id = serializers.SlugRelatedField(
        source='device',
        slug_field='device_id',
        read_only=True,
    )

    class Meta:
        model = PrintLog
        fields = (
            "id",
            "successful",
            "datetime",
            "source",
            "type",
            "device_id",
            "info",
        )


class FailedCheckinSerializer(I18nAwareModelSerializer):
    error_reason = serializers.ChoiceField(choices=Checkin.REASONS, required=True, allow_null=False)
    raw_barcode = serializers.CharField(required=True, allow_null=False)
    raw_source_type = serializers.ChoiceField(choices=[(k, v) for k, v in MEDIA_TYPES.items()], default='barcode')
    position = serializers.PrimaryKeyRelatedField(queryset=OrderPosition.all.none(), required=False, allow_null=True)
    raw_item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none(), required=False, allow_null=True)
    raw_variation = serializers.PrimaryKeyRelatedField(queryset=ItemVariation.objects.none(), required=False, allow_null=True)
    raw_subevent = serializers.PrimaryKeyRelatedField(queryset=SubEvent.objects.none(), required=False, allow_null=True)
    nonce = serializers.CharField(required=False, allow_null=True)

    class Meta:
        model = Checkin
        fields = ('error_reason', 'error_explanation', 'raw_barcode', 'raw_item', 'raw_variation',
                  'raw_subevent', 'raw_source_type', 'nonce', 'datetime', 'type', 'position')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        event = self.context['event']
        self.fields['raw_item'].queryset = event.items.all()
        self.fields['raw_variation'].queryset = ItemVariation.objects.filter(item__event=event)
        self.fields['position'].queryset = OrderPosition.all.filter(order__event=event)
        if event.has_subevents:
            self.fields['raw_subevent'].queryset = event.subevents.all()


class OrderDownloadsField(serializers.Field):
    def to_representation(self, instance: Order):
        if instance.status != Order.STATUS_PAID:
            if instance.status != Order.STATUS_PENDING or instance.require_approval or (
                not instance.valid_if_pending and not instance.event.settings.ticket_download_pending
            ):
                return []

        request = self.context['request']
        res = []
        responses = register_ticket_outputs.send(instance.event)
        for receiver, response in responses:
            provider = response(instance.event)
            if provider.is_enabled:
                res.append({
                    'output': provider.identifier,
                    'url': reverse('api-v1:order-download', kwargs={
                        'organizer': instance.event.organizer.slug,
                        'event': instance.event.slug,
                        'code': instance.code,
                        'output': provider.identifier,
                    }, request=request)
                })
        return res


class PositionDownloadsField(serializers.Field):
    def to_representation(self, instance: OrderPosition):
        if instance.order.status != Order.STATUS_PAID:
            if instance.order.status != Order.STATUS_PENDING or instance.order.require_approval or (
                not instance.order.valid_if_pending and not instance.order.event.settings.ticket_download_pending
            ):
                return []
        if not instance.generate_ticket:
            return []

        request = self.context['request']
        res = []
        responses = register_ticket_outputs.send(instance.order.event)
        for receiver, response in responses:
            provider = response(instance.order.event)
            if provider.is_enabled:
                res.append({
                    'output': provider.identifier,
                    'url': reverse('api-v1:orderposition-download', kwargs={
                        'organizer': instance.order.event.organizer.slug,
                        'event': instance.order.event.slug,
                        'pk': instance.pk,
                        'output': provider.identifier,
                    }, request=request)
                })
        return res


class PdfDataSerializer(serializers.Field):
    def to_representation(self, instance: OrderPosition):
        res = {}

        if 'event' not in self.context:
            return {}

        # performance optimization to avoid loading event object and event settings repeatedly
        assert instance.order.event_id == self.context['event'].id
        instance.order.event = self.context['event']

        ev = instance.subevent or instance.order.event
        import os
        with (
            language(instance.order.locale, instance.order.event.settings.region),
            assert_num_queries(0) if (settings.DEBUG or os.environ.get("PYTEST_VERSION") is not None) else nullcontext(),  # PDF vars should not introduce additional queries per-order / per-position!
        ):
            # This needs to have some extra performance improvements to avoid creating hundreds of queries when
            # we serialize a list.

            if 'vars' not in self.context:
                self.context['vars'] = get_variables(self.context['event'])

            if 'vars_images' not in self.context:
                self.context['vars_images'] = get_images(self.context['event'])

            for k, f in self.context['vars'].items():
                if 'evaluate_bulk' in f:
                    # Will be evaluated later by our list serializers
                    res[k] = (f['evaluate_bulk'], instance)
                else:
                    # XXX TEST finding out why it still fetches event settings very often in Order Create calls (seems to be something with 'dirty' Hierarkey objects in transaction)
                    print(k, f, instance)
                    with (
                        assert_num_queries(0) if (settings.DEBUG or os.environ.get(
                            "PYTEST_VERSION") is not None) else nullcontext(),  # PDF vars should not introduce additional queries per-order / per-position!
                    ):
                        try:
                            res[k] = f['evaluate'](instance, instance.order, ev)
                        except:
                            logger.exception('Evaluating PDF variable failed')
                            res[k] = '(error)'

            if not hasattr(ev, '_cached_meta_data'):
                ev._cached_meta_data = ev.meta_data

            for k, v in ev._cached_meta_data.items():
                res['meta:' + k] = v

            if instance.variation_id:
                if not hasattr(instance.variation, '_cached_meta_data'):
                    instance.variation.item = instance.item  # saves some database lookups
                    instance.variation._cached_meta_data = instance.variation.meta_data
                for k, v in instance.variation._cached_meta_data.items():
                    res['itemmeta:' + k] = v
            else:
                if not hasattr(instance.item, '_cached_meta_data'):
                    instance.item._cached_meta_data = instance.item.meta_data
                for k, v in instance.item._cached_meta_data.items():
                    res['itemmeta:' + k] = v

            res['images'] = {}

            for k, f in self.context['vars_images'].items():
                if 'etag' in f:
                    try:
                        has_image = etag = f['etag'](instance, instance.order, ev)
                    except:
                        has_image = False
                        etag = None
                        logger.exception('Evaluating PDF variable failed')
                else:
                    try:
                        has_image = f['valuate'](instance, instance.order, ev)
                        etag = None
                    except:
                        has_image = False
                        logger.exception('Evaluating PDF variable failed')
                if has_image:
                    url = reverse('api-v1:orderposition-pdf_image', kwargs={
                        'organizer': instance.order.event.organizer.slug,
                        'event': instance.order.event.slug,
                        'pk': instance.pk,
                        'key': k,
                    }, request=self.context['request'])
                    if etag:
                        url += f'#etag={etag}'
                    res['images'][k] = url
                else:
                    res['images'][k] = None

            return res


class OrderPositionListSerializer(serializers.ListSerializer):

    def to_representation(self, data):
        # We have a custom implementation of this method because PdfDataSerializer() might keep some elements unevaluated
        # with a (callable, input) tuple. We'll loop over these entries and evaluate them bulk-wise to save on SQL queries.

        if isinstance(self.parent, OrderSerializer) and isinstance(self.parent.parent, OrderListSerializer):
            # Do not execute our custom code because it will be executed by OrderListSerializer later for the
            # full result set.
            return super().to_representation(data)

        iterable = data.all() if isinstance(data, models.Manager) else data

        data = []
        evaluate_queue = defaultdict(list)

        for item in iterable:
            entry = self.child.to_representation(item)
            if "pdf_data" in entry:
                for k, v in entry["pdf_data"].items():
                    if isinstance(v, tuple) and callable(v[0]):
                        evaluate_queue[v[0]].append((v[1], entry, k))
            data.append(entry)

        for func, entries in evaluate_queue.items():
            results = func([item for (item, entry, k) in entries])
            for (item, entry, k), result in zip(entries, results):
                entry["pdf_data"][k] = result

        return data


class OrderPositionPluginDataField(serializers.Field):
    def to_representation(self, value: OrderPosition):
        d = {}
        if value and value.pk:
            for recv, resp in orderposition_api_details.send(
                sender=self.context.get("event") or value.order.event,
                orderposition=value
            ):
                d.update(resp)
        return d


class OrderPositionSerializer(I18nAwareModelSerializer):
    checkins = InlineCheckinSerializer(many=True, read_only=True)
    print_logs = PrintLogSerializer(many=True, read_only=True)
    answers = MixedAnswerListSerializer(child=AnswerSerializer(), source='*')
    downloads = PositionDownloadsField(source='*', read_only=True)
    order = serializers.SlugRelatedField(slug_field='code', read_only=True)
    pdf_data = PdfDataSerializer(source='*', read_only=True)
    seat = InlineSeatSerializer(read_only=True)
    country = CompatibleCountryField(source='*')
    attendee_name = serializers.CharField(required=False)
    plugin_data = OrderPositionPluginDataField(source='*', allow_null=True, read_only=True)
    tax_rate = CompatDecimalField(max_digits=7, decimal_places=4)

    class Meta:
        list_serializer_class = OrderPositionListSerializer
        model = OrderPosition
        fields = ('id', 'order', 'positionid', 'item', 'variation', 'price', 'attendee_name', 'attendee_name_parts',
                  'company', 'street', 'zipcode', 'city', 'country', 'state', 'discount',
                  'attendee_email', 'voucher', 'tax_rate', 'tax_value', 'secret', 'addon_to', 'subevent', 'checkins',
                  'print_logs', 'downloads', 'answers', 'tax_rule', 'tax_code', 'pseudonymization_id', 'pdf_data', 'seat',
                  'canceled', 'valid_from', 'valid_until', 'blocked', 'voucher_budget_use', 'plugin_data')
        read_only_fields = (
            'id', 'order', 'positionid', 'item', 'variation', 'price', 'voucher', 'tax_rate', 'tax_value', 'secret',
            'addon_to', 'subevent', 'checkins', 'downloads', 'answers', 'tax_rule', 'tax_code', 'pseudonymization_id',
            'pdf_data', 'seat', 'canceled', 'discount', 'valid_from', 'valid_until', 'blocked', 'voucher_budget_use'
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        pdf_data_forbidden = (
            # We check this based on permission if we are on /events/…/orders/ or /events/…/orderpositions/ or
            # /events/…/checkinlists/…/positions/
            # We're unable to check this on this level if we're on /checkinrpc/, in which case we rely on the view
            # layer to not set pdf_data=true in the first place.
            request and hasattr(request, 'eventpermset') and 'event.orders:read' not in request.eventpermset
        )
        if ('pdf_data' in self.context and not self.context['pdf_data']) or pdf_data_forbidden:
            self.fields.pop('pdf_data', None)

    def validate(self, data):
        raise TypeError("this serializer is readonly")

    def to_representation(self, data):
        if isinstance(self.parent, (OrderListSerializer, OrderPositionListSerializer)):
            # Do not execute our custom code because it will be executed by OrderListSerializer later for the
            # full result set.
            return super().to_representation(data)

        entry = super().to_representation(data)
        if "pdf_data" in entry:
            for k, v in entry["pdf_data"].items():
                if isinstance(v, tuple) and callable(v[0]):
                    entry["pdf_data"][k] = v[0]([v[1]])[0]

        return entry


class OrganizerOrderPositionSerializer(OrderPositionSerializer):
    event = SlugRelatedField(slug_field='slug', read_only=True)

    class Meta(OrderPositionSerializer.Meta):
        fields = OrderPositionSerializer.Meta.fields + ('event',)
        read_only_fields = OrderPositionSerializer.Meta.read_only_fields + ('event',)


class RequireAttentionField(serializers.Field):
    def to_representation(self, instance: OrderPosition):
        return instance.require_checkin_attention


class AttendeeNameField(serializers.Field):
    def to_representation(self, instance: OrderPosition):
        an = instance.attendee_name
        if not an:
            if instance.addon_to_id:
                an = instance.addon_to.attendee_name
        if not an:
            try:
                an = instance.order.invoice_address.name
            except InvoiceAddress.DoesNotExist:
                pass
        return an


class AttendeeNamePartsField(serializers.Field):
    def to_representation(self, instance: OrderPosition):
        an = instance.attendee_name
        p = instance.attendee_name_parts
        if not an:
            if instance.addon_to_id:
                an = instance.addon_to.attendee_name
                p = instance.addon_to.attendee_name_parts
        if not an:
            try:
                p = instance.order.invoice_address.name_parts
            except InvoiceAddress.DoesNotExist:
                pass
        return p


class CheckinListOrderPositionSerializer(OrderPositionSerializer):
    require_attention = RequireAttentionField(source='*')
    answers = AnswerSerializer(many=True)
    attendee_name = AttendeeNameField(source='*')
    attendee_name_parts = AttendeeNamePartsField(source='*')
    order__status = serializers.SlugRelatedField(read_only=True, slug_field='status', source='order')
    order__valid_if_pending = serializers.SlugRelatedField(read_only=True, slug_field='valid_if_pending', source='order')
    order__require_approval = serializers.SlugRelatedField(read_only=True, slug_field='require_approval', source='order')
    order__locale = serializers.SlugRelatedField(read_only=True, slug_field='locale', source='order')

    class Meta:
        model = OrderPosition
        fields = ('id', 'order', 'positionid', 'item', 'variation', 'price', 'attendee_name', 'attendee_name_parts',
                  'company', 'street', 'zipcode', 'city', 'country', 'state',
                  'attendee_email', 'voucher', 'tax_rate', 'tax_value', 'secret', 'addon_to', 'subevent', 'checkins',
                  'print_logs', 'downloads', 'answers', 'tax_rule', 'pseudonymization_id', 'pdf_data', 'seat',
                  'require_attention', 'order__status', 'order__valid_if_pending', 'order__require_approval',
                  'order__locale', 'valid_from', 'valid_until', 'blocked')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if 'subevent' in self.context['expand']:
            self.fields['subevent'] = SubEventSerializer(read_only=True)

        if 'item' in self.context['expand']:
            self.fields['item'] = ItemSerializer(read_only=True, context=self.context)

        if 'variation' in self.context['expand']:
            self.fields['variation'] = InlineItemVariationSerializer(read_only=True, context=self.context)

        if 'answers.question' in self.context['expand']:
            self.fields['answers'].child.fields['question'] = POSCompatQuestionSerializer(read_only=True)
            # TODO(questionnaires-later) simplify the API response
            # (this is currently required for show_during_checkin questions in pretixSCAN)

        if 'addons' in self.context['expand']:
            # Experimental feature, undocumented on purpose for now in case we need to remove it again
            # for performance reasons
            subl = CheckinListOrderPositionSerializer(read_only=True, many=True, context={
                **self.context,
                'expand': [v for v in self.context['expand'] if v != 'addons'],
                'pdf_data': False,
            })
            self.fields['addons'] = subl


class OrderPaymentTypeField(serializers.Field):
    # TODO: Remove after pretix 2.2
    def to_representation(self, instance: Order):
        t = None
        if instance.pk:
            for p in instance.payments.all():
                t = p.provider
        return t


class OrderPaymentDateField(serializers.DateField):
    # TODO: Remove after pretix 2.2
    def to_representation(self, instance: Order):
        t = None
        if instance.pk:
            for p in instance.payments.all():
                t = p.payment_date or t
        if t:
            return super().to_representation(t.date())


class OrderFeeSerializer(I18nAwareModelSerializer):
    tax_rate = CompatDecimalField(max_digits=7, decimal_places=4)

    class Meta:
        model = OrderFee
        fields = ('id', 'fee_type', 'value', 'description', 'internal_type', 'tax_rate', 'tax_value', 'tax_rule',
                  'tax_code', 'canceled')


class PaymentURLField(serializers.URLField):
    def to_representation(self, instance: OrderPayment):
        if instance.state != OrderPayment.PAYMENT_STATE_CREATED:
            return None
        return eventreverse_absolute(instance.order.event, 'presale:event.order.pay', kwargs={
            'order': instance.order.code,
            'secret': instance.order.secret,
            'payment': instance.pk,
        })


class PaymentDetailsField(serializers.Field):
    def to_representation(self, value: OrderPayment):
        pp = value.payment_provider
        if not pp:
            return {}
        try:
            return pp.api_payment_details(value)
        except Exception:
            logger.exception("Failed to retrieve payment_details")
            return {}


class OrderPaymentSerializer(I18nAwareModelSerializer):
    payment_url = PaymentURLField(source='*', allow_null=True, read_only=True)
    details = PaymentDetailsField(source='*', allow_null=True, read_only=True)

    class Meta:
        model = OrderPayment
        fields = ('local_id', 'state', 'amount', 'created', 'payment_date', 'provider', 'payment_url',
                  'details')


class RefundDetailsField(serializers.Field):
    def to_representation(self, value: OrderRefund):
        pp = value.payment_provider
        if not pp:
            return {}
        return pp.api_refund_details(value)


class OrderRefundSerializer(I18nAwareModelSerializer):
    payment = SlugRelatedField(slug_field='local_id', read_only=True)
    details = RefundDetailsField(source='*', allow_null=True, read_only=True)

    class Meta:
        model = OrderRefund
        fields = ('local_id', 'state', 'source', 'amount', 'payment', 'created', 'execution_date', 'comment', 'provider',
                  'details')


class OrderURLField(serializers.URLField):
    def to_representation(self, instance: Order):
        return eventreverse_absolute(instance.event, 'presale:event.order', kwargs={
            'order': instance.code,
            'secret': instance.secret,
        })


class OrderListSerializer(serializers.ListSerializer):

    def to_representation(self, data):
        # We have a custom implementation of this method because PdfDataSerializer() might keep some elements
        # unevaluated with a (callable, input) tuple. We'll loop over these entries and evaluate them bulk-wise to
        # save on SQL queries.
        iterable = data.all() if isinstance(data, models.Manager) else data

        data = []
        evaluate_queue = defaultdict(list)

        for item in iterable:
            entry = self.child.to_representation(item)
            for p in entry.get("positions", []):
                if "pdf_data" in p:
                    for k, v in p["pdf_data"].items():
                        if isinstance(v, tuple) and callable(v[0]):
                            evaluate_queue[v[0]].append((v[1], p, k))
            data.append(entry)

        for func, entries in evaluate_queue.items():
            results = func([item for (item, entry, k) in entries])
            for (item, entry, k), result in zip(entries, results):
                entry["pdf_data"][k] = result

        return data


class OrderPluginDataField(serializers.Field):
    def to_representation(self, value: Order):
        d = {}
        if value and value.pk:
            for recv, resp in order_api_details.send(
                sender=self.context.get("event") or value.event,
                order=value
            ):
                d.update(resp)
        return d


class OrderSerializer(I18nAwareModelSerializer):
    event = SlugRelatedField(slug_field='slug', read_only=True)
    invoice_address = InvoiceAddressSerializer(allow_null=True)
    positions = OrderPositionSerializer(many=True, read_only=True)
    fees = OrderFeeSerializer(many=True, read_only=True)
    downloads = OrderDownloadsField(source='*', read_only=True)
    payments = OrderPaymentSerializer(many=True, read_only=True)
    refunds = OrderRefundSerializer(many=True, read_only=True)
    payment_date = OrderPaymentDateField(source='*', read_only=True)
    payment_provider = OrderPaymentTypeField(source='*', read_only=True)
    url = OrderURLField(source='*', read_only=True)
    customer = serializers.SlugRelatedField(slug_field='identifier', read_only=True)
    sales_channel = SlugScopedRelatedField(
        slug_field='identifier',
        queryset=lambda **context: context["organizer"].sales_channels.all() if "organizer" in context else context["event"].organizer.sales_channels.all(),
        required=False,
    )
    plugin_data = OrderPluginDataField(source='*', allow_null=True, read_only=True)
    answers = OrderAnswerListSerializer(child=OrderAnswerSerializer())

    class Meta:
        model = Order
        list_serializer_class = OrderListSerializer
        fields = (
            'code', 'event', 'status', 'testmode', 'secret', 'email', 'phone', 'locale', 'datetime', 'expires', 'payment_date',
            'payment_provider', 'fees', 'total', 'tax_rounding_mode', 'comment', 'custom_followup_at', 'invoice_address',
            'positions', 'downloads', 'checkin_attention', 'checkin_text', 'last_modified', 'payments', 'refunds',
            'require_approval', 'sales_channel', 'url', 'customer', 'valid_if_pending', 'api_meta', 'cancellation_date',
            'plugin_data', 'answers',
        )
        read_only_fields = (
            'code', 'status', 'testmode', 'secret', 'datetime', 'expires', 'payment_date',
            'payment_provider', 'fees', 'total', 'tax_rounding_mode', 'positions', 'downloads', 'customer',
            'last_modified', 'payments', 'refunds', 'require_approval', 'sales_channel', 'cancellation_date',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.context['pdf_data']:
            self.fields['positions'].child.fields.pop('pdf_data', None)

        includes = set(self.context['include'])
        if includes:
            for fname, field in list(self.fields.items()):
                if fname in includes:
                    continue
                elif hasattr(field, 'child'):  # Nested list serializers
                    found_any = False
                    for childfname, childfield in list(field.child.fields.items()):
                        if f'{fname}.{childfname}' not in includes:
                            field.child.fields.pop(childfname)
                        else:
                            found_any = True
                    if not found_any:
                        self.fields.pop(fname)
                elif isinstance(field, serializers.Serializer):  # Nested serializers
                    found_any = False
                    for childfname, childfield in list(field.fields.items()):
                        if f'{fname}.{childfname}' not in includes:
                            field.fields.pop(childfname)
                        else:
                            found_any = True
                    if not found_any:
                        self.fields.pop(fname)
                else:
                    self.fields.pop(fname)

        for exclude_field in self.context['exclude']:
            p = exclude_field.split('.')
            if p[0] in self.fields:
                if len(p) == 1:
                    del self.fields[p[0]]
                elif len(p) == 2:
                    self.fields[p[0]].child.fields.pop(p[1])

    def validate_locale(self, l):
        if l not in set(k for k in self.instance.event.settings.locales):
            raise ValidationError('"{}" is not a supported locale for this event.'.format(l))
        return l

    def update(self, instance, validated_data):
        # Even though all fields that shouldn't be edited are marked as read_only in the serializer
        # (hopefully), we'll be extra careful here and be explicit about the model fields we update.
        update_fields = ['comment', 'custom_followup_at', 'checkin_attention', 'checkin_text', 'email', 'locale',
                         'phone', 'valid_if_pending', 'api_meta']

        if 'invoice_address' in validated_data:
            iadata = validated_data.pop('invoice_address')

            if not iadata:
                try:
                    instance.invoice_address.delete()
                except InvoiceAddress.DoesNotExist:
                    pass
            else:
                name = iadata.pop('name', '')
                if name and not iadata.get('name_parts'):
                    iadata['name_parts'] = {
                        '_legacy': name
                    }
                try:
                    ia = instance.invoice_address
                    if iadata.get('vat_id') != ia.vat_id and 'vat_id_validated' not in iadata:
                        ia.vat_id_validated = False
                    self.fields['invoice_address'].update(ia, iadata)
                except InvoiceAddress.DoesNotExist:
                    InvoiceAddress.objects.create(order=instance, **iadata)

        order_answers = validated_data.pop('answers', None)
        if order_answers is not None:
            self.fields['answers'].update(instance, order_answers)

        for attr, value in validated_data.items():
            if attr in update_fields:
                setattr(instance, attr, value)

        instance.save(update_fields=update_fields)
        return instance


class AnswerQuestionOptionsField(serializers.Field):
    def to_representation(self, instance: QuestionAnswer):
        return [o.pk for o in instance.options.all()]


class SimulatedAnswerSerializer(AnswerSerializer):
    options = AnswerQuestionOptionsField(read_only=True, source='*')


class SimulatedOrderPositionSerializer(OrderPositionSerializer):
    answers = SimulatedAnswerSerializer(many=True)
    addon_to = serializers.SlugRelatedField(read_only=True, slug_field='positionid')


class SimulatedOrderSerializer(OrderSerializer):
    answers = SimulatedAnswerSerializer(many=True)
    positions = SimulatedOrderPositionSerializer(many=True, read_only=True)


class PriceCalcSerializer(serializers.Serializer):
    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.none(), required=False, allow_null=True)
    variation = serializers.PrimaryKeyRelatedField(queryset=ItemVariation.objects.none(), required=False, allow_null=True)
    subevent = serializers.PrimaryKeyRelatedField(queryset=SubEvent.objects.none(), required=False, allow_null=True)
    tax_rule = serializers.PrimaryKeyRelatedField(queryset=TaxRule.objects.none(), required=False, allow_null=True)
    locale = serializers.CharField(allow_null=True, required=False)

    def __init__(self, *args, **kwargs):
        event = kwargs.pop('event')
        super().__init__(*args, **kwargs)
        self.fields['item'].queryset = event.items.all()
        self.fields['tax_rule'].queryset = event.tax_rules.all()
        self.fields['variation'].queryset = ItemVariation.objects.filter(item__event=event)
        if event.has_subevents:
            self.fields['subevent'].queryset = event.subevents.all()
        else:
            del self.fields['subevent']


class AnswerCreateSerializer(AnswerSerializer):
    pass


class OrderFeeCreateSerializer(I18nAwareModelSerializer):
    _treat_value_as_percentage = serializers.BooleanField(default=False, required=False)
    _split_taxes_like_products = serializers.BooleanField(default=False, required=False)

    tax_rate = serializers.DecimalField(required=False, decimal_places=4, max_digits=7)
    tax_value = serializers.DecimalField(required=False, decimal_places=2, max_digits=13)
    value_includes_rounding_correction = serializers.DecimalField(required=False, decimal_places=2, max_digits=13)
    tax_value_includes_rounding_correction = serializers.DecimalField(required=False, decimal_places=2, max_digits=13)

    class Meta:
        model = OrderFee
        fields = (
            'fee_type', 'value', 'description', 'internal_type', 'tax_rule',
            '_treat_value_as_percentage', '_split_taxes_like_products',
            # The following fields should usually not be set by the client but computed by the backend. However, it makes
            # sense to set them when the decision on the tax rate is made irrevertably on the client side, such as with
            # pretixPOS.
            'tax_rate', 'tax_code',
            # The following fields are undocumented and only used by pretixPOS. They do *NOT* override the calculations
            # by the backends but are checked against them and must match exactly, otherwise the entire operation is
            # aborted to avoid diverging tax values between POS reports and backend reports.
            'tax_value', 'value_includes_rounding_correction', 'tax_value_includes_rounding_correction',
        )

    def validate_tax_rule(self, tr):
        if tr and tr.event != self.context['event']:
            raise ValidationError(
                'The specified tax rule does not belong to this event.'
            )
        return tr

    def validate(self, attrs):
        if attrs.get('_treat_value_as_percentage'):
            for k in ('tax_value', 'value_includes_rounding_correction', 'tax_value_includes_rounding_correction'):
                if k in attrs:
                    raise ValidationError({
                        k: ['You cannot ask for the value to be treated as a percentage if you already computed taxes.']
                    })
        if attrs.get('_split_taxes_like_products'):
            for k in ('tax_rate', 'tax_value', 'value_includes_rounding_correction', 'tax_value_includes_rounding_correction'):
                if k in attrs:
                    raise ValidationError({
                        k: ['You cannot ask for the value to be distributed over tax rates if you already set the tax rate or computed taxes.']
                    })
        if 'tax_rate' in attrs and 'tax_rule' not in attrs:
            raise ValidationError({
                'tax_rate': ['Tax rate cannot be stored without tax rule.']
            })

        if 'value_includes_rounding_correction' in attrs:
            # Make all computations like discounts on the price before rounding, later compare against rounding again
            attrs['value'] = attrs['value'] - attrs['value_includes_rounding_correction']
        return attrs


class OrderPositionCreateSerializer(I18nAwareModelSerializer):
    answers = MixedAnswerListSerializer(child=AnswerCreateSerializer(required=False), source='*', required=False)
    addon_to = serializers.IntegerField(required=False, allow_null=True)
    secret = serializers.CharField(required=False)
    attendee_name = serializers.CharField(required=False, allow_null=True)
    seat = serializers.CharField(required=False, allow_null=True)
    price = serializers.DecimalField(required=False, allow_null=True, decimal_places=2,
                                     max_digits=13)
    voucher = serializers.SlugRelatedField(slug_field='code', queryset=Voucher.objects.none(),
                                           required=False, allow_null=True)
    country = CompatibleCountryField(source='*')
    requested_valid_from = serializers.DateTimeField(required=False, allow_null=True)
    use_reusable_medium = serializers.PrimaryKeyRelatedField(queryset=ReusableMedium.objects.none(),
                                                             required=False, allow_null=True)
    tax_rate = serializers.DecimalField(required=False, decimal_places=4, max_digits=7)
    tax_value = serializers.DecimalField(required=False, decimal_places=2, max_digits=13)
    price_includes_rounding_correction = serializers.DecimalField(required=False, decimal_places=2, max_digits=13)
    tax_value_includes_rounding_correction = serializers.DecimalField(required=False, decimal_places=2, max_digits=13)

    class Meta:
        model = OrderPosition
        fields = (
            'positionid', 'item', 'variation', 'price', 'attendee_name', 'attendee_name_parts', 'attendee_email',
            'company', 'street', 'zipcode', 'city', 'country', 'state', 'is_bundled',
            'secret', 'addon_to', 'subevent', 'answers', 'seat', 'voucher', 'valid_from', 'valid_until',
            'requested_valid_from', 'use_reusable_medium', 'discount',
            # The following fields should usually not be set by the client but computed by the backend. However, it makes
            # sense to set them when the decision on the tax rate is made irrevertably on the client side, such as with
            # pretixPOS.
            'tax_rule', 'tax_rate', 'tax_code',
            # The following fields are undocumented and only used by pretixPOS. They do *NOT* override the calculations
            # by the backends but are checked against them and must match exactly, otherwise the entire operation is
            # aborted to avoid diverging tax values between POS reports and backend reports.
            'tax_value', 'price_includes_rounding_correction', 'tax_value_includes_rounding_correction',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for k, v in self.fields.items():
            if k in ('company', 'street', 'zipcode', 'city', 'country', 'state'):
                v.required = False
                v.allow_blank = True
                v.allow_null = True
        with scopes_disabled():
            if 'use_reusable_medium' in self.fields:
                self.fields['use_reusable_medium'].queryset = ReusableMedium.objects.all()

    def validate_secret(self, secret):
        if secret and OrderPosition.all.filter(order__event=self.context['event'], secret=secret).exists():
            raise ValidationError(
                'You cannot assign a position secret that already exists.'
            )
        return secret

    def validate_use_reusable_medium(self, m):
        if m.organizer_id != self.context['event'].organizer_id:
            raise ValidationError(
                'The specified medium does not belong to this organizer.'
            )
        return m

    def validate_item(self, item):
        if item.event != self.context['event']:
            raise ValidationError(
                'The specified item does not belong to this event.'
            )
        if not item.active:
            raise ValidationError(
                'The specified item is not active.'
            )
        return item

    def validate_tax_rule(self, tax_rule):
        if tax_rule.event != self.context['event']:
            raise ValidationError(
                'The specified tax rule does not belong to this event.'
            )
        return tax_rule

    def validate_subevent(self, subevent):
        if self.context['event'].has_subevents:
            if not subevent:
                raise ValidationError(
                    'You need to set a subevent.'
                )
            if subevent.event != self.context['event']:
                raise ValidationError(
                    'The specified subevent does not belong to this event.'
                )
        elif subevent:
            raise ValidationError(
                'You cannot set a subevent for this event.'
            )
        return subevent

    def validate(self, data):
        if data.get('item'):
            if data.get('item').has_variations:
                if not data.get('variation'):
                    raise ValidationError({'variation': ['You should specify a variation for this item.']})
                else:
                    if data.get('variation').item != data.get('item'):
                        raise ValidationError(
                            {'variation': ['The specified variation does not belong to the specified item.']}
                        )
            elif data.get('variation'):
                raise ValidationError(
                    {'variation': ['You cannot specify a variation for this item.']}
                )
        if data.get('attendee_name') and data.get('attendee_name_parts'):
            raise ValidationError(
                {'attendee_name': ['Do not specify attendee_name if you specified attendee_name_parts.']}
            )

        if data.get('attendee_name_parts') and not isinstance(data.get('attendee_name_parts'), dict):
            raise ValidationError({'attendee_name_parts': ['Invalid data type']})

        if data.get('attendee_name_parts') and '_scheme' not in data.get('attendee_name_parts'):
            data['attendee_name_parts']['_scheme'] = self.context['request'].event.settings.name_scheme

        if data.get('country'):
            if not pycountry.countries.get(alpha_2=data.get('country').code):
                raise ValidationError(
                    {'country': ['Invalid country code.']}
                )

        if data.get('state'):
            cc = str(data.get('country') or self.instance.country or '')
            if cc not in COUNTRIES_WITH_STATE_IN_ADDRESS:
                raise ValidationError(
                    {'state': ['States are not supported in country "{}".'.format(cc)]}
                )
            if not pycountry.subdivisions.get(code=cc + '-' + data.get('state')):
                raise ValidationError(
                    {'state': ['"{}" is not a known subdivision of the country "{}".'.format(data.get('state'), cc)]}
                )

        if data.get('price') is None and data.get('discount'):
            raise ValidationError(
                {'discount': ['You can only specify a discount if you do the price computation, but price is not set.']}
            )

        if 'tax_rate' in data and 'tax_rule' not in data and not data['item'].tax_rule_id:
            raise ValidationError({
                'tax_rate': ['Tax rate cannot be stored without tax rule.']
            })

        if 'price_includes_rounding_correction' in data:
            # Make all computations like discounts on the price before rounding, later compare against rounding again
            data['price'] = data['price'] - data['price_includes_rounding_correction']

        return data


class WrappedList:
    def __init__(self, data):
        self._data = data

    def all(self):
        return self._data


class WrappedModel:
    def __init__(self, model):
        self._wrapped = model

    def __getattr__(self, item):
        return getattr(self._wrapped, item)

    def save(self, *args, **kwargs):
        raise NotImplementedError

    def delete(self, *args, **kwargs):
        raise NotImplementedError


class OrderCreateSerializer(I18nAwareModelSerializer):
    invoice_address = InvoiceAddressSerializer(required=False)
    positions = OrderPositionCreateSerializer(many=True, required=True)
    fees = OrderFeeCreateSerializer(many=True, required=False)
    status = serializers.ChoiceField(choices=(
        ('n', Order.STATUS_PENDING),
        ('p', Order.STATUS_PAID),
    ), default='n', required=False)
    code = serializers.CharField(
        required=False,
        max_length=16,
        min_length=5
    )
    comment = serializers.CharField(required=False, allow_blank=True)
    custom_followup_at = serializers.DateField(required=False, allow_null=True)
    payment_provider = serializers.CharField(required=False, allow_null=True)
    payment_info = CompatibleJSONField(required=False)
    consume_carts = serializers.ListField(child=serializers.CharField(), required=False)
    force = serializers.BooleanField(default=False, required=False)
    payment_date = serializers.DateTimeField(required=False, allow_null=True)
    send_email = serializers.BooleanField(default=False, required=False, allow_null=True)
    require_approval = serializers.BooleanField(default=False, required=False)
    simulate = serializers.BooleanField(default=False, required=False)
    customer = serializers.SlugRelatedField(slug_field='identifier', queryset=Customer.objects.none(), required=False)
    sales_channel = serializers.SlugRelatedField(
        slug_field='identifier',
        queryset=SalesChannel.objects.none(),
        required=False,
    )
    tax_rounding_mode = serializers.ChoiceField(choices=ROUNDING_MODES, allow_null=True, required=False,)
    locale = serializers.ChoiceField(choices=[], required=False, allow_null=True)
    use_gift_cards = serializers.ListField(child=serializers.CharField(required=False), required=False)
    answers = OrderAnswerListSerializer(child=OrderAnswerSerializer(required=False), required=False)
    total = serializers.DecimalField(required=False, decimal_places=2, max_digits=13)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['positions'].child.fields['voucher'].queryset = self.context['event'].vouchers.all()
        self.fields['positions'].child.fields['discount'].queryset = self.context['event'].discounts.all()
        self.fields['customer'].queryset = self.context['event'].organizer.customers.all()
        self.fields['expires'].required = False
        self.fields["sales_channel"].queryset = self.context["event"].organizer.sales_channels.all()
        self.fields["locale"].choices = self.context['event'].settings.locales

    class Meta:
        model = Order
        fields = ('code', 'status', 'testmode', 'email', 'phone', 'locale', 'payment_provider', 'fees', 'comment', 'sales_channel',
                  'invoice_address', 'positions', 'checkin_attention', 'checkin_text', 'payment_info', 'payment_date',
                  'consume_carts', 'force', 'send_email', 'simulate', 'customer', 'custom_followup_at', 'total',
                  'require_approval', 'valid_if_pending', 'expires', 'api_meta', 'tax_rounding_mode', 'use_gift_cards',
                  'answers',)

    def validate_payment_provider(self, pp):
        if pp is None:
            return None
        if pp not in self.context['event'].get_payment_providers():
            raise ValidationError('The given payment provider is not known.')
        if pp == "giftcard":
            raise serializers.ValidationError("Cannot create giftcard payment. Use `use_gift_cards` instead")

        return pp

    def validate_payment_info(self, info):
        if info:
            try:
                obj = json.loads(info)
            except ValueError:
                raise ValidationError('payment_info must be valid JSON.')

            if not isinstance(obj, dict):
                # only objects are allowed
                raise ValidationError('payment_info must be a JSON object.')
        return info

    def validate_expires(self, expires):
        if expires < now():
            raise ValidationError('Expiration date must be in the future.')
        return expires

    def validate_code(self, code):
        if code and Order.objects.filter(event__organizer=self.context['event'].organizer, code=code).exists():
            raise ValidationError(
                'This order code is already in use.'
            )
        if any(c not in 'ABCDEFGHJKLMNPQRSTUVWXYZ1234567890' for c in code):
            raise ValidationError(
                'This order code contains invalid characters.'
            )
        return code

    def validate_positions(self, data):
        if not data:
            raise ValidationError(
                'An order cannot be empty.'
            )
        if len(data) > settings.PRETIX_MAX_ORDER_SIZE:
            raise ValidationError(
                'Orders cannot have more than %(max)s positions.' % {'max': settings.PRETIX_MAX_ORDER_SIZE}
            )
        errs = [{} for p in data]
        if any([p.get('positionid') for p in data]):
            if not all([p.get('positionid') for p in data]):
                for i, p in enumerate(data):
                    if not p.get('positionid'):
                        errs[i]['positionid'] = [
                            'If you set position IDs manually, you need to do so for all positions.'
                        ]
                raise ValidationError(errs)

            last_non_add_on = None
            last_posid = 0

            for i, p in enumerate(data):
                if p['positionid'] != last_posid + 1:
                    errs[i]['positionid'] = [
                        'Position IDs need to be consecutive.'
                    ]
                if p.get('addon_to') and p['addon_to'] != last_non_add_on:
                    errs[i]['addon_to'] = [
                        "If you set addon_to, you need to make sure that the referenced "
                        "position ID exists and is transmitted directly before its add-ons."
                    ]

                if not p.get('addon_to'):
                    last_non_add_on = p['positionid']
                last_posid = p['positionid']

        elif any([p.get('addon_to') for p in data]):
            errs = [
                {'positionid': ["If you set addon_to on any position, you need to specify position IDs manually."]}
                for p in data
            ]
        else:
            for i, p in enumerate(data):
                p['positionid'] = i + 1

        if any(errs):
            raise ValidationError(errs)
        return data

    def create(self, validated_data):
        fees_data = validated_data.pop('fees') if 'fees' in validated_data else []
        positions_data = validated_data.pop('positions') if 'positions' in validated_data else []
        payment_provider = validated_data.pop('payment_provider', None)
        payment_info = validated_data.pop('payment_info', '{}')
        payment_date = validated_data.pop('payment_date', now())
        force = validated_data.pop('force', False)
        simulate = validated_data.pop('simulate', False)
        gift_card_secrets = validated_data.pop('use_gift_cards') if 'use_gift_cards' in validated_data else []
        order_answers = validated_data.pop('answers', None)

        if (payment_provider is not None or payment_info != '{}') and len(gift_card_secrets) > 0:
            raise ValidationError({"use_gift_cards": ['The attribute use_gift_cards is not compatible with payment_provider or payment_info']})
        if validated_data.get('status') != Order.STATUS_PENDING and len(gift_card_secrets) > 0:
            raise ValidationError({"use_gift_cards": ['The attribute use_gift_cards is only supported for orders that are created as pending']})
        if len(set(gift_card_secrets)) != len(gift_card_secrets):
            raise ValidationError({"use_gift_cards": ['Multiple copies of the same gift card secret are not allowed']})

        if not validated_data.get("sales_channel"):
            validated_data["sales_channel"] = self.context['event'].organizer.sales_channels.get(identifier="web")

        if validated_data.get("testmode") and not validated_data["sales_channel"].type_instance.testmode_supported:
            raise ValidationError({"testmode": ["This sales channel does not provide support for test mode."]})

        self._send_mail = validated_data.pop('send_email', False)
        if self._send_mail is None:
            self._send_mail = validated_data["sales_channel"].identifier in self.context['event'].settings.mail_sales_channel_placed_paid

        if 'invoice_address' in validated_data:
            iadata = validated_data.pop('invoice_address')
            name = iadata.pop('name', '')
            if name and not iadata.get('name_parts'):
                iadata['name_parts'] = {
                    '_legacy': name
                }
            ia = InvoiceAddress(**iadata)
        else:
            ia = None

        quotas_by_item = {}
        quota_diff_for_locking = Counter()
        voucher_diff_for_locking = Counter()
        seat_diff_for_locking = Counter()
        quota_usage = Counter()
        voucher_usage = Counter()
        seat_usage = Counter()
        v_budget = {}
        now_dt = now()
        delete_cps = []
        consume_carts = validated_data.pop('consume_carts', [])

        for pos_data in positions_data:
            if (pos_data.get('item'), pos_data.get('variation'), pos_data.get('subevent')) not in quotas_by_item:
                quotas_by_item[pos_data.get('item'), pos_data.get('variation'), pos_data.get('subevent')] = list(
                    pos_data.get('variation').quotas.filter(subevent=pos_data.get('subevent'))
                    if pos_data.get('variation')
                    else pos_data.get('item').quotas.filter(subevent=pos_data.get('subevent'))
                )
            for q in quotas_by_item[pos_data.get('item'), pos_data.get('variation'), pos_data.get('subevent')]:
                quota_diff_for_locking[q] += 1
            if pos_data.get('voucher'):
                voucher_diff_for_locking[pos_data['voucher']] += 1
            if pos_data.get('seat'):
                try:
                    seat = self.context['event'].seats.get(seat_guid=pos_data['seat'], subevent=pos_data.get('subevent'))
                except Seat.DoesNotExist:
                    pos_data['seat'] = Seat.DoesNotExist
                else:
                    pos_data['seat'] = seat
                    seat_diff_for_locking[pos_data['seat']] += 1

        if consume_carts:
            offset = now() + timedelta(seconds=LOCK_TRUST_WINDOW)
            for cp in CartPosition.objects.filter(
                event=self.context['event'], cart_id__in=consume_carts, expires__gt=now_dt
            ):
                quotas = (cp.variation.quotas.filter(subevent=cp.subevent)
                          if cp.variation else cp.item.quotas.filter(subevent=cp.subevent))
                for quota in quotas:
                    if cp.expires > offset:
                        quota_diff_for_locking[quota] -= 1
                    quota_usage[quota] -= 1
                if cp.voucher:
                    if cp.expires > offset:
                        voucher_diff_for_locking[cp.voucher] -= 1
                    voucher_usage[cp.voucher] -= 1
                if cp.seat:
                    if cp.expires > offset:
                        seat_diff_for_locking[cp.seat] -= 1
                    seat_usage[cp.seat] -= 1
                delete_cps.append(cp)

        if not simulate:
            full_lock_required = seat_diff_for_locking and self.context['event'].settings.seating_minimal_distance > 0
            if full_lock_required:
                # We lock the entire event in this case since we don't want to deal with fine-granular locking
                # in the case of seating distance enforcement
                lock_objects([self.context['event']])
            else:
                lock_objects(
                    [q for q, d in quota_diff_for_locking.items() if d > 0 and q.size is not None and not force] +
                    [v for v, d in voucher_diff_for_locking.items() if d > 0 and not force] +
                    [s for s, d in seat_diff_for_locking.items() if d > 0],
                    shared_lock_objects=[self.context['event']]
                )

        qa = QuotaAvailability()
        qa.queue(*[q for q, d in quota_diff_for_locking.items() if d > 0])
        qa.compute()
        v_avail = {}

        # These are not technically correct as diff use due to the time offset applied above, so let's prevent accidental
        # use further down
        del quota_diff_for_locking, voucher_diff_for_locking, seat_diff_for_locking

        errs = [{} for p in positions_data]

        for i, pos_data in enumerate(positions_data):
            if pos_data.get('voucher'):
                v = pos_data['voucher']

                if pos_data.get('addon_to'):
                    errs[i]['voucher'] = ['Vouchers are currently not supported for add-on products.']
                    continue

                if not v.applies_to(pos_data['item'], pos_data.get('variation')):
                    errs[i]['voucher'] = [error_messages['voucher_invalid_item']]
                    continue

                if v.subevent_id and pos_data.get('subevent').pk != v.subevent_id:
                    errs[i]['voucher'] = [error_messages['voucher_invalid_subevent']]
                    continue

                if v.valid_until is not None and v.valid_until < now_dt:
                    errs[i]['voucher'] = [error_messages['voucher_expired']]
                    continue

                voucher_usage[v] += 1
                if voucher_usage[v] > 0:
                    if v not in v_avail:
                        v.refresh_from_db(fields=['redeemed'])
                        redeemed_in_carts = CartPosition.objects.filter(
                            Q(voucher=v) & Q(event=self.context['event']) & Q(expires__gte=now_dt)
                        ).exclude(pk__in=[cp.pk for cp in delete_cps])
                        v_avail[v] = v.max_usages - v.redeemed - redeemed_in_carts.count()
                    if v_avail[v] < voucher_usage[v]:
                        errs[i]['voucher'] = [
                            'The voucher has already been used the maximum number of times.'
                        ]

                if v.budget is not None:
                    price = pos_data.get('price')
                    listed_price = get_listed_price(pos_data.get('item'), pos_data.get('variation'), pos_data.get('subevent'))

                    if pos_data.get('voucher'):
                        price_after_voucher = pos_data.get('voucher').calculate_price(listed_price)
                    else:
                        price_after_voucher = listed_price
                    if price is None:
                        price = price_after_voucher

                    if v not in v_budget:
                        v_budget[v] = v.budget - v.budget_used()
                    disc = max(listed_price - price, 0)
                    if disc > v_budget[v]:
                        new_disc = v_budget[v]
                        v_budget[v] -= new_disc
                        if new_disc == Decimal('0.00') or pos_data.get('price') is not None:
                            errs[i]['voucher'] = [
                                'The voucher has a remaining budget of {}, therefore a discount of {} can not be '
                                'given.'.format(v_budget[v] + new_disc, disc)
                            ]
                            continue
                        pos_data['price'] = price + (disc - new_disc)
                    else:
                        v_budget[v] -= disc

            seated = pos_data.get('item').seat_category_mappings.filter(subevent=pos_data.get('subevent')).exists()
            if pos_data.get('seat'):
                if pos_data.get('addon_to'):
                    errs[i]['seat'] = ['Seats are currently not supported for add-on products.']
                    continue
                if not seated:
                    errs[i]['seat'] = ['The specified product does not allow to choose a seat.']
                seat = pos_data['seat']
                if seat is Seat.DoesNotExist:
                    errs[i]['seat'] = ['The specified seat does not exist.']
                else:
                    seat_usage[seat] += 1
                    sales_channel_id = validated_data['sales_channel'].identifier
                    if (seat_usage[seat] > 0 and not seat.is_available(sales_channel=sales_channel_id)) or seat_usage[seat] > 1:
                        errs[i]['seat'] = [gettext_lazy('The selected seat "{seat}" is not available.').format(seat=seat.name)]
            elif seated:
                errs[i]['seat'] = ['The specified product requires to choose a seat.']

            requested_valid_from = pos_data.pop('requested_valid_from', None)
            if 'valid_from' not in pos_data and 'valid_until' not in pos_data:
                valid_from, valid_until = pos_data['item'].compute_validity(
                    requested_start=(
                        requested_valid_from
                        if requested_valid_from and pos_data['item'].validity_dynamic_start_choice
                        else now()
                    ),
                    enforce_start_limit=True,
                    override_tz=self.context['event'].timezone,
                )
                pos_data['valid_from'] = valid_from
                pos_data['valid_until'] = valid_until

        if not force:
            for i, pos_data in enumerate(positions_data):
                if pos_data.get('voucher'):
                    if pos_data['voucher'].allow_ignore_quota or pos_data['voucher'].block_quota:
                        continue

                if pos_data.get('subevent'):
                    if pos_data.get('item').pk in pos_data['subevent'].item_overrides and pos_data['subevent'].item_overrides[pos_data['item'].pk].disabled:
                        errs[i]['item'] = [gettext_lazy('The product "{}" is not available on this date.').format(
                            str(pos_data.get('item'))
                        )]
                    if (
                            pos_data.get('variation') and pos_data['variation'].pk in pos_data['subevent'].var_overrides and
                            pos_data['subevent'].var_overrides[pos_data['variation'].pk].disabled
                    ):
                        errs[i]['item'] = [gettext_lazy('The product "{}" is not available on this date.').format(
                            str(pos_data.get('item'))
                        )]

                new_quotas = quotas_by_item[pos_data.get('item'), pos_data.get('variation'), pos_data.get('subevent')]
                if len(new_quotas) == 0:
                    errs[i]['item'] = [gettext_lazy('The product "{}" is not assigned to a quota.').format(
                        str(pos_data.get('item'))
                    )]
                else:
                    for quota in new_quotas:
                        quota_usage[quota] += 1
                        if quota_usage[quota] > 0 and qa.results[quota][1] is not None:
                            if qa.results[quota][1] < quota_usage[quota]:
                                errs[i]['item'] = [
                                    gettext_lazy('There is not enough quota available on quota "{}" to perform the operation.').format(
                                        quota.name
                                    )
                                ]

        if any(errs):
            raise ValidationError({'positions': errs})

        if validated_data.get('locale', None) is None:
            validated_data['locale'] = self.context['event'].settings.locale

        expected_total = validated_data.pop('total', None)
        order = Order(event=self.context['event'], **validated_data)
        if not validated_data.get('expires'):
            order.set_expires(subevents=[p.get('subevent') for p in positions_data])
        order.meta_info = "{}"
        order.total = Decimal('0.00')
        if validated_data.get('require_approval') is not None:
            order.require_approval = validated_data['require_approval']
        if simulate:
            order = WrappedModel(order)
            order.last_modified = now()
            order.code = 'PREVIEW'
        else:
            order.save()

        if ia:
            if not simulate:
                ia.order = order
                ia.save()
            else:
                order.invoice_address = ia
                ia.last_modified = now()

        if simulate:
            answers = []
            for answ_data in (order_answers or []):
                options = answ_data.pop('options', [])
                answ = WrappedModel(QuestionAnswer(**answ_data))
                answ.options = WrappedList(options)
                answers.append(answ)
            order.answers = answers
        elif order_answers is not None:
            self.fields['answers'].update(order, order_answers)

        # Generate position objects
        pos_map = {}
        for pos_data in positions_data:
            addon_to = pos_data.pop('addon_to', None)
            attendee_name = pos_data.pop('attendee_name', '')
            if attendee_name and not pos_data.get('attendee_name_parts'):
                pos_data['attendee_name_parts'] = {
                    '_legacy': attendee_name
                }
            pos = OrderPosition(**{k: v for k, v in pos_data.items() if k not in (
                'answers',
                '_quotas',
                'use_reusable_medium',
                'tax_value',
                'price_includes_rounding_correction',
                'tax_value_includes_rounding_correction',
            )})
            if simulate:
                pos.order = order._wrapped
            else:
                pos.order = order
            if addon_to:
                if simulate:
                    pos.addon_to = pos_map[addon_to]
                else:
                    pos.addon_to = pos_map[addon_to]

            pos_map[pos.positionid] = pos
            pos_data['__instance'] = pos

        # Calculate prices if not set
        for pos_data in positions_data:
            pos = pos_data['__instance']
            if pos.addon_to_id and is_included_for_free(pos.item, pos.addon_to):
                listed_price = Decimal('0.00')
            else:
                listed_price = get_listed_price(pos.item, pos.variation, pos.subevent)

            if pos.price is None:
                if pos.voucher:
                    price_after_voucher = pos.voucher.calculate_price(listed_price)
                else:
                    price_after_voucher = listed_price

                line_price = get_line_price(
                    price_after_voucher=price_after_voucher,
                    custom_price_input=None,
                    custom_price_input_is_net=False,
                    tax_rule=pos.item.tax_rule,
                    invoice_address=ia,
                    bundled_sum=Decimal('0.00'),
                )
                pos.price = line_price.gross
                pos._auto_generated_price = True
            else:
                if pos.voucher:
                    if not pos.item.tax_rule or pos.item.tax_rule.price_includes_tax:
                        price_after_voucher = max(pos.price, pos.voucher.calculate_price(listed_price))
                    else:
                        pos._calculate_tax(
                            invoice_address=ia,
                            tax_rule=pos_data.get('tax_rule'),
                            override_tax_rate=pos_data.get('tax_rate'),
                            override_tax_code=pos_data.get('tax_code'),
                        )
                        price_after_voucher = max(pos.price - pos.tax_value, pos.voucher.calculate_price(listed_price))
                else:
                    price_after_voucher = listed_price
                pos._auto_generated_price = False
            pos._voucher_discount = listed_price - price_after_voucher
            if pos.voucher:
                pos.voucher_budget_use = max(listed_price - price_after_voucher, Decimal('0.00'))

        order_positions = [pos_data['__instance'] for pos_data in positions_data]
        if not any([p.get("discount") for p in positions_data]):
            # If any discount is set by the client (i.e. pretixPOS), we do not recalculate but believe the client
            # to avoid differences in end results.
            discount_results = apply_discounts(
                self.context['event'],
                order.sales_channel,
                [
                    (cp.item_id, cp.subevent_id, cp.subevent.date_from if cp.subevent_id else None, cp.price,
                     cp.addon_to, cp.is_bundled, pos._voucher_discount)
                    for cp in order_positions
                ]
            )
            for cp, (new_price, discount) in zip(order_positions, discount_results):
                if new_price != pos.price and pos._auto_generated_price:
                    pos.price = new_price
                pos.discount = discount

        # Save instances
        for pos_data in positions_data:
            answers_data = pos_data.pop('answers', [])
            use_reusable_medium = pos_data.pop('use_reusable_medium', None)
            pos = pos_data['__instance']
            pos._calculate_tax(
                invoice_address=ia,
                tax_rule=pos_data.get('tax_rule', None),
                override_tax_rate=pos_data.get('tax_rate'),
                override_tax_code=pos_data.get('tax_code'),
            )

            if simulate:
                pos = WrappedModel(pos)
                pos.id = 0
                answers = []
                for answ_data in answers_data:
                    options = answ_data.pop('options', [])
                    answ = WrappedModel(QuestionAnswer(**answ_data))
                    answ.options = WrappedList(options)
                    answers.append(answ)
                pos.answers = answers
                pos.pseudonymization_id = "PREVIEW"
                pos.checkins = []
                pos.print_logs = []
                pos_map[pos.positionid] = pos
            else:
                if pos.voucher:
                    Voucher.objects.filter(pk=pos.voucher.pk).update(redeemed=F('redeemed') + 1)
                pos.save()

                pos.set_answers(
                    answers_data,
                    ignore_duplicates=True,  # Workaround for a pretixPOS bug :-(
                    answercache=dict()
                )

                if use_reusable_medium:
                    if pos.item.media_policy not in (Item.MEDIA_POLICY_APPEND, Item.MEDIA_POLICY_APPEND_OR_NEW):
                        for op_pk in use_reusable_medium.linked_orderpositions.values_list('pk', flat=True):
                            use_reusable_medium.log_action(
                                'pretix.reusable_medium.linked_orderposition.removed',
                                data={
                                    'linked_orderposition': op_pk,
                                }
                            )
                        use_reusable_medium.linked_orderpositions.set([pos])
                    else:
                        use_reusable_medium.linked_orderpositions.add(pos)
                    use_reusable_medium.log_action(
                        'pretix.reusable_medium.linked_orderposition.added',
                        data={
                            'by_order': order.code,
                            'linked_orderposition': pos.pk,
                        }
                    )
                    use_reusable_medium.touch()

        if not simulate:
            for cp in delete_cps:
                if cp.addon_to_id:
                    continue
                cp.addons.all().delete()
                cp.delete()

        order.total = sum([p.price for p in pos_map.values()])
        fees = []
        for fee_data in fees_data:
            is_percentage = fee_data.pop('_treat_value_as_percentage', False)
            if is_percentage:
                fee_data['value'] = round_decimal(order.total * (fee_data['value'] / Decimal('100.00')),
                                                  self.context['event'].currency)
            is_split_taxes = fee_data.pop('_split_taxes_like_products', False)

            if is_split_taxes and order.total:
                d = defaultdict(lambda: Decimal('0.00'))
                trz = TaxRule.zero()
                for p in pos_map.values():
                    tr = p.tax_rule
                    d[tr] += p.price - p.tax_value

                base_values = sorted([tuple(t) for t in d.items()], key=lambda t: (t[0] or trz).rate)
                sum_base = sum(t[1] for t in base_values)
                fee_values = [(t[0], round_decimal(fee_data['value'] * t[1] / sum_base, self.context['event'].currency))
                              for t in base_values]
                sum_fee = sum(t[1] for t in fee_values)

                # If there are rounding differences, we fix them up, but always leaning to the benefit of the tax
                # authorities
                if sum_fee > fee_data['value']:
                    fee_values[0] = (fee_values[0][0], fee_values[0][1] + (fee_data['value'] - sum_fee))
                elif sum_fee < fee_data['value']:
                    fee_values[-1] = (fee_values[-1][0], fee_values[-1][1] + (fee_data['value'] - sum_fee))

                for tr, val in fee_values:
                    fee_data['tax_rule'] = tr
                    fee_data['value'] = val
                    f = OrderFee(**{k: v for k, v in fee_data.items() if k not in (
                        'tax_value',
                        'value_includes_rounding_correction',
                        'tax_value_includes_rounding_correction'
                    )})
                    f.order = order._wrapped if simulate else order
                    f._calculate_tax()
                    fees.append(f)
                    if simulate:
                        f.id = 0
                    else:
                        f.save()
            else:
                f = OrderFee(**{k: v for k, v in fee_data.items() if k not in (
                    'tax_value',
                    'value_includes_rounding_correction',
                    'tax_value_includes_rounding_correction'
                )})
                f.order = order._wrapped if simulate else order
                f._calculate_tax(
                    override_tax_rate=fee_data.get('tax_rate'),
                    override_tax_code=fee_data.get('tax_code'),
                )
                fee_data['__instance'] = f
                fees.append(f)
                if simulate:
                    f.id = 0
                else:
                    f.save()

        rounding_mode = validated_data.get("tax_rounding_mode")
        if not rounding_mode:
            if isinstance(self.context.get("auth"), Device):
                # Safety fallback to avoid differences in tax reporting
                brand = self.context.get("auth").software_brand or ""
                if "pretixPOS" in brand or "pretixKIOSK" in brand:
                    rounding_mode = "line"
        if not rounding_mode:
            rounding_mode = self.context["event"].settings.tax_rounding
        changed = apply_rounding(
            rounding_mode,
            ia,
            self.context["event"].currency,
            [*pos_map.values(), *fees]
        )
        for line in changed:
            if isinstance(line, OrderPosition):
                line.save(update_fields=[
                    "price", "price_includes_rounding_correction", "tax_value", "tax_value_includes_rounding_correction"
                ])
            elif isinstance(line, OrderFee):
                line.save(update_fields=[
                    "value", "value_includes_rounding_correction", "tax_value", "tax_value_includes_rounding_correction"
                ])

        for i, pos_data in enumerate(positions_data):
            pos = pos_data['__instance']
            if 'tax_value' in pos_data and pos_data['tax_value'] != pos.tax_value:
                raise ValidationError(f'Tax value {pos_data["tax_value"]} in position {pos.positionid} does not match backend computation of {pos.tax_value}.')
            if 'price_includes_rounding_correction' in pos_data and pos_data['price_includes_rounding_correction'] != pos.price_includes_rounding_correction:
                raise ValidationError(
                    f'Price rounding {pos_data["price_includes_rounding_correction"]} in position {pos.positionid} does not '
                    f'match backend computation of {pos.price_includes_rounding_correction}.'
                )
            if ('tax_value_includes_rounding_correction' in pos_data and
                    pos_data['tax_value_includes_rounding_correction'] != pos.tax_value_includes_rounding_correction):
                raise ValidationError(
                    f'Tax rounding {pos_data["tax_value_includes_rounding_correction"]} in position {pos.positionid} does not '
                    f'match backend computation of {pos.tax_value_includes_rounding_correction}.'
                )

        for i, fee_data in enumerate(fees_data):
            if '__instance' not in fee_data:  # split fee not supported for this, validated in OrderFeeCreateSerializer
                continue
            fee = fee_data['__instance']
            if 'tax_value' in fee_data and fee_data['tax_value'] != fee.tax_value:
                raise ValidationError(f'Tax value {fee_data["tax_value"]} in fee does not match backend computation of {fee.tax_value}.')
            if 'value_includes_rounding_correction' in fee_data and fee_data['value_includes_rounding_correction'] != fee.value_includes_rounding_correction:
                raise ValidationError(
                    f'Price rounding {fee_data["value_includes_rounding_correction"]} in fee does not '
                    f'match backend computation of {fee.value_includes_rounding_correction}.'
                )
            if ('tax_value_includes_rounding_correction' in fee_data and
                    fee_data['tax_value_includes_rounding_correction'] != fee.tax_value_includes_rounding_correction):
                raise ValidationError(
                    f'Tax rounding {fee_data["tax_value_includes_rounding_correction"]} in fee does not '
                    f'match backend computation of {fee.tax_value_includes_rounding_correction}.'
                )

        order.total = sum([c.price for c in pos_map.values()]) + sum([f.value for f in fees])

        if expected_total is not None and expected_total != order.total:
            raise ValidationError({
                'total': [f'Order total of {expected_total} does not match backend computation of {order.total}.']
            })

        if simulate:
            order.fees = fees
            order.positions = pos_map.values()
            order.payments = []
            order.refunds = []
            return order  # ignore payments
        else:
            order.save(update_fields=['total'])

        if order.total == Decimal('0.00') and validated_data.get('status') == Order.STATUS_PAID and not payment_provider:
            payment_provider = 'free'

        if order.total != Decimal('0.00') and order.event.currency == "XXX":
            raise ValidationError('Paid products not supported without a valid currency.')

        for gift_card_secret in gift_card_secrets:
            try:
                if order.status != Order.STATUS_PAID:
                    gift_card_payment_provider = GiftCardPayment(event=order.event)

                    gc = order.event.organizer.accepted_gift_cards.get(
                        secret=gift_card_secret
                    )

                    payment = order.payments.create(
                        amount=min(order.pending_sum, gc.value),
                        provider=gift_card_payment_provider.identifier,
                        info_data={
                            'gift_card': gc.pk,
                            'gift_card_secret': gc.secret,
                            'retry': True
                        },
                        state=OrderPayment.PAYMENT_STATE_CREATED
                    )
                    gift_card_payment_provider.execute_payment(request=None, payment=payment, is_early_special_case=True)

                    if order.pending_sum <= Decimal('0.00'):
                        order.status = Order.STATUS_PAID

            except PaymentException:
                pass

            except GiftCard.DoesNotExist as e:
                payment = order.payments.create(
                    amount=order.pending_sum,
                    provider=GiftCardPayment.identifier,
                    info_data={
                        'gift_card_secret': gift_card_secret,
                    },
                    state=OrderPayment.PAYMENT_STATE_CREATED
                )
                payment.fail(info={**payment.info_data, 'error': str(e)},
                             send_mail=False)

        if order.total == Decimal('0.00') and validated_data.get('status') != Order.STATUS_PAID and not validated_data.get('require_approval'):
            order.status = Order.STATUS_PAID
            order.save()
            order.payments.create(
                amount=order.total, provider='free', state=OrderPayment.PAYMENT_STATE_CONFIRMED,
                payment_date=now()
            )
        elif payment_provider == "free" and order.total != Decimal('0.00'):
            raise ValidationError('You cannot use the "free" payment provider for non-free orders.')
        elif validated_data.get('status') == Order.STATUS_PAID:
            if not payment_provider:
                raise ValidationError('You cannot create a paid order without a payment provider.')
            if validated_data.get('require_approval'):
                raise ValidationError('You cannot create a paid order that requires approval.')
            order.payments.create(
                amount=order.total,
                provider=payment_provider,
                info=payment_info,
                payment_date=payment_date,
                state=OrderPayment.PAYMENT_STATE_CONFIRMED
            )
        elif payment_provider:
            order.payments.create(
                amount=order.total,
                provider=payment_provider,
                info=payment_info,
                state=OrderPayment.PAYMENT_STATE_CREATED
            )

        order.create_transactions(is_new=True, fees=fees, positions=pos_map.values())
        return order


class LinePositionField(serializers.IntegerField):
    """
    Internally, the position field is stored starting at 0, but for the API, starting at 1 makes it
    more consistent with other models
    """

    def to_representation(self, value):
        return super().to_representation(value) + 1

    def to_internal_value(self, data):
        return super().to_internal_value(data) - 1


class InlineInvoiceLineSerializer(I18nAwareModelSerializer):
    position = LinePositionField(read_only=True)
    event_date_from = serializers.DateTimeField(read_only=True, source="period_start")
    event_date_to = serializers.DateTimeField(read_only=True, source="period_end")
    tax_rate = CompatDecimalField(max_digits=7, decimal_places=4)

    class Meta:
        model = InvoiceLine
        fields = ('position', 'description', 'item', 'variation', 'subevent', 'attendee_name', 'event_date_from',
                  'event_date_to', 'period_start', 'period_end', 'gross_value', 'tax_value', 'tax_rate', 'tax_code',
                  'tax_name', 'fee_type', 'fee_internal_type', 'event_location')


class InvoiceSerializer(I18nAwareModelSerializer):
    event = SlugRelatedField(slug_field='slug', read_only=True)
    order = serializers.SlugRelatedField(slug_field='code', read_only=True)
    refers = serializers.SlugRelatedField(slug_field='full_invoice_no', read_only=True)
    lines = InlineInvoiceLineSerializer(many=True)
    invoice_to_country = CountryField()
    invoice_from_country = CountryField()

    class Meta:
        model = Invoice
        fields = ('event', 'order', 'number', 'is_cancellation', 'invoice_from', 'invoice_from_name', 'invoice_from_zipcode',
                  'invoice_from_city', 'invoice_from_state', 'invoice_from_country', 'invoice_from_tax_id', 'invoice_from_vat_id',
                  'invoice_to', 'invoice_to_is_business', 'invoice_to_company', 'invoice_to_name', 'invoice_to_street',
                  'invoice_to_zipcode', 'invoice_to_city', 'invoice_to_state', 'invoice_to_country', 'invoice_to_vat_id',
                  'invoice_to_beneficiary', 'invoice_to_transmission_info', 'custom_field', 'date', 'refers', 'locale',
                  'introductory_text', 'additional_text', 'payment_provider_text', 'payment_provider_stamp',
                  'footer_text', 'lines', 'foreign_currency_display', 'foreign_currency_rate',
                  'foreign_currency_rate_date', 'internal_reference', 'transmission_type', 'transmission_provider',
                  'transmission_status', 'transmission_date')


class OrderPaymentCreateSerializer(I18nAwareModelSerializer):
    provider = serializers.CharField(required=True, allow_null=False, allow_blank=False)
    info = CompatibleJSONField(required=False)

    class Meta:
        model = OrderPayment
        fields = ('state', 'amount', 'payment_date', 'provider', 'info')

    def validate_provider(self, value):
        if value == "giftcard":
            raise serializers.ValidationError("Cannot create giftcard payment")
        return value

    def create(self, validated_data):
        payment = OrderPayment(order=self.context['order'], **validated_data)
        payment.save()
        return payment


class OrderRefundCreateSerializer(I18nAwareModelSerializer):
    payment = serializers.IntegerField(required=False, allow_null=True)
    provider = serializers.CharField(required=True, allow_null=False, allow_blank=False)
    info = CompatibleJSONField(required=False)

    class Meta:
        model = OrderRefund
        fields = ('state', 'source', 'amount', 'payment', 'execution_date', 'provider', 'info', 'comment')

    def validate_provider(self, value):
        if value == "giftcard":
            raise serializers.ValidationError("Cannot create giftcard payment")

        return value

    def create(self, validated_data):
        pid = validated_data.pop('payment', None)
        if pid:
            try:
                p = self.context['order'].payments.get(local_id=pid)
            except OrderPayment.DoesNotExist:
                raise ValidationError('Unknown payment ID.')
        else:
            p = None

        order = OrderRefund(order=self.context['order'], payment=p, **validated_data)
        order.save()
        return order


class RevokedTicketSecretSerializer(I18nAwareModelSerializer):

    class Meta:
        model = RevokedTicketSecret
        fields = ('id', 'secret', 'created')


class BlockedTicketSecretSerializer(I18nAwareModelSerializer):

    class Meta:
        model = BlockedTicketSecret
        fields = ('id', 'secret', 'updated', 'blocked')


class TransactionSerializer(I18nAwareModelSerializer):
    order = serializers.SlugRelatedField(slug_field="code", read_only=True)
    tax_rate = CompatDecimalField(max_digits=7, decimal_places=4)

    class Meta:
        model = Transaction
        fields = (
            "id", "order", "created", "datetime", "positionid", "count", "item", "variation",
            "subevent", "price", "tax_rate", "tax_rule", "tax_code", "tax_value", "fee_type",
            "internal_type"
        )


class OrganizerTransactionSerializer(TransactionSerializer):
    event = serializers.SlugRelatedField(source="order.event", slug_field="slug", read_only=True)

    class Meta:
        model = Transaction
        fields = TransactionSerializer.Meta.fields + ("event",)
