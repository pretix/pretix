<script setup lang="ts">
import QuestionnaireElement from './QuestionnaireElement.vue';
import * as api from './api';
import {Datafield, Questionnaire} from './model';
import {i18n_any, sort, numericComp, groupBy, SYSTEM_DATAFIELDS, fromJsonScript} from './helper';
import { gettext } from './gettextstub';
import {computed, inject, nextTick, onMounted, onUnmounted, ref} from 'vue';
import { SlickList, SlickItem } from 'vue-slicksort';
import { ProgressBar } from "./ProgressBar";
import DjangoDialog from "./DjangoDialog.vue";

const grouped_items = inject('pretix:env:event:grouped_items')
const all_items = inject('pretix:env:event:items')

type QuestionnaireMaybeUnsaved = Omit<Questionnaire, 'id'> & { _new_id?: number, id?: number };
const order_questionnaires = ref<QuestionnaireMaybeUnsaved[]>();
const position_questionnaires = ref<QuestionnaireMaybeUnsaved[]>();
const order_datafields = ref<Datafield[]>();
const position_datafields = ref<Datafield[]>();
const dlgCustomerDataSettings = ref<DjangoDialog>();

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
await Promise.all([refreshQuestionnaireList(), refreshDatafieldList()])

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
		questionnaire.rows = d.rows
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
	position_questionnaires.value.push({
		all_sales_channels: true, rows: [], limit_sales_channels: [], position: position_questionnaires.value.length,
		items: [], internal_name: gettext('Unnamed questionnaire'), type: 'position_purchase', compat_personalization: false,
		_new_id: Date.now(),
	});
}
function addOrderQuestionnaire () {
	order_questionnaires.value.push({
		all_sales_channels: true, rows: [], limit_sales_channels: [], position: order_questionnaires.value.length,
		items: [], internal_name: gettext('Unnamed questionnaire'), type: 'order_purchase', compat_personalization: false,
		_new_id: Date.now(),
	});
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
				{{ gettext('Order questionnaires') }}
			</h2>
		</div>
		<div class="questionnaires-list settings-reference-list panel-body">
			<div class="settings-reference editor-row">
				<div class="editor-preview-area">
					{{ gettext('Email and phone number') }}
				</div>
				<div class="editor-action-area">
					<a @click="dlgCustomerDataSettings.open(fromJsonScript('settings_url') + '?notify_parent=true')" class="btn btn-default" target="_blank">
						<span class="fa fa-wrench"></span>
					</a>
				</div>
			</div>
			<div class="settings-reference editor-row">
				<div class="editor-preview-area">
					{{ gettext('Name and invoice address') }}
				</div>
				<div class="editor-action-area">
					<a :href="fromJsonScript('invoicing_settings_url') + '#tab-0-1-open'" class="btn btn-default" target="_blank">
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

	<div :class="`questionnaires-editor panel panel-default ${selected_product ? 'product-selected':''} ${preview_mode ? 'preview-mode':''}`">
		<div class="panel-heading" v-if="preview_mode">
			<h2 class="panel-title">
				<button class="btn btn-default" @click="preview_mode = false"><span class="fa fa-chevron-left"></span> {{ gettext('Back') }}</button>
				{{ gettext('Preview of questionnaires for product:') }}
				<em>{{ selected_product_details?.internal_name || i18n_any(selected_product_details?.name) }}</em>
			</h2>
		</div>
		<div class="panel-heading" v-else>
			<h2 class="panel-title">
				{{ gettext('Questionnaires for product:') }}
				<select v-model="selected_product" class="form-control">
					<option value="">(all)</option>
					<optgroup v-for="[category, items] in grouped_items" :label="category.internal_name || i18n_any(category.name)">
						<option v-for="item in items" :value="item.id">
							{{ item.internal_name || i18n_any(item.name) }}
						</option>
					</optgroup>
				</select>
				&nbsp;
				<button class="btn btn-default" @click="preview_mode = true" :disabled="!selected_product"> {{ gettext('Preview') }}</button>
			</h2>
		</div>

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

  <DjangoDialog ref="dlgCustomerDataSettings" max-width="992px"></DjangoDialog>
</template>
