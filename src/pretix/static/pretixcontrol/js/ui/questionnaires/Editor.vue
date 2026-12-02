<script setup lang="ts">
import QuestionnaireElement from './QuestionnaireElement.vue';
import * as api from './api';
import {Datafield, Questionnaire} from './model';
import {SYSTEM_DATAFIELDS, fromJsonScript} from './helper';
import { gettext } from './gettextstub';
import {computed, inject, nextTick, onMounted, onUnmounted, provide, ref} from 'vue';
import { SlickList, SlickItem } from 'vue-slicksort';
import { ProgressBar } from "./ProgressBar";
import {localize_string} from "@/pretix/static/pretixbase/js/i18n";
import DjangoDialog from "./DjangoDialog.vue";
import NativeDialog from "./NativeDialog.vue";
import QuestionnaireEditForm from "./QuestionnaireEditForm.vue";
import ErrorMessageElement from "./ErrorMessageElement.vue";

const grouped_items = inject('pretix:env:event:grouped_items')
const all_items = inject('pretix:env:event:items')

type QuestionnaireMaybeUnsaved = Omit<Questionnaire, 'id'> & { _new_id?: number, id?: number, _open?: boolean, _err_mes?: any, _loading?: boolean };
const order_questionnaires = ref<QuestionnaireMaybeUnsaved[]>();
const position_questionnaires = ref<QuestionnaireMaybeUnsaved[]>();
const order_datafields = ref<Datafield[]>([]);
const position_datafields = ref<Datafield[]>([]);
const event_settings = ref({});
const dlgOrderContactSettings = ref<DjangoDialog>();
const dlgNameSchemeSettings = ref<DjangoDialog>();

provide('pretix:env:event:settings', event_settings)
provide('pretix:dialogs:nameschemesettings', dlgNameSchemeSettings)

const dlgCreateQuestionnaire = ref();
const new_questionnaire = ref<QuestionnaireMaybeUnsaved>();

let lastDataRefresh = 0
async function refreshQuestionnaireList () {
	const all_questionnaires: QuestionnaireMaybeUnsaved[] = await api.getQuestionnaires();

	order_questionnaires.value = all_questionnaires.filter(q => q.type.startsWith('order_'))
	position_questionnaires.value = all_questionnaires.filter(q => q.type.startsWith('position_'))
	lastDataRefresh = Date.now()
}
async function refreshDatafieldList () {
	order_datafields.value = await api.getDatafields('order')
	position_datafields.value = (await api.getDatafields('position')).concat(Object.values(SYSTEM_DATAFIELDS))
	console.log('datafield list refreshed')
}
async function refreshEventSettings () {
	event_settings.value = await api.getEventSettings()
}
await refreshQuestionnaireList();
refreshDatafieldList();
refreshEventSettings();

function updateObjectsInArray(existingArray, updateArray) {
  if (!(existingArray instanceof Array)) existingArray = []
  existingArray = existingArray.slice(0, updateArray.length)
  for(let i = 0; i < existingArray.length; i++)
    Object.assign(existingArray[i], updateArray[i])
  existingArray.push(...updateArray.slice(existingArray.length))
  return existingArray
}
function saveQuestionnaire(questionnaire) {
	let result;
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
		return d;
	}, err => {
		questionnaire._err_mes = err
		questionnaire._loading = false
		return err;
	})
	return result;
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
async function createQuestionnaireFromDialog() {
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
	using pb = ProgressBar.show('saving questionnaires')
	let promises = [];
	let i = 0;
	for (const questionnaire of order_questionnaires.value) {
		const new_position = i++
		if (questionnaire.position != new_position) {
			questionnaire.position = new_position
			promises.push(saveQuestionnaire(questionnaire))
		}
	}
	i = 0;
	for (const questionnaire of position_questionnaires.value) {
		const new_position = i++
		if (questionnaire.position != new_position) {
			questionnaire.position = new_position
			promises.push(saveQuestionnaire(questionnaire))
		}
	}
	await Promise.all(promises)
}

function windowFocused() {
	if (Date.now() - lastDataRefresh > 30000) {
		if (document.querySelector("dialog[open]")) {
			// TODO this should not be skipped completely but handled in a more robust way
			// currently dialogs are very flaky if the whole questionnaires list gets replaced underneath
			// them (they will stay open, but saving them will cause weird problems i don't fully understand yet)
			console.log('skipping refresh because a dialog is open')
			return
		}
		console.log('refreshing to avoid overwriting with older data on edit')
		refreshQuestionnaireList()
	}
}
onMounted(() => window.addEventListener('focus', windowFocused))
onUnmounted(() => window.removeEventListener('focus', windowFocused))

const selected_product = ref("")
const selected_product_details = computed(() => selected_product.value ? all_items.value[selected_product.value] : null)
const preview_mode = ref(false)
</script>

