<script setup lang="ts">
import QuestionnaireElement from './QuestionnaireElement.vue'
import * as api from './api'
import { Datafield, Questionnaire } from './model'
import { SYSTEM_DATAFIELDS } from './helper'
import '@/pretix/static/pretixbase/js/gettextstub'
import { computed, inject, onMounted, onUnmounted, provide, ref } from 'vue'
import { SlickList, SlickItem } from 'vue-slicksort'
import { ProgressBar } from './ProgressBar'
import { localize_string } from '@/pretix/static/pretixbase/js/i18n'
import DjangoDialog from './DjangoDialog.vue'
import NativeDialog from './NativeDialog.vue'
import QuestionnaireEditForm from './QuestionnaireEditForm.vue'
import ErrorMessageElement from './ErrorMessageElement.vue'
import InvoiceAddressPreview from './InvoiceAddressPreview.vue'
import EmailAndPhoneNumberPreview
	from './EmailAndPhoneNumberPreview.vue'

const { gettext } = globalThis

const grouped_items = inject('pretix:env:event:grouped_items')
const all_items = inject('pretix:env:event:items')

type QuestionnaireMaybeUnsaved = Omit<Questionnaire, 'id'> & { _new_id?: number, id?: number, _open?: boolean, _err_mes?: any, _loading?: boolean }
const order_questionnaires = ref<QuestionnaireMaybeUnsaved[]>()
const position_questionnaires = ref<QuestionnaireMaybeUnsaved[]>()
const order_datafields = ref<Datafield[]>([])
const position_datafields = ref<Datafield[]>([])
const event_settings = ref({})
const dlgSettings = ref<DjangoDialog>()

provide('pretix:env:event:settings', event_settings)
provide('pretix:dialogs:eventsettings', dlgSettings)

const dlgCreateQuestionnaire = ref()
const new_questionnaire = ref<QuestionnaireMaybeUnsaved>()

let lastActionTimestamp = 0

function updateQuestionnairesKeepingUnsavedRows (newQuestionnaires: Questionnaire[], oldQuestionnaires: QuestionnaireMaybeUnsaved[] | undefined) {
	if (!oldQuestionnaires) return newQuestionnaires
	return newQuestionnaires.map(newQuestionnaire => {
		const oldQuesionnaire = oldQuestionnaires.find(q => q.id === newQuestionnaire.id)
		if (oldQuesionnaire) {
			const unsavedRows = oldQuesionnaire.rows.filter(row => row._newly_added).filter(row => !newQuestionnaire.rows.find(x => row.datafield == x.datafield))
			newQuestionnaire.rows = [...newQuestionnaire.rows, ...unsavedRows]
		}
		return newQuestionnaire
	})
}

async function refreshQuestionnaireList () {
	const all_questionnaires: Questionnaire[] = await api.getQuestionnaires()
	console.log('questionnaire list refreshed')
	order_questionnaires.value = updateQuestionnairesKeepingUnsavedRows(
		all_questionnaires.filter(q => q.type.startsWith('order_')),
		order_questionnaires.value)
	position_questionnaires.value = updateQuestionnairesKeepingUnsavedRows(
		all_questionnaires.filter(q => q.type.startsWith('position_')),
		position_questionnaires.value)

	lastActionTimestamp = Date.now()
}
async function refreshDatafieldList () {
	order_datafields.value = await api.getDatafields('order')
	position_datafields.value = (await api.getDatafields('position')).concat(Object.values(SYSTEM_DATAFIELDS))
	console.log('datafield list refreshed')
	lastActionTimestamp = Date.now()
}
async function refreshEventSettings () {
	event_settings.value = await api.getEventSettings()
	lastActionTimestamp = Date.now()
}
await refreshQuestionnaireList()
refreshDatafieldList()
refreshEventSettings()

