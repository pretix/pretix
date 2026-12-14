<script setup lang="ts">
import '@/pretix/static/pretixbase/js/gettextstub'
import { GroupedItems, Questionnaire, SalesChannel } from './model'
import { inject, Ref, useId } from 'vue'
import { QUESTIONNAIRE_TYPE, QUESTIONNAIRE_TYPE_LABEL, setListState } from './helper'
import SalesChannelIcon from './SalesChannelIcon.vue'
import { localize_string } from '@/pretix/static/pretixbase/js/i18n'
import * as api from "@/pretix/static/pretixcontrol/js/ui/questionnaires/api";

const { gettext } = globalThis

const sales_channels: Ref<SalesChannel[]> = inject('pretix:env:organizer:sales_channels')

const id = useId()
const readOnly = api.getReadOnlyMode()

defineProps<{
	questionnaire: Questionnaire,
	grouped_items: GroupedItems,
}>()

</script>

<template>
  <!-- TODO(questionnaires) -->
  <!-- eslint-disable vue/no-mutating-props -->
  <div class="form-group">
    <label class="col-md-3 control-label">
      {{ gettext('Internal name') }}
    </label>
    <div class="col-md-9">
      <input v-model="questionnaire.internal_name" type="text" class="form-control" required="required" />
    </div>
  </div>
  <div class="form-group">
    <label class="col-md-3 control-label">
      {{ gettext('When to ask') }}
    </label>
    <div class="col-md-9">
      <select v-model="questionnaire.type" class="form-control">
        <template v-for="(label, type) in QUESTIONNAIRE_TYPE_LABEL">
          <option v-if="QUESTIONNAIRE_TYPE[type][0] == questionnaire.type[0]" :value="QUESTIONNAIRE_TYPE[type]">{{ label }}</option>
        </template>
      </select>
    </div>
  </div>
  <div v-if="questionnaire.type === 'order_purchase' || questionnaire.type === 'position_purchase'" class="form-group">
    <label class="col-md-3 control-label">
      {{ gettext('Sales channels') }}
    </label>
    <div class="col-md-9">
      <div class="checkbox">
        <label>
          <input v-model="questionnaire.all_sales_channels" type="checkbox"> {{ gettext('All sales channels') }}
        </label>
      </div>
      <div v-for="channel in sales_channels" class="checkbox">
        <label>
          <input
            type="checkbox" :checked="questionnaire.all_sales_channels || questionnaire.limit_sales_channels.indexOf(channel.identifier) !== -1"
            :disabled="questionnaire.all_sales_channels"
            @change="e => setListState(questionnaire.limit_sales_channels, (e.target as HTMLInputElement).checked, channel.identifier)"
          >
          <SalesChannelIcon :salesChannel="channel" />
          {{ localize_string(channel.label) }}
        </label>
      </div>
    </div>
  </div>
  <div v-if="grouped_items" class="form-group">
    <label class="col-md-3 control-label">
      {{ gettext('Visible on products') }}
    </label>
    <div class="col-md-9">
      <div v-for="[category, items] in grouped_items">
        <div class="item-category-header">{{ category.internal_name || localize_string(category.name) }}</div>
        <div v-for="item in items" class="checkbox">
          <label :for="id + '_' + item.id">
            <input :id="id + '_' + item.id" type="checkbox" :checked="questionnaire.items.indexOf(item.id) !== -1" @change="e => setListState(questionnaire.items, (e.target as HTMLInputElement).checked, item.id)"> {{ item.internal_name || localize_string(item.name) }}
          </label>
        </div>
      </div>
    </div>
  </div>
</template>
