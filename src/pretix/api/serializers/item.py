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
import copy
import logging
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
import os.path
from decimal import Decimal
from itertools import zip_longest

import rest_framework
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import QuerySet
from django.utils.functional import cached_property, lazy
from django.utils.translation import gettext_lazy as _
from i18nfield.rest_framework import I18nField
from i18nfield.strings import LazyI18nString
from rest_framework import serializers
from rest_framework.exceptions import ValidationError as DrfValidationError
from rest_framework.serializers import as_serializer_error

from pretix.api.compat import MergeField
from pretix.api.serializers import (
    CompatDecimalField, SalesChannelMigrationMixin,
)
from pretix.api.serializers.event import MetaDataField
from pretix.api.serializers.fields import (
    PrimaryKeyScopedRelatedField, UploadedFileField,
    WritableSerializerMethodField,
)
from pretix.api.serializers.i18n import I18nAwareModelSerializer
from pretix.base.forms.questions import REQUIRED_NAME_PARTS
from pretix.base.models import (
    Item, ItemAddOn, ItemBundle, ItemCategory, ItemMetaValue, ItemProgramTime,
    ItemVariation, ItemVariationMetaValue, Question, QuestionAnswer,
    QuestionOption, Quota, SalesChannel,
)
from pretix.base.models.items import Questionnaire, QuestionnaireRow
from pretix.base.settings import (
    PERSON_NAME_SALUTATIONS, PERSON_NAME_SCHEMES, PERSON_NAME_TITLE_GROUPS,
)
from pretix.base.templatetags.rich_text import rich_text
from pretix.helpers.i18n import i18n_localized_from_gettext
from pretix.helpers.models import is_prefetched

logger = logging.getLogger(__name__)


class InlineItemVariationSerializer(SalesChannelMigrationMixin, I18nAwareModelSerializer):
    price = serializers.DecimalField(read_only=True, decimal_places=2, max_digits=13,
                                     coerce_to_string=True)
    meta_data = MetaDataField(required=False, source='*')
    limit_sales_channels = serializers.SlugRelatedField(
        slug_field="identifier",
        queryset=SalesChannel.objects.none(),
        required=False,
        allow_empty=True,
        many=True,
    )

    class Meta:
        model = ItemVariation
        fields = ('id', 'value', 'active', 'description',
                  'position', 'default_price', 'price', 'original_price', 'free_price_suggestion', 'require_approval',
                  'require_membership', 'require_membership_types', 'require_membership_hidden',
                  'checkin_attention', 'checkin_text',
                  'available_from', 'available_from_mode', 'available_until', 'available_until_mode',
                  'all_sales_channels', 'limit_sales_channels', 'hide_without_voucher', 'meta_data')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['require_membership_types'].queryset = lazy(lambda: self.context['event'].organizer.membership_types.all(), QuerySet)
        self.fields['limit_sales_channels'].child_relation.queryset = (
            self.context['event'].organizer.sales_channels.all() if 'event' in self.context else SalesChannel.objects.none()
        )

    def validate_meta_data(self, value):
        for key in value['meta_data'].keys():
            if key not in self.parent.parent.item_meta_properties:
                raise ValidationError(_('Item meta data property \'{name}\' does not exist.').format(name=key))
        return value


class ItemVariationSerializer(SalesChannelMigrationMixin, I18nAwareModelSerializer):
    price = serializers.DecimalField(read_only=True, decimal_places=2, max_digits=13,
                                     coerce_to_string=True)
    meta_data = MetaDataField(required=False, source='*')
    limit_sales_channels = serializers.SlugRelatedField(
        slug_field="identifier",
        queryset=SalesChannel.objects.none(),
        required=False,
        allow_empty=True,
        many=True,
    )

    class Meta:
        model = ItemVariation
        fields = ('id', 'value', 'active', 'description',
                  'position', 'default_price', 'price', 'original_price', 'free_price_suggestion', 'require_approval',
                  'require_membership', 'require_membership_types', 'require_membership_hidden',
                  'checkin_attention', 'checkin_text',
                  'available_from', 'available_from_mode', 'available_until', 'available_until_mode',
                  'all_sales_channels', 'limit_sales_channels', 'hide_without_voucher', 'meta_data')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['require_membership_types'].queryset = self.context['event'].organizer.membership_types.all()
        self.fields['limit_sales_channels'].child_relation.queryset = self.context['event'].organizer.sales_channels.all()

    @transaction.atomic
    def create(self, validated_data):
        meta_data = validated_data.pop('meta_data', None)
        require_membership_types = validated_data.pop('require_membership_types', [])
        limit_sales_channels = validated_data.pop('limit_sales_channels', [])
        variation = ItemVariation.objects.create(**validated_data)

        if require_membership_types:
            variation.require_membership_types.add(*require_membership_types)

        if limit_sales_channels:
            variation.limit_sales_channels.add(*limit_sales_channels)

        # Meta data
        if meta_data is not None:
            for key, value in meta_data.items():
                ItemVariationMetaValue.objects.create(
                    property=self.item_meta_properties.get(key),
                    value=value,
                    variation=variation
                )
        return variation

    @cached_property
    def item_meta_properties(self):
        return {
            p.name: p for p in self.context['request'].event.item_meta_properties.all()
        }

    def validate_meta_data(self, value):
        for key in value['meta_data'].keys():
            if key not in self.item_meta_properties:
                raise ValidationError(_('Item meta data property \'{name}\' does not exist.').format(name=key))
        return value

    def update(self, instance, validated_data):
        meta_data = validated_data.pop('meta_data', None)
        variation = super().update(instance, validated_data)

        # Meta data
        if meta_data is not None:
            current = {mv.property: mv for mv in variation.meta_values.select_related('property')}
            for key, value in meta_data.items():
                prop = self.item_meta_properties.get(key)
                if prop in current:
                    current[prop].value = value
                    current[prop].save()
                else:
                    variation.meta_values.create(
                        property=self.item_meta_properties.get(key),
                        value=value
                    )

            for prop, current_object in current.items():
                if prop.name not in meta_data:
                    current_object.delete()

        return variation


class InlineItemBundleSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemBundle
        fields = ('bundled_item', 'bundled_variation', 'count',
                  'designated_price')


class InlineItemAddOnSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemAddOn
        fields = ('addon_category', 'min_count', 'max_count',
                  'position', 'price_included', 'multi_allowed')


class InlineItemProgramTimeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemProgramTime
        fields = ('start', 'end', 'location')


class ItemBundleSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemBundle
        fields = ('id', 'bundled_item', 'bundled_variation', 'count',
                  'designated_price')

    def validate(self, data):
        data = super().validate(data)
        event = self.context['event']

        full_data = self.to_internal_value(self.to_representation(self.instance)) if self.instance else {}
        full_data.update(data)

        ItemBundle.clean_itemvar(event, full_data.get('bundled_item'), full_data.get('bundled_variation'))

        item = self.context['item']
        if item == full_data.get('bundled_item'):
            raise ValidationError(_("The bundled item must not be the same item as the bundling one."))
        if full_data.get('bundled_item'):
            if full_data['bundled_item'].bundles.exists():
                raise ValidationError(_("The bundled item must not have bundles on its own."))

        return data


class ItemProgramTimeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemProgramTime
        fields = ('id', 'start', 'end', 'location')

    def validate(self, data):
        data = super().validate(data)

        full_data = self.to_internal_value(self.to_representation(self.instance)) if self.instance else {}
        full_data.update(data)

        start = full_data.get('start')
        if not start:
            raise ValidationError(_("The program start must not be empty."))

        end = full_data.get('end')
        if not end:
            raise ValidationError(_("The program end must not be empty."))

        if start > end:
            raise ValidationError(_("The program end must not be before the program start."))

        event = self.context['event']
        if event.has_subevents:
            raise ValidationError({
                _("You cannot use program times on an event series.")
            })

        return data


class ItemAddOnSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemAddOn
        fields = ('id', 'addon_category', 'min_count', 'max_count',
                  'position', 'price_included', 'multi_allowed')

    def validate(self, data):
        data = super().validate(data)

        full_data = self.to_internal_value(self.to_representation(self.instance)) if self.instance else {}
        full_data.update(data)
        ItemAddOn.clean_max_min_count(full_data.get('max_count'), full_data.get('min_count'))

        return data

    def validate_min_count(self, value):
        ItemAddOn.clean_min_count(value)
        return value

    def validate_max_count(self, value):
        ItemAddOn.clean_max_count(value)
        return value

    def validate_addon_category(self, value):
        ItemAddOn.clean_categories(self.context['event'], self.context['item'], self.instance, value)
        return value


class ItemTaxRateField(CompatDecimalField):
    def to_representation(self, i):
        if i.tax_rule:
            return super().to_representation(Decimal(i.tax_rule.rate))
        else:
            return str(Decimal('0.00'))


