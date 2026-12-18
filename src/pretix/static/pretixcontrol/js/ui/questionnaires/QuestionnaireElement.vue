<!-- TODO(questionnaires) -->
<!-- eslint-disable vue/no-mutating-props -->
<script setup lang="ts">
import { useId, ref, computed, watch, Ref, inject } from 'vue'
import QuestionnaireRowElement from './QuestionnaireRowElement.vue'
import { setListState, TYPES_ALLOWED_AS_DEPENDENCIES } from './helper'
import '@/pretix/static/pretixbase/js/gettextstub'
import I18nInput from '@/pretix/static/pretixbase/components/i18n-input.vue'
import NativeDialog from './NativeDialog.vue'
import { SlickList, SlickItem } from 'vue-slicksort'
import { getDatafieldCreateUrl, getEventLocales } from './api'
import { saveQuestionnaire } from './actions'
import DjangoDialog from './DjangoDialog.vue'
import * as api from './api'
import QuestionnaireEditForm from './QuestionnaireEditForm.vue'
import SalesChannelIcon from './SalesChannelIcon.vue'
import { SalesChannel } from './model'
import ErrorMessageElement from './ErrorMessageElement.vue'
import { localize_string } from '@/pretix/static/pretixbase/js/i18n'

const { gettext } = globalThis

const dlgEditor = ref()
const dlgAddExisting = ref()
const dlgAddTextblock = ref()
const dlgNewDatafield = ref()

const newTextblockTitle = ref()
const newTextblockText = ref()

const locales = getEventLocales()

const id = useId()
const props = defineProps(['questionnaire', 'datafields', 'selected_product', 'grouped_items', 'preview_mode', 'err_mes'])
const emit = defineEmits(['update', 'invalidate:datafields', 'invalidate:questionnaires', 'previewInput'])
const sales_channels: Ref<SalesChannel[]> = inject('pretix:env:organizer:sales_channels')

const open = ref<boolean>(props.questionnaire._open || false)
const highlightDatafield = ref<string>(null)

const activeForSelectedProduct = computed(() => !!props.selected_product && props.questionnaire.items.indexOf(props.selected_product) !== -1)
const askedDatafields = computed(() => new Set(props.questionnaire.rows.map(row => row.datafield)))
const addressFieldIdentifiers = new Set(['@street', '@city', '@zipcode', '@state', '@country'])
const anyAddressFieldAsked = computed(() => addressFieldIdentifiers.intersection(askedDatafields.value).size > 0)
const allAddressFieldsAsked = computed(() => addressFieldIdentifiers.isSubsetOf(askedDatafields.value))
const allAddressFields = computed(() => props.datafields.filter(df => addressFieldIdentifiers.has(df.identifier)))

let nextId = 1
watch(() => props.questionnaire.rows, () => {
	nextId = 1
	for (let qc of props.questionnaire.rows) {
		if (!qc._cid) qc._cid = id + (++nextId)
	}
})

function addExistingDatafield (field, newlyAdded) {
	if (askedDatafields.value.has(field.identifier)) return
	props.questionnaire.rows.push({
		_cid: id + (++nextId),
		datafield: field.identifier,
		required: false,
		label: field.question ?? { en: field.internal_name },
		help_text: {},
		dependency_datafield: null,
		dependency_values: [],
		_newly_added: newlyAdded,
	})
}

function addExistingDatafields (...fields) {
	for (const field of fields) {
		addExistingDatafield(field, fields.length == 1)
	}
	const addedAddressField = fields.some(f => addressFieldIdentifiers.has(f.identifier))
	const hasCountry = props.questionnaire.rows.some(r => r.datafield == '@country')
	if (addedAddressField && !hasCountry) {
		addExistingDatafield(props.datafields.find(df => df.identifier == '@country'), false)
	}
	dlgAddExisting.value.close()
	emit('update')
}

function showAddTextblockDialog () {
	newTextblockTitle.value = {}
	newTextblockText.value = {}
	dlgAddTextblock.value.show()
}

function addTextblock () {
	props.questionnaire.rows.push({
		_cid: useId(),
		datafield: null,
		required: false,
		label: newTextblockTitle.value,
		help_text: newTextblockText.value,
		dependency_datafield: null,
		dependency_values: [],
	})
	dlgAddTextblock.value.close()
	emit('update')
}

function newDatafield () {
	dlgNewDatafield.value.open(getDatafieldCreateUrl(props.questionnaire.type.startsWith('order_') ? 'O' : 'P'))
}

async function onNewDatafieldCreated (data) {
	watch(
		() => props.datafields,
		(newValue, _oldValue) => {
			console.log('datafields changed watcher called')
			addExistingDatafields(newValue.find(f => f.id === data.object))
		},
		{ once: true }
	)
	emit('invalidate:datafields')
}

async function deleteQuestionnaire () {
	if (confirm('Are you sure?')) {
		try {
			await api.deleteQuestionnaire(props.questionnaire.id)
		} catch (e) {
			console.error('Failed to delete questionnaire', e)
			alert('Error while deleting questionnaire')
		}
		emit('invalidate:questionnaires')
	}
}