<template>
	<div class="questionnaires-editor panel panel-default" v-if="!preview_mode">
		<div class="panel-heading">
			<h2 class="panel-title">
        <strong>{{ gettext('Contact information') }}</strong> <em>{{ gettext('(once per order)') }}</em>
			</h2>
		</div>
		<div class="questionnaires-list settings-reference-list panel-body">
			<div class="settings-reference editor-row">
				<div class="editor-preview-area">
					{{ gettext('Email and phone number') }}
				</div>
				<div class="editor-action-area">
					<a @click="dlgOrderContactSettings.open(fromJsonScript('ordercontact_settings_url') + '?notify_parent=true')" class="btn btn-default">
						<span class="fa fa-wrench"></span>
					</a>
				</div>
			</div>
		</div>
		<div class="questionnaires-list panel-body">
			<SlickList axis="y" v-model:list="order_questionnaires" useDragHandle helperClass="drag-helper" appendTo="#orderQuestionnaireListParent" id="orderQuestionnaireListParent" @update:list="saveData()">
				<SlickItem v-for="(questionnaire, index) in order_questionnaires" :key="questionnaire.id || questionnaire._new_id" :index="index">
					<QuestionnaireElement
						:questionnaire="questionnaire"
						:datafields="order_datafields"
						:grouped_items="null"
						:selected_product="null"
						:preview_mode="false"
						@update="saveQuestionnaire(questionnaire)"
						@invalidate:datafields="refreshDatafieldList()"
						@invalidate:questionnaires="refreshQuestionnaireList()"/>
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

	<div class="questionnaires-editor panel panel-default" v-if="!preview_mode">
		<div class="panel-heading">
			<h2 class="panel-title">
        <strong>{{ gettext('Invoice information') }}
        <template v-if="!(event_settings.invoice_address_required || event_settings.invoice_name_required)">({{ gettext('optional')}})</template>
        </strong> <em>{{ gettext('(once per order)') }}</em>
			</h2>
		</div>

		<div class="questionnaires-list settings-reference-list panel-body">
			<div class="settings-reference editor-row" v-if="localize_string(event_settings.invoice_address_explanation_text || '')">
				<div class="editor-preview-area">
          {{ localize_string(event_settings.invoice_address_explanation_text || '') }}
				</div>
			</div>
			<div class="settings-reference editor-row">
				<div class="editor-preview-area">
					{{ gettext('Name and invoice address') }}
				</div>
				<div class="editor-action-area">
          <div class="btn-group">
            <button class="btn btn-default dropdown-toggle" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
              <span class="fa fa-wrench"></span>
            </button>
            <ul class="dropdown-menu dropdown-menu-right">
              <li><a :href="fromJsonScript('invoicing_settings_url') + '#tab-0-1-open'">{{ gettext('Configure invoice address form') }}</a></li>
              <li><a href="javascript:" @click="dlgNameSchemeSettings.open(fromJsonScript('namescheme_settings_url') + '?notify_parent=true')">{{ gettext('Configure name format') }}</a></li>
            </ul>
          </div>
				</div>
			</div>
		</div>
	</div>

	<div :class="`questionnaires-editor panel panel-default ${selected_product ? 'product-selected':''} ${preview_mode ? 'preview-mode':''}`">
		<div class="panel-heading" v-if="preview_mode">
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
        <button class="btn btn-default" @click="preview_mode = true" :disabled="!selected_product"> {{ gettext('Preview') }}</button>
      </div>
    </template>
		<div class="questionnaires-list panel-body" v-if="preview_mode && selected_product">
			<QuestionnaireElement v-for="(questionnaire, index) in position_questionnaires.filter(q => q.items.indexOf(selected_product as any) !== -1)"
				:questionnaire="questionnaire"
				:datafields="position_datafields"
				:grouped_items="grouped_items"
				:selected_product="selected_product"
				:preview_mode="true"
				@update="saveQuestionnaire(questionnaire)"
				@invalidate:datafields="refreshDatafieldList()"
				@invalidate:questionnaires="refreshQuestionnaireList()"/>
		</div>

		<div class="questionnaires-list panel-body" v-else>
			<SlickList axis="y" v-model:list="position_questionnaires" useDragHandle appendTo="#questionnaireListParent" id="questionnaireListParent" @update:list="saveData()">
				<SlickItem v-for="(questionnaire, index) in position_questionnaires" :key="questionnaire.id || questionnaire._new_id" :index="index">
					<QuestionnaireElement
						:questionnaire="questionnaire"
						:datafields="position_datafields"
						:grouped_items="grouped_items"
						:selected_product="selected_product"
						:preview_mode="false"
						@update="saveQuestionnaire(questionnaire)"
						@invalidate:datafields="refreshDatafieldList()"
						@invalidate:questionnaires="refreshQuestionnaireList()"/>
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

  <NativeDialog ref="dlgCreateQuestionnaire" class="modal-card questionnaire-edit-modal"
                :title="gettext('Create questionnaire')">
    <ErrorMessageElement :err_mes="new_questionnaire?._err_mes"/>
    <QuestionnaireEditForm :questionnaire="new_questionnaire" :grouped_items="new_questionnaire.type.startsWith('position_') ? grouped_items : null" />

    <p class="modal-card-confirm modal-card-confirm-spread">
      <button @click.prevent="createQuestionnaireFromDialog()" class="btn btn-primary btn-lg" :disabled="new_questionnaire?._loading">
        <span class="fa fa-check" v-if="!new_questionnaire?._loading"></span>
        <span class="fa fa-cog fa-spin" v-if="new_questionnaire?._loading"></span>
        {{ gettext('Create') }}
      </button>
      <button @click="dlgCreateQuestionnaire.close()" class="btn btn-default btn-lg"><span class="fa fa-trash"></span> {{ gettext('Cancel') }}</button>
    </p>
  </NativeDialog>

  <DjangoDialog ref="dlgOrderContactSettings" max-width="992px"></DjangoDialog>
  <DjangoDialog ref="dlgNameSchemeSettings" @confirm="refreshEventSettings()" max-width="992px"></DjangoDialog>
</template>