function updateObjectsInArray (existingArray, updateArray) {
	if (!(existingArray instanceof Array)) existingArray = []
	existingArray = existingArray.slice(0, updateArray.length)
	for (let i = 0; i < existingArray.length; i++)
		Object.assign(existingArray[i], updateArray[i])
	existingArray.push(...updateArray.slice(existingArray.length))
	return existingArray
}
function saveQuestionnaire (questionnaire) {
	let result
	questionnaire._loading = true
	if (questionnaire.id) {
		result = api.updateQuestionnaire(questionnaire.id, questionnaire)
	} else {
		result = api.createQuestionnaire(questionnaire)
	}
	result = result.then(d => {
		questionnaire.id = d.id
		questionnaire.rows = updateObjectsInArray(questionnaire.rows, d.rows)
		questionnaire._err_mes = null
		questionnaire._loading = false
		return d
	}, err => {
		questionnaire._err_mes = err
		questionnaire._loading = false
		return err
	})
	lastActionTimestamp = Date.now()
	return result
}
function addPositionQuestionnaire () {
	new_questionnaire.value = {
		all_sales_channels: true, rows: [], limit_sales_channels: [], position: position_questionnaires.value.length,
		items: [], internal_name: '', type: 'position_purchase', compat_personalization: false,
		_new_id: Date.now(), _open: true,
	}
	dlgCreateQuestionnaire.value.show()
}
function addOrderQuestionnaire () {
	new_questionnaire.value = {
		all_sales_channels: true, rows: [], limit_sales_channels: [], position: order_questionnaires.value.length,
		items: [], internal_name: '', type: 'order_purchase', compat_personalization: false,
		_new_id: Date.now(), _open: true,
	}
	dlgCreateQuestionnaire.value.show()
}
async function createQuestionnaireFromDialog () {
	await saveQuestionnaire(new_questionnaire.value)
	console.log('saveQuestionnaire done', new_questionnaire.value._err_mes)
	if (new_questionnaire.value._err_mes) {
		return
	}
	if (new_questionnaire.value.type.startsWith('position_')) {
		position_questionnaires.value.push(new_questionnaire.value)
	} else {
		order_questionnaires.value.push(new_questionnaire.value)
	}
	dlgCreateQuestionnaire.value.close()
	new_questionnaire.value = null
}
async function saveData () {
	using _pb = ProgressBar.show('saving questionnaires') // TODO(questionnaires): `using` is not baseline, only preview support in current safari
	let promises = []
	let i = 0
	for (const questionnaire of order_questionnaires.value) {
		const new_position = i++
		if (questionnaire.position != new_position) {
			questionnaire.position = new_position
			promises.push(saveQuestionnaire(questionnaire))
		}
	}
	i = 0
	for (const questionnaire of position_questionnaires.value) {
		const new_position = i++
		if (questionnaire.position != new_position) {
			questionnaire.position = new_position
			promises.push(saveQuestionnaire(questionnaire))
		}
	}
	await Promise.all(promises)
}

function windowFocused () {
	if (Date.now() - lastActionTimestamp > 180000) {
		if (document.querySelector('dialog[open]')) {
			// TODO this should not be skipped completely but handled in a more robust way
			// currently dialogs are very flaky if the whole questionnaires list gets replaced underneath
			// them (they will stay open, but saving them will cause weird problems i don't fully understand yet)
			console.log('skipping refresh because a dialog is open')
			return
		}
		console.log('refreshing to avoid overwriting with older data on edit')
		refreshQuestionnaireList()
		refreshDatafieldList()
		refreshEventSettings()
	}
}
onMounted(() => window.addEventListener('focus', windowFocused))
onUnmounted(() => window.removeEventListener('focus', windowFocused))

const selected_product = ref('')
const selected_product_details = computed(() => selected_product.value ? all_items.value[selected_product.value] : null)
const preview_mode = ref(false)
</script>