const readOnly = api.getReadOnlyMode()
</script>

<template>
  <!-- TODO(questionnaires) -->
  <!-- eslint-disable vue/no-mutating-props -->
  <details
    class="questionnaire-panel" :open="props.preview_mode || open || activeForSelectedProduct" :data-open="open" :data-active="activeForSelectedProduct"
  >
    <summary class="questionnaire-panel-heading">
      <div class="editor-row">
        <div class="editor-preview-area">
          <input v-if="selected_product && !preview_mode" type="checkbox" :disabled="readOnly" :checked="activeForSelectedProduct" @change="e => {setListState(props.questionnaire.items, (e.target as HTMLInputElement).checked, selected_product); emit('update')}">
          {{ props.questionnaire.internal_name }}
          <span v-if="!props.questionnaire.id" class="label label-default">{{ gettext('Unsaved') }}</span>
          <span v-if="questionnaire.compat_personalization">
            <span class="text-muted fa fa-fw fa-id-card-o" data-toggle="tooltip" :title="gettext('Default questionnaire for creating personalized items via legacy API')"></span>
          </span>
          <span v-if="questionnaire._err_mes" class="label label-warning">
            <span class="fa fa-warning"></span>
            {{ gettext('Unsaved') }}
          </span>
          <span v-if="questionnaire._loading" class="fa fa-cog fa-spin"></span>

          <span v-if="questionnaire.type === 'position_checkin'" class="pull-right">
            <span class="label label-default" data-toggle="tooltip" :title="gettext('Ask during check-in')">
              <span class="fa fa-check-square"></span>
              {{ gettext('Check-in') }}</span>
          </span>
          <span v-else-if="questionnaire.type === 'position_attendee'" class="pull-right">
            <span class="label label-default">{{ gettext('Attendee link') }}</span>
          </span>
          <span v-else-if="questionnaire.type === 'order_hidden' || questionnaire.type === 'position_hidden'" class="pull-right">
            <span class="label label-default" data-toggle="tooltip" :title="gettext('Hidden question')">
              <span class="fa fa-eye-slash"></span>
              {{ gettext('Hidden') }}
            </span>
          </span>
          <span v-else class="pull-right sales-channel-icons">
            <template v-for="sc in sales_channels">
              <SalesChannelIcon
                v-if="props.questionnaire.all_sales_channels || props.questionnaire.limit_sales_channels.indexOf(sc.identifier) !== -1"
                :salesChannel="sc" :tooltip="true"
              />
            </template>
          </span>
        </div>

        <aside class="editor-action-area">
          <div v-if="!readOnly" class="btn-group">
            <a v-if="!preview_mode" v-drag-handle class="btn btn-default drag-handle" :title="gettext('Click and drag this button to reorder.')"><i class="fa fa-arrows"></i></a>
            <button class="btn btn-default" :title="`#${questionnaire.id}`" @click="dlgEditor.show()"><i class="fa fa-wrench"></i></button>
          </div>
        </aside>
      </div>
    </summary>
    <div class="questionnaire-panel-body">
      <ErrorMessageElement :err_mes="questionnaire._err_mes" />
      <div :id="`questionListParent${props.questionnaire.id}`" class="form-horizontal">
        <SlickList v-model:list="props.questionnaire.rows" axis="y" useDragHandle helperClass="drag-helper" :appendTo="`#questionListParent${props.questionnaire.id}`" @update:list="emit('update')">
          <SlickItem v-for="(child, index) in props.questionnaire.rows" :key="child._cid" :index="index">
            <QuestionnaireRowElement
              :datafields="props.datafields"
              :question="child"
              :editable="true"
              :possible_dependencies="props.questionnaire.rows.slice(0, index).filter(row => TYPES_ALLOWED_AS_DEPENDENCIES.has(props.datafields.find(el => el.identifier === row.datafield)?.type))"
              :highlighted="highlightDatafield && child.datafield === highlightDatafield"
              :questionnaire="props.questionnaire"
              @remove-self="questionnaire.rows.splice(index, 1); emit('update')"
              @invalidate:datafields="emit('invalidate:datafields')"
              @invalidate:questionnaires="emit('invalidate:questionnaires')"
              @highlight-datafield="(field) => highlightDatafield = field"
              @preview-input="emit('previewInput')"
            />
          </SlickItem>
        </SlickList>
      </div>
      <div v-if="!readOnly" class="editor-action-row form-horizontal">
        <div class="form-group">
          <div class="col-md-9 col-md-push-3">
            <p class="btn-group" role="group">
              <button class="btn btn-default" @click="dlgAddExisting.show()"><i class="fa fa-plus"></i> {{ gettext('Question from existing data field') }}</button>
              <button class="btn btn-default" @click="newDatafield()"><i class="fa fa-plus"></i> {{ gettext('Question from new data field') }}</button>
              <template v-if="props.questionnaire.type != 'position_checkin'">
                <button class="btn btn-default" @click="showAddTextblockDialog()"><i class="fa fa-plus"></i> {{ gettext('Text') }}</button>
              </template>
            </p>
          </div>
        </div>
      </div>
    </div>
  </details>

  <Teleport to="body">
    <NativeDialog
      ref="dlgEditor" class="modal-card questionnaire-edit-modal"
      :title="gettext('Edit questionnaire')"
      @submit="saveQuestionnaire(questionnaire).then(() => { if (!questionnaire._err_mes) dlgEditor.close('ok') })"
      @close="() => {if (dlgEditor.returnValue != 'ok') { $emit('invalidate:questionnaires') }}"
    >
      <ErrorMessageElement :err_mes="questionnaire._err_mes" />
      <QuestionnaireEditForm :questionnaire="questionnaire" :grouped_items="grouped_items" />

      <p class="modal-card-confirm modal-card-confirm-spread">
        <button class="btn btn-primary btn-lg" type="submit" :disabled="!!questionnaire._loading">
          <span v-if="questionnaire._loading" class="fa fa-cog fa-spin"></span>
          <span v-else class="fa fa-check"></span>
          {{ gettext('Save and close') }}
        </button>
        <button v-if="questionnaire.id" type="button" class="btn btn-danger btn-lg" @click="deleteQuestionnaire">
          <span class="fa fa-trash"></span> {{ gettext('Delete') }}
        </button>
      </p>
    </NativeDialog>

    <NativeDialog
      ref="dlgAddExisting" class="modal-card questionnaire-add-field-modal"
      :title="gettext('Add question from existing data field')"
    >

      <h4>{{ gettext('System fields') }}</h4>
      <p v-if="!datafields.some((f) => f.identifier.startsWith('@'))" class="text-muted">
        <em>{{ gettext('No fields available.') }}</em>
      </p>
      <div v-else class="list-group">
        <template v-for="field in datafields">
          <a
            v-if="field.identifier.startsWith('@') && !addressFieldIdentifiers.has(field.identifier)"
            href="javascript:" :class="`list-group-item ${askedDatafields.has(field.identifier) ? 'exists' : ''}`"
            @click.prevent="addExistingDatafields(field)"
          >{{ localize_string(field.question) }}</a>
        </template>

        <a
          v-if="allAddressFields.length"
          href="javascript:" :class="`list-group-item ${anyAddressFieldAsked ? 'exists' : ''}`"
          @click.prevent="addExistingDatafields(...allAddressFields)"
        >{{ gettext('Attendee address') }}</a>
        <details v-if="allAddressFields.length" :open="anyAddressFieldAsked && !allAddressFieldsAsked">
          <summary class="list-group-item">{{ gettext('Individual address fields ...') }}</summary>

          <template v-for="field in datafields">
            <a
              v-if="addressFieldIdentifiers.has(field.identifier)"
              href="javascript:" :class="`list-group-item ${askedDatafields.has(field.identifier) ? 'exists' : ''}`"
              @click.prevent="addExistingDatafields(field)"
            >{{ localize_string(field.question) }}</a>
          </template>
        </details>
      </div>

      <h4>{{ gettext('User-defined data fields') }}</h4>
      <p v-if="!datafields.some((f) => !f.identifier.startsWith('@'))" class="text-muted">
        <em>{{ gettext('No fields available.') }}</em>
      </p>
      <div v-else class="list-group">
        <template v-for="field in datafields">
          <a
            v-if="!field.identifier.startsWith('@')"
            href="javascript:" :class="`list-group-item ${askedDatafields.has(field.identifier) ? 'exists' : ''}`"
            @click.prevent="addExistingDatafields(field)"
          >{{ field.internal_name }}</a>
        </template>
      </div>

      <p class="text-right">
        <button class="btn btn-default btn-lg" type="button" @click="dlgAddExisting.close()">{{ gettext('Cancel') }}</button>
      </p>
    </NativeDialog>

    <NativeDialog
      ref="dlgAddTextblock" class="modal-card"
      :title="gettext('Add text block')"
      @submit="addTextblock(); dlgAddTextblock.close();"
    >

      <div class="form-group">
        <label class="col-md-3 control-label">
          {{ gettext('Title') }}
        </label>
        <div class="col-md-9">
          <I18nInput v-model="newTextblockTitle" :multiline="false" :locales="locales" />
        </div>
      </div>
      <div class="form-group">
        <label class="col-md-3 control-label">
          {{ gettext('Text') }}
        </label>
        <div class="col-md-9">
          <I18nInput v-model="newTextblockText" :multiline="true" :locales="locales" />
        </div>
      </div>

      <p class="modal-card-confirm modal-card-confirm-spread">
        <button class="btn btn-primary btn-lg" type="submit"><span class="fa fa-check"></span> {{ gettext('Save and close') }}</button>
        <button class="btn btn-default btn-lg" type="button" @click="dlgAddTextblock.close()">{{ gettext('Cancel') }}</button>
      </p>
    </NativeDialog>

    <DjangoDialog ref="dlgNewDatafield" maxWidth="992px" @confirm="onNewDatafieldCreated"></DjangoDialog>
  </Teleport>
</template>