class ItemSerializer(SalesChannelMigrationMixin, I18nAwareModelSerializer):
    addons = InlineItemAddOnSerializer(many=True, required=False)
    bundles = InlineItemBundleSerializer(many=True, required=False)
    variations = InlineItemVariationSerializer(many=True, required=False)
    program_times = InlineItemProgramTimeSerializer(many=True, required=False)
    tax_rate = ItemTaxRateField(source='*', read_only=True, max_digits=7, decimal_places=4)
    meta_data = MetaDataField(required=False, source='*')
    personalized = WritableSerializerMethodField(required=False)
    questionnaires = PrimaryKeyScopedRelatedField(many=True, allow_null=True, required=False,
                                                  queryset=lambda event, **kw: event.questionnaires.filter(type__startswith='position_'))
    picture = UploadedFileField(required=False, allow_null=True, allowed_types=(
        'image/png', 'image/jpeg', 'image/gif'
    ), max_size=settings.FILE_UPLOAD_MAX_SIZE_IMAGE)
    limit_sales_channels = serializers.SlugRelatedField(
        slug_field="identifier",
        queryset=SalesChannel.objects.none(),
        required=False,
        allow_empty=True,
        many=True,
    )

    class Meta:
        model = Item
        fields = ('id', 'category', 'name', 'internal_name', 'active', 'all_sales_channels', 'limit_sales_channels',
                  'description', 'default_price', 'free_price', 'free_price_suggestion', 'tax_rate', 'tax_rule', 'admission',
                  'personalized', 'position', 'picture',
                  'available_from', 'available_from_mode', 'available_until', 'available_until_mode',
                  'require_voucher', 'hide_without_voucher', 'allow_cancel', 'require_bundling',
                  'min_per_order', 'max_per_order', 'checkin_attention', 'checkin_text', 'has_variations', 'variations',
                  'addons', 'bundles', 'program_times', 'original_price', 'require_approval', 'generate_tickets',
                  'show_quota_left', 'hidden_if_available', 'hidden_if_item_available', 'hidden_if_item_available_mode', 'allow_waitinglist',
                  'issue_giftcard', 'meta_data',
                  'require_membership', 'require_membership_types', 'require_membership_hidden', 'grant_membership_type',
                  'grant_membership_duration_like_event', 'grant_membership_duration_days',
                  'grant_membership_duration_months', 'validity_mode', 'validity_fixed_from', 'validity_fixed_until',
                  'validity_dynamic_duration_minutes', 'validity_dynamic_duration_hours', 'validity_dynamic_duration_days',
                  'validity_dynamic_duration_months', 'validity_dynamic_start_choice', 'validity_dynamic_start_choice_day_limit',
                  'media_policy', 'media_type', 'questionnaires')
        read_only_fields = ('has_variations',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['default_price'].allow_null = False
        self.fields['default_price'].required = True
        if not self.read_only:
            self.fields['require_membership_types'].queryset = self.context['event'].organizer.membership_types.all()
            self.fields['grant_membership_type'].queryset = self.context['event'].organizer.membership_types.all()
            self.fields['limit_sales_channels'].child_relation.queryset = self.context['event'].organizer.sales_channels.all()
            self.fields['hidden_if_available'].queryset = self.context['event'].quotas.all()
            self.fields['hidden_if_item_available'].queryset = self.context['event'].items.all()
            self.fields['variations'].child.fields['limit_sales_channels'].child_relation.queryset = self.context['event'].organizer.sales_channels.all()

    def get_personalized(self, item):
        if is_prefetched(item.questionnaires):
            if all(hasattr(q, 'has_attendee_data') for q in item.questionnaires.all()):
                return any(q.has_attendee_data for q in item.questionnaires.all())

        return QuestionnaireRow.objects.filter(questionnaire__items=item, system_datafield__in=('@attendee_name_parts', '@attendee_email')).exists()

    def put_personalized(self, item, new_value):
        if item and new_value != self.get_personalized(item):
            raise ValidationError({'personalized': 'Deprecated field "personalized" can not be updated.'})
        if new_value and not item:
            try:
                return {'questionnaires': [self._get_or_create_compat_personalization_questionnaire()]}
            except Questionnaire.DoesNotExist:
                raise ValidationError({'personalized': 'To create new products with personalized=True, a questionnaire named "Attendee data" must exist.'})
        return {}

    def _get_or_create_compat_personalization_questionnaire(self):
        event = self.context['request'].event
        try:
            return event.questionnaires.get(type=Questionnaire.QuestionnaireType.POSITION_PURCHASE, compat_personalization=True)
        except Questionnaire.DoesNotExist:
            q = event.questionnaires.create(internal_name=str(_('Attendee data')), type=Questionnaire.QuestionnaireType.POSITION_PURCHASE,
                                            position=0, compat_personalization=True)
            system_datafields_asked = {df: (label, helptext, required) for df, label, helptext, required in QuestionnaireRow.objects.filter(
                questionnaire__event=event, system_datafield__isnull=False, questionnaire__type=Questionnaire.QuestionnaireType.POSITION_PURCHASE
            ).values_list('system_datafield', 'label', 'help_text', 'required')}
            for i, (df, (label, helptext, required)) in enumerate(system_datafields_asked.items()):
                q.rows.create(label=label, help_text=helptext, required=required, system_datafield=df, position=i)
            return q

    def validate(self, data):
        data = super().validate(data)
        if self.instance and ('addons' in data or 'variations' in data or 'bundles' in data or 'program_times' in data):
            raise ValidationError(_('Updating add-ons, bundles, program times or variations via PATCH/PUT is not '
                                    'supported. Please use the dedicated nested endpoint.'))

        Item.clean_per_order(data.get('min_per_order'), data.get('max_per_order'))
        Item.clean_available(data.get('available_from'), data.get('available_until'))
        Item.clean_media_settings(self.context['event'], data.get('media_policy'), data.get('media_type'), data.get('issue_giftcard'))

        if data.get('issue_giftcard'):
            if data.get('tax_rule') and data.get('tax_rule').rate > 0:
                raise ValidationError(
                    _("Gift card products should not be associated with non-zero tax rates since sales tax will be "
                      "applied when the gift card is redeemed.")
                )
            if data.get('admission'):
                raise ValidationError(_(
                    "Gift card products should not be admission products at the same time."
                ))

        if data.get('free_price_suggestion') and data.get('free_price_suggestion') < data.get('default_price'):
            raise ValidationError(_(
                "Your price suggestion cannot be less than the default price. "
            ))

        return data

    def validate_category(self, value):
        Item.clean_category(value, self.context['event'])
        return value

    def validate_tax_rule(self, value):
        Item.clean_tax_rule(value, self.context['event'])
        return value

    def validate_bundles(self, value):
        if not self.instance:
            for b_data in value:
                ItemBundle.clean_count(b_data.get('count', 1))
                ItemBundle.clean_itemvar(self.context['event'], b_data.get('bundled_item'), b_data.get('bundled_variation'))
        return value

    def validate_addons(self, value):
        if not self.instance:
            for addon_data in value:
                ItemAddOn.clean_categories(self.context['event'], None, self.instance, addon_data['addon_category'])
                ItemAddOn.clean_min_count(addon_data.get('min_count', 0))
                ItemAddOn.clean_max_count(addon_data.get('max_count', 1))
                ItemAddOn.clean_max_min_count(addon_data.get('max_count', 1), addon_data.get('min_count', 0))
        return value

    def validate_program_times(self, value):
        if not self.instance:
            for program_time_data in value:
                ItemProgramTime.clean_start_end(self, start=program_time_data.get('start', None),
                                                end=program_time_data.get('end', None))
        return value

    @cached_property
    def item_meta_properties(self):
        return {
            p.name: p for p in self.context['request'].event.item_meta_properties.all()
        }

    def validate_meta_data(self, value):
        for key in value['meta_data'].keys():
            if key not in self.item_meta_properties:
                raise ValidationError(_('Item meta data property \'{name}\' does not exist.').format(name=key))
        return value

    @transaction.atomic
    def create(self, validated_data):
        variations_data = validated_data.pop('variations') if 'variations' in validated_data else {}
        addons_data = validated_data.pop('addons') if 'addons' in validated_data else {}
        bundles_data = validated_data.pop('bundles') if 'bundles' in validated_data else {}
        program_times_data = validated_data.pop('program_times') if 'program_times' in validated_data else {}
        meta_data = validated_data.pop('meta_data', None)
        picture = validated_data.pop('picture', None)
        require_membership_types = validated_data.pop('require_membership_types', [])
        limit_sales_channels = validated_data.pop('limit_sales_channels', [])
        questionnaires = validated_data.pop('questionnaires', [])
        item = Item.objects.create(**validated_data)
        if limit_sales_channels and not validated_data.get('all_sales_channels'):
            item.limit_sales_channels.add(*limit_sales_channels)
        item.questionnaires.add(*questionnaires)
        if picture:
            item.picture.save(os.path.basename(picture.name), picture)
        if require_membership_types:
            item.require_membership_types.add(*require_membership_types)

        for variation_data in variations_data:
            require_membership_types = variation_data.pop('require_membership_types', [])
            limit_sales_channels = variation_data.pop('limit_sales_channels', [])
            var_meta_data = variation_data.pop('meta_data', {})
            v = ItemVariation.objects.create(item=item, **variation_data)
            if require_membership_types:
                v.require_membership_types.add(*require_membership_types)
            if limit_sales_channels:
                v.limit_sales_channels.add(*limit_sales_channels)

            if var_meta_data is not None:
                for key, value in var_meta_data.items():
                    ItemVariationMetaValue.objects.create(
                        property=self.item_meta_properties.get(key),
                        value=value,
                        variation=v
                    )

        for addon_data in addons_data:
            ItemAddOn.objects.create(base_item=item, **addon_data)
        for bundle_data in bundles_data:
            ItemBundle.objects.create(base_item=item, **bundle_data)
        for program_time_data in program_times_data:
            ItemProgramTime.objects.create(item=item, **program_time_data)

        # Meta data
        if meta_data is not None:
            for key, value in meta_data.items():
                ItemMetaValue.objects.create(
                    property=self.item_meta_properties.get(key),
                    value=value,
                    item=item
                )

        return item

    def update(self, instance, validated_data):
        meta_data = validated_data.pop('meta_data', None)
        picture = validated_data.pop('picture', None)
        item = super().update(instance, validated_data)
        if picture:
            item.picture.save(os.path.basename(picture.name), picture)

        # Meta data
        if meta_data is not None:
            current = {mv.property: mv for mv in item.meta_values.select_related('property')}
            for key, value in meta_data.items():
                prop = self.item_meta_properties.get(key)
                if prop in current:
                    current[prop].value = value
                    current[prop].save()
                else:
                    item.meta_values.create(
                        property=self.item_meta_properties.get(key),
                        value=value
                    )

            for prop, current_object in current.items():
                if prop.name not in meta_data:
                    current_object.delete()

        return item


class ItemCategorySerializer(I18nAwareModelSerializer):

    class Meta:
        model = ItemCategory
        fields = (
            'id', 'name', 'internal_name', 'description', 'position',
            'is_addon', 'cross_selling_mode',
            'cross_selling_condition', 'cross_selling_match_products'
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cross_selling_match_products'].child_relation.queryset = self.context['event'].items.all()

    def validate(self, data):
        data = super().validate(data)

        full_data = self.to_internal_value(self.to_representation(self.instance)) if self.instance else {}
        full_data.update(data)

        if full_data.get('is_addon') and full_data.get('cross_selling_mode'):
            raise ValidationError('is_addon and cross_selling_mode are mutually exclusive')

        return data


class QuestionOptionSerializer(I18nAwareModelSerializer):
    identifier = serializers.CharField(allow_null=True)

    class Meta:
        model = QuestionOption
        fields = ('id', 'identifier', 'answer', 'position')

    def validate_identifier(self, value):
        QuestionOption.clean_identifier(self.context['event'], value, self.instance)
        return value


class InlineQuestionOptionSerializer(I18nAwareModelSerializer):
    identifier = serializers.CharField(allow_null=True)

    class Meta:
        model = QuestionOption
        fields = ('id', 'identifier', 'answer', 'position')


class DatafieldRelatedField(serializers.SlugRelatedField):
    default_error_messages = {
        'invalid_choice': _('"{input}" is not a valid choice.'),
        'incorrect_type': 'Incorrect type. Expected string or null, received {data_type}.',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(slug_field='identifier', **kwargs)

    def get_queryset(self):
        return self.context['event'].questions.all()

    def to_representation(self, qc):
        if not qc:
            return None
        elif qc.system_datafield:
            return qc.system_datafield
        elif qc.user_datafield_id:
            return qc.user_datafield.identifier
        else:
            return None

    def to_internal_value(self, data):
        if data is None:
            return {'user_datafield': None, 'system_datafield': None}
        elif type(data) is str and data.startswith('@'):
            if data not in QuestionnaireRow.SystemDatafield.values:
                self.fail("invalid_choice", input=data)
            return {'user_datafield': None, 'system_datafield': data}
        elif type(data) is str:
            return {'user_datafield': super().to_internal_value(data), 'system_datafield': None}
        else:
            self.fail('incorrect_type', data_type=type(data).__name__)

    def use_pk_only_optimization(self):
        return self.source == '*'


class LegacyDependencyValueField(serializers.CharField):

    def to_representation(self, obj):
        return obj[0] if obj else None


class QuestionFormSerializer(I18nAwareModelSerializer):
    datafield = DatafieldRelatedField(allow_null=True, source='*')
    question = I18nField(source='label', allow_null=True)
    type = serializers.CharField(source='user_datafield.type', allow_null=True, default=Question.FieldType.STRING)
    identifier = serializers.SerializerMethodField(read_only=True)
    show_during_checkin = serializers.BooleanField(source='user_datafield.show_during_checkin', allow_null=True, default=False)

    print_on_invoice = serializers.BooleanField(source='user_datafield.print_on_invoice', allow_null=True, default=False)
    valid_number_min = serializers.IntegerField(source='user_datafield.valid_number_min', allow_null=True)
    valid_number_max = serializers.IntegerField(source='user_datafield.valid_number_max', allow_null=True)
    valid_date_min = serializers.DateField(source='user_datafield.valid_date_min', allow_null=True)
    valid_date_max = serializers.DateField(source='user_datafield.valid_date_max', allow_null=True)
    valid_datetime_min = serializers.DateTimeField(source='user_datafield.valid_datetime_min', allow_null=True)
    valid_datetime_max = serializers.DateTimeField(source='user_datafield.valid_datetime_max', allow_null=True)
    valid_string_length_max = serializers.IntegerField(source='user_datafield.valid_string_length_max', allow_null=True)
    valid_string_length_min = serializers.IntegerField(source='user_datafield.valid_string_length_min', allow_null=True)
    valid_file_portrait = serializers.BooleanField(source='user_datafield.valid_file_portrait', allow_null=True)

    dependency_question = DatafieldRelatedField(allow_null=True, required=False)
    items = serializers.PrimaryKeyRelatedField(source='questionnaire.items', many=True, queryset=Item.objects.none(), allow_null=True, required=False)
    questionnaire_id = serializers.IntegerField(source='questionnaire.id', read_only=True)

    options = InlineQuestionOptionSerializer(source='user_datafield.options', many=True, required=False, default=[])

    class Meta:
        model = QuestionnaireRow
        fields = ('datafield', 'label', 'type', 'required', 'help_text', 'items', 'options', 'position',
                  'show_during_checkin', 'identifier', 'dependency_question', 'dependency_values',
                  'print_on_invoice', 'valid_number_min',
                  'valid_number_max', 'valid_date_min', 'valid_date_max', 'valid_datetime_min', 'valid_datetime_max',
                  'valid_string_length_max', 'valid_string_length_min', 'valid_file_portrait', 'questionnaire_id')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['items'].child_relation.queryset = self.context['event'].items.all() if 'event' in self.context else Item.objects.none()

    def get_attribute(self, instance):
        if isinstance(instance, QuestionAnswer):
            position = instance.cartposition if instance.cartposition_id else instance.orderposition
            qcs = list(QuestionnaireRow.objects.filter(user_datafield_id=instance.question_id, questionnaire__items__in=[position.item_id]))
            return next((qc for qc in qcs
                         if qc.questionnaire.type == self.context.get('preferred_questionnaire_type', Questionnaire.QuestionnaireType.POSITION_PURCHASE)),
                        qcs[0])

        return super().get_attribute(instance)

    def cook_dependency_question_id(self, qc):
        if qc.dependency_question:
            return qc.dependency_question.cooked_id
        else:
            return None

    def get_identifier(self, qc):
        return qc.user_datafield.identifier if qc.user_datafield else qc.system_datafield

    @property
    def data(self):
        results = super().data
        mangled_results = []
        pos_offset = 0
        for row in results:
            row['position'] += pos_offset
            if row['identifier'] == '@attendee_name_parts' and self.context.get('expand_attendee_name'):
                settings = self.context['event'].settings
                for k, v, w, *__ in PERSON_NAME_SCHEMES.get(settings.name_scheme)['fields']:
                    part = dict(row)
                    part["identifier"] += ":" + k
                    part["question"] = i18n_localized_from_gettext(v, settings.locales)
                    if k == "title" and settings.name_scheme_titles:
                        part["type"] = Question.FieldType.CHOICE
                        part["options"] = [{"id": idx + 1, "identifier": k, "answer": i18n_localized_from_gettext(k, settings.locales), "position": idx + 1}
                                           for idx, k in enumerate(PERSON_NAME_TITLE_GROUPS.get(settings.name_scheme_titles)[1])]
                    elif k == "salutation":
                        part["type"] = Question.FieldType.CHOICE
                        part["options"] = [{"id": idx + 1, "identifier": k, "answer": i18n_localized_from_gettext(v, settings.locales), "position": idx + 1}
                                           for idx, (k, v) in enumerate(PERSON_NAME_SALUTATIONS)]
                    part["id"] = QuestionnaireRow.cook_id_from_parts(row['questionnaire_id'], None, part["identifier"])
                    part["required"] = part["required"] and k in REQUIRED_NAME_PARTS
                    mangled_results.append(part)
                    pos_offset += 1
                    row["position"] += 1
            else:
                if row['identifier'] == '@country':
                    row['type'] = Question.FieldType.COUNTRYCODE
                mangled_results.append(row)
        return mangled_results


class DatafieldSerializer(I18nAwareModelSerializer):
    options = InlineQuestionOptionSerializer(many=True, required=False)
    identifier = serializers.CharField(allow_null=True)

    class Meta:
        model = Question
        fields = ('id', 'internal_name', 'identifier', 'type',
                  'show_during_checkin',
                  'print_on_invoice', 'print_on_invoice_label', 'valid_number_min',
                  'valid_number_max', 'valid_date_min', 'valid_date_max', 'valid_datetime_min', 'valid_datetime_max',
                  'valid_string_length_max', 'valid_string_length_min', 'valid_file_portrait',
                  'options')

    def validate_identifier(self, value):
        Question._clean_identifier(self.context['event'], value, self.instance)
        return value

    def validate_type(self, value):
        if self.instance:
            self.instance.clean_type_change(self.instance.type, value)
        return value

    def validate(self, data):
        data = super().validate(data)
        if self.instance and 'options' in data:
            raise ValidationError(_('Updating options via PATCH/PUT is not supported. Please use the dedicated'
                                    ' nested endpoint.'))

        full_data = self.to_internal_value(self.to_representation(self.instance)) if self.instance else {}
        full_data.update(data)

        if full_data.get('show_during_checkin') and full_data.get('type') in Question.SHOW_DURING_CHECKIN_UNSUPPORTED:
            raise ValidationError(_('This type of question cannot be shown during check-in.'))

        return data

    def validate_options(self, value):
        if not self.instance:
            known = []
            for opt_data in value:
                if opt_data.get('identifier'):
                    QuestionOption.clean_identifier(self.context['event'], opt_data.get('identifier'), self.instance,
                                                    known)
                    known.append(opt_data.get('identifier'))
        return value

    @transaction.atomic
    def create(self, validated_data):
        options_data = validated_data.pop('options') if 'options' in validated_data else []

        question = Question.objects.create(**validated_data, container_type=self.context['container_type'])
        for opt_data in options_data:
            QuestionOption.objects.create(question=question, **opt_data)
        return question


class CompatQuestionSerializer(DatafieldSerializer):
    question = MergeField('referenced_by', I18nField(source='label'), mode='consensus')
    required = MergeField('referenced_by', serializers.BooleanField(), mode='consensus')
    items = MergeField('referenced_by', mode='union', inner=serializers.PrimaryKeyRelatedField(
        source='questionnaire.items', many=True, queryset=Item.objects.none(), allow_null=True, required=False))
    position = serializers.IntegerField(required=False, read_only=True, default=0)
    ask_during_checkin = MergeField('referenced_by', serializers.BooleanField(source='questionnaire.ask_during_checkin'), mode='bool_or')
    hidden = MergeField('referenced_by', serializers.BooleanField(source='questionnaire.hidden'), mode='bool_or')

    dependency_question = MergeField('referenced_by', mode='consensus', inner=serializers.IntegerField(
        source='dependency_question.user_datafield_id', required=False, default=None, allow_null=True))
    dependency_values = MergeField('referenced_by', serializers.JSONField(), mode='consensus')
    dependency_value = MergeField('referenced_by', LegacyDependencyValueField(source='dependency_values'), mode='consensus')
    help_text = MergeField('referenced_by', I18nField(), mode='consensus')

    class Meta:
        model = Question
        fields = (
            'id', 'question', 'type', 'required', 'items', 'options', 'position',
            'ask_during_checkin', 'show_during_checkin', 'identifier', 'dependency_question', 'dependency_values',
            'hidden', 'dependency_value', 'print_on_invoice', 'help_text', 'valid_number_min',
            'valid_number_max', 'valid_date_min', 'valid_date_max', 'valid_datetime_min', 'valid_datetime_max',
            'valid_string_length_max', 'valid_string_length_min', 'valid_file_portrait',
        )

    def __init__(self, *args, **kwargs):
        self.fields['items'].inner_field.child_relation.queryset = kwargs['context']['event'].items.all()
        super().__init__(*args, **kwargs)


class POSCompatQuestionSerializer(QuestionFormSerializer):
    id = serializers.IntegerField(source='cooked_id', read_only=True)
    question = I18nField(source='label', allow_null=True)
    type = serializers.CharField(source='user_datafield.type', allow_null=True, default=Question.FieldType.STRING)
    identifier = serializers.SerializerMethodField(read_only=True)
    show_during_checkin = serializers.BooleanField(source='user_datafield.show_during_checkin', allow_null=True, default=False)
    ask_during_checkin = serializers.BooleanField(source='questionnaire.ask_during_checkin')
    hidden = serializers.BooleanField(source='questionnaire.hidden')
    print_on_invoice = serializers.BooleanField(source='user_datafield.print_on_invoice', allow_null=True, default=False)
    valid_number_min = serializers.IntegerField(source='user_datafield.valid_number_min', allow_null=True)
    valid_number_max = serializers.IntegerField(source='user_datafield.valid_number_max', allow_null=True)
    valid_date_min = serializers.DateField(source='user_datafield.valid_date_min', allow_null=True)
    valid_date_max = serializers.DateField(source='user_datafield.valid_date_max', allow_null=True)
    valid_datetime_min = serializers.DateTimeField(source='user_datafield.valid_datetime_min', allow_null=True)
    valid_datetime_max = serializers.DateTimeField(source='user_datafield.valid_datetime_max', allow_null=True)
    valid_string_length_max = serializers.IntegerField(source='user_datafield.valid_string_length_max', allow_null=True)
    valid_string_length_min = serializers.IntegerField(source='user_datafield.valid_string_length_min', allow_null=True)
    valid_file_portrait = serializers.BooleanField(source='user_datafield.valid_file_portrait', allow_null=True, default=False)
    dependency_question = serializers.SerializerMethodField('cook_dependency_question_id', read_only=True)
    dependency_value = serializers.SerializerMethodField('empty', read_only=True)
    position = serializers.SerializerMethodField(read_only=True)
    items = serializers.PrimaryKeyRelatedField(source='questionnaire.items', many=True, queryset=Item.objects.none(), allow_null=True, required=False)
    questionnaire_id = serializers.IntegerField(source='questionnaire.id', read_only=True)

    options = InlineQuestionOptionSerializer(source='user_datafield.options', many=True, required=False, default=[])

    class Meta:
        model = QuestionnaireRow
        fields = ('id', 'question', 'type', 'required', 'items', 'options', 'position',
                  'ask_during_checkin', 'show_during_checkin', 'identifier', 'dependency_question', 'dependency_values',
                  'hidden', 'dependency_value', 'print_on_invoice', 'help_text', 'valid_number_min',
                  'valid_number_max', 'valid_date_min', 'valid_date_max', 'valid_datetime_min', 'valid_datetime_max',
                  'valid_string_length_max', 'valid_string_length_min', 'valid_file_portrait', 'questionnaire_id')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['items'].child_relation.queryset = self.context['event'].items.all() if 'event' in self.context else Item.objects.none()

    def get_attribute(self, instance):
        if isinstance(instance, QuestionAnswer):
            position = instance.cartposition if instance.cartposition_id else instance.orderposition
            qcs = list(QuestionnaireRow.objects.filter(user_datafield_id=instance.question_id, questionnaire__items__in=[position.item_id]))
            return next((qc for qc in qcs
                         if qc.questionnaire.type == self.context.get('preferred_questionnaire_type', Questionnaire.QuestionnaireType.POSITION_PURCHASE)),
                        qcs[0])

        return super().get_attribute(instance)

    def cook_dependency_question_id(self, qc):
        if qc.dependency_question:
            return qc.dependency_question.cooked_id
        else:
            return None

    def get_identifier(self, qc):
        return qc.user_datafield.identifier if qc.user_datafield else qc.system_datafield

    def empty(self, qc):
        return None

    def get_position(self, qc):
        return qc.questionnaire.position * 1000000000 + qc.position

    @staticmethod
    def mangle_results(event, results):
        mangled_results = []
        pos_offset = 0
        for row in results:
            row['position'] += pos_offset
            if row['identifier'] == '@attendee_name_parts':
                settings = event.settings
                for k, v, w, *__ in PERSON_NAME_SCHEMES.get(settings.name_scheme)['fields']:
                    part = dict(row)
                    part["identifier"] += ":" + k
                    part["question"] = i18n_localized_from_gettext(v, settings.locales)
                    if k == "title" and settings.name_scheme_titles:
                        part["type"] = Question.FieldType.CHOICE
                        part["options"] = [{"id": idx + 1, "identifier": k, "answer": i18n_localized_from_gettext(k, settings.locales), "position": idx + 1}
                                           for idx, k in enumerate(PERSON_NAME_TITLE_GROUPS.get(settings.name_scheme_titles)[1])]
                    elif k == "salutation":
                        part["type"] = Question.FieldType.CHOICE
                        part["options"] = [{"id": idx + 1, "identifier": k, "answer": i18n_localized_from_gettext(v, settings.locales), "position": idx + 1}
                                           for idx, (k, v) in enumerate(PERSON_NAME_SALUTATIONS)]
                    part["id"] = QuestionnaireRow.cook_id_from_parts(row['questionnaire_id'], None, part["identifier"])
                    part["required"] = part["required"] and k in REQUIRED_NAME_PARTS
                    mangled_results.append(part)
                    pos_offset += 1
                    row["position"] += 1
            else:
                if row['identifier'] == '@country':
                    row['type'] = Question.FieldType.COUNTRYCODE
                mangled_results.append(row)
        return mangled_results


class RenderedMarkdownField(serializers.CharField):
    def to_representation(self, value):
        return rich_text(value)


class InlineUserDatafieldSerializer(I18nAwareModelSerializer):
    options = InlineQuestionOptionSerializer(many=True, required=False)
    identifier = serializers.CharField(allow_null=True)

    class Meta:
        model = Question
        fields = ('id', 'internal_name', 'identifier', 'type',
                  'show_during_checkin',
                  'print_on_invoice', 'print_on_invoice_label', 'valid_number_min',
                  'valid_number_max', 'valid_date_min', 'valid_date_max', 'valid_datetime_min', 'valid_datetime_max',
                  'valid_string_length_max', 'valid_string_length_min', 'valid_file_portrait', 'options')


class InlineDatafieldField(serializers.Field):
    def to_representation(self, value):
        if value.user_datafield:
            return DatafieldSerializer().to_representation(instance=value.user_datafield)
        elif value.system_datafield:
            part = {
                'show_during_checkin': False,
                'print_on_invoice': False,
                'print_on_invoice_label': {},
                'valid_number_min': None,
                'valid_number_max': None,
                'valid_date_min': None,
                'valid_date_max': None,
                'valid_datetime_min': None,
                'valid_datetime_max': None,
                'valid_string_length_max': None,
                'valid_string_length_min': None,
                'valid_file_portrait': False,
                'options': []
            }
            if value.system_datafield.startswith('@attendee_name_parts:'):
                settings = self.context['event'].settings
                part["type"] = "S"
                for fieldname, label, *__ in PERSON_NAME_SCHEMES.get(settings.name_scheme)['fields']:
                    if fieldname != value.system_datafield.split(":")[1]:
                        continue
                    part["internal_name"] = str(QuestionnaireRow.SystemDatafield(value.system_datafield.split(":")[0]).label) + ": " + str(label)
                    if fieldname == "title" and settings.name_scheme_titles:
                        part["type"] = Question.FieldType.CHOICE
                        part["options"] = [
                            {"id": None, "identifier": k, "answer": i18n_localized_from_gettext(k, settings.locales),
                             "position": idx + 1} for idx, k in
                            enumerate(PERSON_NAME_TITLE_GROUPS.get(settings.name_scheme_titles)[1])
                        ]
                    elif fieldname == "salutation":
                        part["type"] = Question.FieldType.CHOICE
                        part["options"] = [
                            {"id": None, "identifier": k, "answer": i18n_localized_from_gettext(v, settings.locales),
                             "position": idx + 1} for idx, (k, v) in
                            enumerate(PERSON_NAME_SALUTATIONS)
                        ]
                return {
                    'id': None,
                    'identifier': value.system_datafield,
                    **part,
                }
            else:
                return {
                    'id': None,
                    'internal_name': str(QuestionnaireRow.SystemDatafield(value.system_datafield).label),
                    'identifier': value.system_datafield,
                    'type': QuestionnaireRow.SYSTEM_DATAFIELD_TYPES[value.system_datafield],
                    **part,
                }


class InlineQuestionnaireRowListSerializer(serializers.ListSerializer):
    def expanded_rows(self, data):
        for r in data:
            if r.system_datafield == '@attendee_name_parts':
                settings = self.context['event'].settings
                for k, v, w, *__ in PERSON_NAME_SCHEMES.get(settings.name_scheme)['fields']:
                    copied = copy.copy(r)
                    copied.system_datafield = r.system_datafield + ":" + k
                    labels = LazyI18nString.from_gettext(v).data
                    copied.label = LazyI18nString({
                        locale: r.label.localize(locale) + ": " + labels[locale] for locale in r.label.data
                    })
                    copied.required = r.required and k in REQUIRED_NAME_PARTS
                    yield copied
            else:
                yield r

    def to_representation(self, data):
        iterable = data.all() if isinstance(data, models.manager.BaseManager) else data
        if self.context.get("expand_name_fields"):
            iterable = self.expanded_rows(iterable)

        return [
            self.child.to_representation(item) for item in iterable
        ]


class InlineQuestionnaireRowSerializer(I18nAwareModelSerializer):
    datafield = DatafieldRelatedField(allow_null=True, source='*', required=True)
    dependency_datafield = DatafieldRelatedField(allow_null=True, required=False, source='dependency_question')
    rendered_help_text = RenderedMarkdownField(read_only=True, source='help_text')
    label = I18nField(allow_null=True, required=True)

    class Meta:
        model = QuestionnaireRow
        fields = ('datafield', 'required', 'label', 'help_text', 'dependency_datafield', 'dependency_values', 'rendered_help_text')
        list_serializer_class = InlineQuestionnaireRowListSerializer

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "rows.datafield" in self.context.get("expand", {}):
            self.fields["datafield"] = InlineDatafieldField(read_only=True, source='*')

    def bind(self, field_name, parent):
        # This is an ugly hack because django-rest-framework has trouble considering a child serializer
        # partial=False when the parent is partial=True since it always checks .partial on the root serializer
        # See also https://github.com/encode/django-rest-framework/issues/3847#issuecomment-200290948
        super().bind(field_name, parent)
        self.parent = None

    def validate_dependency_question(self, value):
        if value:
            if value['user_datafield']:
                if value['user_datafield'].type not in Question.TYPES_ALLOWED_AS_DEPENDENCIES:
                    raise ValidationError(_('Question dependencies can only be set to boolean or choice questions.'))
                if value['user_datafield'].event_id != self.context["event"].pk:
                    raise ValidationError('Question dependencies must be from the same event.')
        return value

    def validate(self, data):
        data = super().validate(data)
        if (data.get('system_datafield') or data.get('user_datafield')) and not data.get('label'):
            raise ValidationError({'label': ['This field is required.']})
        if data and data.get('dependency_question') and data.get('dependency_values') and data['dependency_question']['user_datafield']:
            if data['dependency_question']['user_datafield'].type == Question.TYPE_BOOLEAN:
                if any(v not in ('True', 'False') for v in data['dependency_values']):
                    raise ValidationError({'dependency_values': 'Dependency values for boolean questions must be "True" and/or "False".'})
            if data['dependency_question']['user_datafield'].type in (Question.TYPE_CHOICE, Question.TYPE_CHOICE_MULTIPLE):
                allowed_identifiers = list(data['dependency_question']['user_datafield'].options.values_list('identifier', flat=True))
                if any(v not in allowed_identifiers for v in data['dependency_values']):
                    raise ValidationError({'dependency_values': f'Dependency values must be any of {", ".join(allowed_identifiers)}.'})
        return data


class QuestionnaireSerializer(I18nAwareModelSerializer):
    items = serializers.PrimaryKeyRelatedField(many=True, queryset=Item.objects.none(), allow_null=True, required=False)
    limit_sales_channels = serializers.SlugRelatedField(
        slug_field="identifier",
        queryset=SalesChannel.objects.none(),
        required=False,
        allow_empty=True,
        many=True,
    )

    class Meta:
        model = Questionnaire
        fields = ('id', 'type', 'internal_name', 'items', 'position', 'all_sales_channels', 'limit_sales_channels', 'compat_personalization', 'rows')
        read_only_fields = ('compat_personalization', )

    def __init__(self, *args, **kwargs):
        self.fields['items'].child_relation.queryset = kwargs['context']['event'].items.all()
        self.fields['limit_sales_channels'].child_relation.queryset = kwargs['context']['event'].organizer.sales_channels.all()
        super().__init__(*args, **kwargs)
        self.fields['rows'] = InlineQuestionnaireRowSerializer(
            many=True, required=True, context=kwargs['context'], partial=False
        )

    def validate(self, data):
        data = super().validate(data)

        if self.context.get('expand_name_fields'):
            raise ValidationError("Expanding of name fields is not supported on write.")

        try:
            full_data = self.to_internal_value(self.to_representation(self.instance)) if self.instance else {}
            full_data.update(data)
        except rest_framework.exceptions.ValidationError:
            # we already have invalid state in the database, what should we do? hope it gets better after saving?
            logger.exception("Invalid state in database, ignoring some validations!")
        else:
            if full_data.get('type') == Questionnaire.QuestionnaireType.POSITION_CHECKIN:
                if any(c.get('dependency_question') for c in full_data['rows']):
                    raise ValidationError('Dependencies are not supported during check-in.')
                if any(c.get('user_datafield') and c.get('user_datafield').type in Question.ASK_DURING_CHECKIN_UNSUPPORTED for c in full_data['rows']):
                    raise ValidationError('This type of question cannot be asked during check-in.')
                if any(not c.get('user_datafield') and not c.get('system_datafield') for c in full_data['rows']):
                    raise ValidationError('Text blocks cannot be used in check-in questionnaires.')

            if (not full_data.get('type').startswith('position_')
                    and any(c['system_datafield'] for c in full_data['rows'])):
                raise ValidationError('System data fields are only supported on order positions.')

            country_dependent_system_fields = ['@zipcode', '@state', '@street', '@city']
            system_fields = set(c['system_datafield'] for c in full_data['rows'])
            if any(x in system_fields for x in country_dependent_system_fields) and '@country' not in system_fields:
                raise ValidationError(
                    _('The system data fields "street", "zip code", "city", and "state" can only be used in combination with the "country" field.')
                )

            required_system_fields = set(c['system_datafield'] for c in full_data['rows'] if c.get('required', False))
            if any(x in required_system_fields for x in country_dependent_system_fields) and '@country' not in required_system_fields:
                raise ValidationError(
                    _('The system data fields "street", "zip code", "city", or "state", can only be required if the "country" field is also required.')
                )

        return data

    @transaction.atomic
    def create(self, validated_data):
        rows_data = validated_data.pop('rows') if 'rows' in validated_data else []
        questionnaire = super().create(validated_data)
        self.set_rows(questionnaire, rows_data)
        try:
            Questionnaire.check_constraints(questionnaire.event)
        except ValidationError as e:
            raise DrfValidationError(as_serializer_error(e))
        return questionnaire

    @transaction.atomic
    def update(self, instance, validated_data):
        rows_data = validated_data.pop('rows', None)
        questionnaire = super().update(instance, validated_data)
        try:
            if rows_data is not None:
                self.set_rows(questionnaire, rows_data)
            Questionnaire.check_constraints(questionnaire.event)
        except ValidationError as e:
            raise DrfValidationError(as_serializer_error(e))
        return questionnaire

    def set_rows(self, questionnaire, new_data):
        result = {}
        child_serializer = self.fields['rows'].child
        existing_rows = questionnaire.rows.all()

        def q(qc):
            return qc['user_datafield'] or qc['system_datafield']
        for i, d in enumerate(new_data):
            d['questionnaire'] = questionnaire
            d['position'] = i + 1
            d.setdefault('required', False)
            d.setdefault('help_text', None)
            d.setdefault('dependency_question', None)
            d.setdefault('dependency_values', None)
        for existing, update_data in zip_longest(existing_rows, new_data):
            if update_data:
                if update_data.get('dependency_question'):
                    try:
                        update_data['dependency_question'] = result[q(update_data['dependency_question'])]
                    except KeyError:
                        raise ValidationError(_('A question can only depend on a previous question from the same questionnaire.'))
                    if update_data['dependency_question'].datafield_type not in Question.TYPES_ALLOWED_AS_DEPENDENCIES:
                        raise ValidationError(_('A question can only depend on a boolean or choice question.'))
                if existing:
                    result[q(update_data)] = child_serializer.update(existing, update_data)
                else:
                    result[q(update_data)] = child_serializer.create(update_data)
            else:
                existing.delete()
        return result


class QuotaSerializer(I18nAwareModelSerializer):
    available = serializers.BooleanField(read_only=True)
    available_number = serializers.IntegerField(read_only=True)

    class Meta:
        model = Quota
        fields = ('id', 'name', 'size', 'items', 'variations', 'subevent', 'closed', 'close_when_sold_out',
                  'release_after_exit', 'available', 'available_number', 'ignore_for_event_availability')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'request' not in self.context or self.context['request'].GET.get('with_availability') != 'true':
            del self.fields['available']
            del self.fields['available_number']

    def validate(self, data):
        data = super().validate(data)
        event = self.context['event']

        full_data = self.to_internal_value(self.to_representation(self.instance)) if self.instance else {}
        full_data.update(data)

        Quota.clean_variations(full_data.get('items'), full_data.get('variations'))
        Quota.clean_items(event, full_data.get('items'), full_data.get('variations'))
        Quota.clean_subevent(event, full_data.get('subevent'))

        return data