<template>
  <div v-if="!preview_mode" class="questionnaires-editor panel panel-default">
    <div class="panel-heading">
      <h2 class="panel-title">
        <strong>{{ gettext('Contact information') }}</strong> <em>{{ gettext('(once per order)') }}</em>
      </h2>
    </div>
    <div class="questionnaires-list panel-body">
      <EmailAndPhoneNumberPreview />
      <InvoiceAddressPreview v-if="!event_settings.invoice_address_asked" />
    </div>
    <div class="questionnaires-list panel-body">
      <SlickList id="orderQuestionnaireListParent" v-model:list="order_questionnaires" axis="y" useDragHandle helperClass="drag-helper" appendTo="#orderQuestionnaireListParent" @update:list="saveData()">
        <SlickItem v-for="(questionnaire, index) in order_questionnaires" :key="questionnaire.id || questionnaire._new_id" :index="index">
          <QuestionnaireElement
            :questionnaire="questionnaire"
            :datafields="order_datafields"
            :grouped_items="null"
            :selected_product="null"
            :preview_mode="false"
            @update="saveQuestionnaire(questionnaire)"
            @invalidate:datafields="refreshDatafieldList()"
            @invalidate:questionnaires="refreshQuestionnaireList()"
          />
        </SlickItem>
      </SlickList>
      <div class="editor-action-row form-horizontal">
        <div class="form-group">
          <div class="col-md-9 col-md-push-3">
            <button class="btn btn-default" @click="addOrderQuestionnaire()"><i class="fa fa-plus"></i> {{ gettext('New questionnaire') }}</button>
          </div>
        </div>
      </div>
    </div>
  </div>

  <div v-if="event_settings.invoice_address_asked && !preview_mode" class="questionnaires-editor panel panel-default">
    <div class="panel-heading">
      <h2 class="panel-title">
        <strong>{{ gettext('Invoice information') }}
          <template v-if="!(event_settings.invoice_address_required || event_settings.invoice_name_required)">({{ gettext('optional') }})</template>
        </strong> <em>{{ gettext('(once per order)') }}</em>
      </h2>
    </div>
    <div class="questionnaires-list panel-body">
      <InvoiceAddressPreview />
    </div>
  </div>

  <div :class="`questionnaires-editor panel panel-default ${selected_product ? 'product-selected':''} ${preview_mode ? 'preview-mode':''}`">
    <div v-if="preview_mode" class="panel-heading">
      <h2 class="panel-title">
        <button class="btn btn-default" @click="preview_mode = false"><span class="fa fa-chevron-left"></span> {{ gettext('Back') }}</button>
        {{ gettext('Preview of questionnaires for product:') }}
        <em>{{ selected_product_details?.internal_name || localize_string(selected_product_details?.name) }}</em>
      </h2>
    </div>
    <template v-else>
      <div class="panel-heading">
        <h2 class="panel-title">
          <strong>{{ gettext('Attendee data') }}</strong> <em>{{ gettext('(once per ticket)') }}</em>
        </h2>
      </div>
      <div class="panel-subhead">
        {{ gettext('Manage questionnaires for product:') }}
        <select v-model="selected_product" class="form-control">
          <option value="">(all)</option>
          <optgroup v-for="[category, items] in grouped_items" :label="category.internal_name || localize_string(category.name)">
            <option v-for="item in items" :value="item.id">
              {{ item.internal_name || localize_string(item.name) }}
            </option>
          </optgroup>
        </select>
        &nbsp;
        <button class="btn btn-default" :disabled="!selected_product" @click="preview_mode = true"> {{ gettext('Preview') }}</button>
      </div>
    </template>
    <div v-if="preview_mode && selected_product" class="questionnaires-list panel-body">
      <QuestionnaireElement
        v-for="questionnaire in position_questionnaires.filter(q => q.items.indexOf(selected_product as any) !== -1)"
        :questionnaire="questionnaire"
        :datafields="position_datafields"
        :grouped_items="grouped_items"
        :selected_product="selected_product"
        :preview_mode="true"
        @update="saveQuestionnaire(questionnaire)"
        @invalidate:datafields="refreshDatafieldList()"
        @invalidate:questionnaires="refreshQuestionnaireList()"
      />
    </div>

    <div v-else class="questionnaires-list panel-body">
      <SlickList id="questionnaireListParent" v-model:list="position_questionnaires" axis="y" useDragHandle appendTo="#questionnaireListParent" @update:list="saveData()">
        <SlickItem v-for="(questionnaire, index) in position_questionnaires" :key="questionnaire.id || questionnaire._new_id" :index="index">
          <QuestionnaireElement
            :questionnaire="questionnaire"
            :datafields="position_datafields"
            :grouped_items="grouped_items"
            :selected_product="selected_product"
            :preview_mode="false"
            @update="saveQuestionnaire(questionnaire)"
            @invalidate:datafields="refreshDatafieldList()"
            @invalidate:questionnaires="refreshQuestionnaireList()"
          />
        </SlickItem>
      </SlickList>
      <div v-if="!preview_mode" class="editor-action-row form-horizontal">
        <div class="form-group">
          <div class="col-md-9 col-md-push-3">
            <button class="btn btn-default" @click="addPositionQuestionnaire()"><i class="fa fa-plus"></i> {{ gettext('New questionnaire') }}</button>
          </div>
        </div>
      </div>
    </div>
  </div>

  <NativeDialog
    ref="dlgCreateQuestionnaire" class="modal-card questionnaire-edit-modal" :title="gettext('Create questionnaire')"
    @submit.prevent="createQuestionnaireFromDialog()"
  >
    <ErrorMessageElement :err_mes="new_questionnaire?._err_mes" />
    <QuestionnaireEditForm :questionnaire="new_questionnaire" :grouped_items="new_questionnaire.type.startsWith('position_') ? grouped_items : null" />

    <p class="modal-card-confirm modal-card-confirm-spread">
      <button class="btn btn-primary btn-lg" :disabled="new_questionnaire?._loading" type="submit">
        <span v-if="!new_questionnaire?._loading" class="fa fa-check"></span>
        <span v-if="new_questionnaire?._loading" class="fa fa-cog fa-spin"></span>
        {{ gettext('Create') }}
      </button>
      <button class="btn btn-default btn-lg" @click="dlgCreateQuestionnaire.close()"><span class="fa fa-trash"></span> {{ gettext('Cancel') }}</button>
    </p>
  </NativeDialog>

  <DjangoDialog ref="dlgSettings" maxWidth="992px" @confirm="refreshEventSettings()"></DjangoDialog>
</template>
