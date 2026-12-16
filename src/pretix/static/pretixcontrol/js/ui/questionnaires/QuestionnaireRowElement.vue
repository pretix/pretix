<!-- TODO(questionnaires) -->
<!-- eslint-disable vue/no-mutating-props -->
<script setup lang="ts">
import {
	fromJsonScript,
	QUESTION_TYPE,
	QUESTION_TYPE_LABEL_FROM_VALUE,
	SYSTEM_DATAFIELDS
} from './helper'
import NativeDialog from './NativeDialog.vue'
import I18nInput from '@/pretix/static/pretixbase/components/i18n-input.vue'
import { useId, ref, computed, onMounted, inject } from 'vue'
import { getDatafieldEditUrl, getDatafieldViewUrl, getEventLocales } from './api'
import DjangoDialog from './DjangoDialog.vue'
import { localize_string } from '@/pretix/static/pretixbase/js/i18n'
import NamePartsFormField from './NamePartsFormField.vue'
import PhoneNumberFormField from './PhoneNumberFormField.vue'
import '@/pretix/static/pretixbase/js/gettextstub'
import { saveQuestionnaire } from './actions'
import ErrorMessageElement from './ErrorMessageElement.vue'
import * as api from '@/pretix/static/pretixcontrol/js/ui/questionnaires/api'
import { richTextSnippet } from '@/pretix/static/pretixbase/js/rich_text'

const { gettext } = globalThis

const locales = getEventLocales()

const id = useId()
const props = defineProps(['questionnaire', 'question', 'datafields', 'editable', 'possible_dependencies', 'highlighted'])
const emit = defineEmits(['removeSelf', 'invalidate:datafields', 'invalidate:questionnaires', 'highlightDatafield', 'previewInput'])

const dlgEditDatafield = ref()
const dlgEventSettings = inject('pretix:dialogs:eventsettings')

const df = computed(() => props.question.datafield === null
	? null
	: props.question.datafield.startsWith('@')
		? SYSTEM_DATAFIELDS[props.question.datafield]
		: props.datafields.find(el => el.identifier === props.question.datafield)
)

const dependency_values_options = computed(() => {
	const dependency = props.datafields.find(el => el.identifier === props.question.dependency_datafield)
	if (dependency?.type === 'B') return [{ identifier: 'True', answer: { _: gettext('Yes') } }, { identifier: 'False', answer: { _: gettext('No') } }]
	else return dependency?.options
})
const _dependency_values_resolved = computed(() => props.question.dependency_values.map(ident => localize_string(dependency_values_options.value.find(opt => opt.identifier === ident)?.answer) ?? ident))

if (!props.question.label) props.question.label = {}
if (!props.question.help_text) props.question.help_text = {}

const editor = ref()

onMounted(() => {
	if (props.question._newly_added) {
		editor.value.show()
	}
})

function removeSelfWithConfirm () {
	if (globalThis.confirm(gettext('Are you sure?')))
		emit('removeSelf')
}

function onDialogClose () {
	if (props.question._newly_added) {
		delete props.question._newly_added
	}
}

const readOnly = api.getReadOnlyMode()
</script>

<!-- eslint-disable vue/no-mutating-props -->
<template>
  <div class="editor-row" :class="{'highlighted': props.highlighted}">
    <div class="editor-preview-area">
      <div class="form-group">
        <template v-if="df">
          <div v-if="df.type === QUESTION_TYPE.BOOLEAN" class="col-md-3 control-label label-empty">
            <div v-if="question.dependency_datafield" class="dependency-info" :title="question.dependency_values"
              @mouseenter="$emit('highlightDatafield', question.dependency_datafield)"
              @mouseleave="$emit('highlightDatafield', null)">
              <span class="label label-default">
                <span class="fa fa-link"></span>
                {{ gettext('Shown conditionally') }}
              </span>
            </div>
          </div>
          <label v-else class="col-md-3 control-label" :for="id">
            {{ localize_string(question.label) }}
            <i v-if="question.required" class="label-required">{{ gettext('required') }}</i>
            <div
              v-if="question.dependency_datafield" class="dependency-info" :title="question.dependency_values"
              @mouseenter="$emit('highlightDatafield', question.dependency_datafield)"
              @mouseleave="$emit('highlightDatafield', null)"
            >
              <span class="label label-default">
                <span class="fa fa-link"></span>
                {{ gettext('Shown conditionally') }}
              </span>
            </div>
          </label>
          <div class="col-md-9">
            <NamePartsFormField v-if="question.datafield === '@attendee_name_parts'" :id="id" />
            <input v-else-if="df.type === QUESTION_TYPE.STRING" :id="id" type="text" class="form-control" @input="emit('previewInput')">
            <textarea v-if="df.type === QUESTION_TYPE.TEXT" :id="id" class="form-control" @input="emit('previewInput')"></textarea>
            <div v-if="df.type === QUESTION_TYPE.BOOLEAN" class="checkbox">
              <label :for="id">
                <input :id="id" type="checkbox" @input="emit('previewInput')"> {{ localize_string(question.label) }}
                <i v-if="question.required" class="label-required">({{ gettext('required') }})</i>
              </label>
            </div>
            <input v-if="df.type === QUESTION_TYPE.NUMBER" :id="id" type="number" class="form-control" @input="emit('previewInput')">
            <input v-if="df.type === QUESTION_TYPE.FILE" :id="id" type="file" class="form-control" @input="emit('previewInput')">
            <select
              v-if="df.type === QUESTION_TYPE.CHOICE || df.type === QUESTION_TYPE.COUNTRYCODE" :id="id"
              class="form-control"
              @input="emit('previewInput')"
            >
              <option></option>
              <option v-for="opt in df.options">{{ localize_string(opt.answer) }}</option>
            </select>
            <input v-if="df.type === QUESTION_TYPE.DATE" :id="id" type="text" class="form-control datepickerfield" autocomplete="off" placeholder="31.12.2000" @input="emit('previewInput')">
            <input v-if="df.type === QUESTION_TYPE.TIME" :id="id" type="text" class="form-control timepickerfield" autocomplete="off" data-format="HH:mm" placeholder="00:00" @input="emit('previewInput')">
            <div v-if="df.type === QUESTION_TYPE.DATETIME" :id="id" class="splitdatetimerow">
              <input type="text" class="form-control splitdatetimepart datepickerfield" autocomplete="off" data-format="DD.MM.YYYY" placeholder="31.12.2000" aria-label="Datum" @input="emit('previewInput')">
              <input type="text" class="form-control splitdatetimepart timepickerfield" autocomplete="off" data-format="HH:mm" placeholder="00:00" aria-label="Zeit" @input="emit('previewInput')">
            </div>
            <!-- eslint-disable-next-line vue/no-use-v-if-with-v-for -->
            <div v-for="(opt, index) in df.options" v-if="df.type === QUESTION_TYPE.CHOICE_MULTIPLE" class="checkbox">
              <label :for="`${id}-${index}`">
                <input :id="`${id}-${index}`" type="checkbox" @input="emit('previewInput')">
                <div v-html="richTextSnippet(localize_string(opt.answer))"></div>
              </label>
            </div>
            <PhoneNumberFormField v-if="df.type === QUESTION_TYPE.PHONENUMBER" :id="id" @input="emit('previewInput')" />
            <div v-if="question.rendered_help_text" class="help-block" v-html="question.rendered_help_text"></div>
          </div>
        </template>
        <div v-else class="col-md-9 col-md-push-3">
          <h4>{{ localize_string(question.label) }}</h4>
          <p v-if="question.rendered_help_text" v-html="question.rendered_help_text"></p>
        </div>
      </div>
    </div>
    <aside class="editor-action-area">
      <div v-if="editable && !readOnly" class="btn-group">
        <a v-drag-handle class="btn btn-default drag-handle" :title="gettext('Click and drag this button to reorder.')"><i class="fa fa-arrows"></i></a>
        <button class="btn btn-default" @click="editor.show()"><i class="fa fa-edit"></i></button>
      </div>
    </aside>
  </div>

  <Teleport to="body">
    <NativeDialog
      ref="editor" class="modal-card"
      :title="df ? gettext('Edit question') : gettext('Edit text block')"
      @submit="saveQuestionnaire(questionnaire).then(() => { if (!questionnaire._err_mes) editor.close('ok') })"
      @close="() => {if (editor.returnValue != 'ok') { $emit('invalidate:questionnaires') }; onDialogClose()}"
    >
      <ErrorMessageElement :err_mes="questionnaire._err_mes" />
      <div class="form-group">
        <label class="col-md-3 control-label">
          {{ df ? gettext('Question') : gettext('Headline') }}
        </label>
        <div class="col-md-9">
          <I18nInput v-model="question.label" :locales="locales" :required="!!df" />
        </div>
      </div>
      <div class="form-group">
        <label class="col-md-3 control-label">
          {{ gettext('Help text') }}
        </label>
        <div class="col-md-9">
          <I18nInput v-model="question.help_text" :multiline="true" :locales="locales" />
          <div class="help-block">{{ gettext('If the question needs to be explained or clarified, do it here!') }}</div>
        </div>
      </div>
      <div v-if="df" class="form-group">
        <label class="col-md-3 control-label">
          {{ gettext('Data field') }}
        </label>
        <div class="col-md-9">
          <div class="form-control-static">
            <template v-if="question.datafield.startsWith('@')">
              {{ localize_string(df.question) }} <span class="label label-default pull-right">{{ gettext('System-defined field') }}</span>
            </template>
            <template v-else>
              {{ df.internal_name }}
            </template>
            <div class="text-muted"><small>{{ gettext('Internal reference') }}: <code>{{ df.identifier }}</code> &middot; {{ gettext('Question type') }}: {{ QUESTION_TYPE_LABEL_FROM_VALUE[df.type] }}
            </small></div>
            <div v-if="!question.datafield.startsWith('@')">
              <a class="btn btn-sm btn-default" href="javascript:" @click.prevent="dlgEditDatafield.open(getDatafieldEditUrl(df.id))"><span class="fa fa-cog"></span> {{ gettext('Manage data field details') }}</a>
              {{ ' ' }}
              <a class="btn btn-sm btn-default" :href="getDatafieldViewUrl(df.id)" target="_blank"><span class="fa fa-external-link"></span> {{ gettext('View answers') }}</a>
            </div>
            <div v-else-if="question.datafield === '@attendee_name_parts'">
              <a class="btn btn-sm btn-default" href="javascript:" @click.prevent="dlgEventSettings.open(fromJsonScript('namescheme_settings_url') + '?notify_parent=true')"><span class="fa fa-cog"></span> {{ gettext('Configure name format') }}</a>
            </div>
          </div>
        </div>
      </div>
      <div v-if="df" class="form-group">
        <label class="col-md-3 control-label label-empty">&nbsp;</label>
        <div class="col-md-9">
          <div class="checkbox">
            <label>
              <input v-model="question.required" type="checkbox">
              {{ gettext('Required question') }}
            </label>
            <div v-if="(question.datafield == '@street' || question.datafield == '@zipcode' || question.datafield == '@city') && question.required" class="help-block">
              {{ gettext('Always optional if a country is selected where street addresses are not guaranteed to have this field.') }}
            </div>
          </div>
        </div>
      </div>

      <div v-if="question.datafield != '@state'" class="form-group">
        <label class="col-md-3 control-label">
          {{ gettext('Only visible if...') }}
        </label>
        <div class="col-md-9">
          <template v-if="possible_dependencies.length">
            <select v-model="question.dependency_datafield" class="form-control">
              <option :value="null">{{ gettext('(always visible)') }}</option>
              <option v-for="qc in possible_dependencies" :value="qc.datafield">{{ localize_string(qc.label) }}</option>
            </select>
            <select v-model="question.dependency_values" class="form-control" multiple>
              <option v-for="qc in dependency_values_options" :value="qc.identifier">{{ localize_string(qc.answer) }}</option>
            </select>
          </template>
          <div v-else class="help-block">
            {{ gettext('No yes/no questions or choice questions are on this questionnaire before this question, therefore it cannot be dependent on other questions.') }}
          </div>
        </div>
      </div>
      <div v-else class="form-group">
        <label class="col-md-3 control-label">
          {{ gettext('Only visible if...') }}
        </label>
        <div class="col-md-9">
          <div class="help-block">
            {{ gettext('the user selects a country where street addresses usually contain a state.') }}
          </div>
        </div>
      </div>

      <p class="modal-card-confirm modal-card-confirm-spread visible-lg-flex">
        <button class="btn btn-primary btn-lg" type="submit" :disabled="questionnaire._loading">
          <span v-if="questionnaire._loading" class="fa fa-cog fa-spin"></span>
          <span v-else class="fa fa-check"></span>
          {{ gettext('Save and close') }}
        </button>
        <button class="btn btn-default btn-lg" type="button" @click="removeSelfWithConfirm()">{{ gettext('Remove from questionnaire') }}</button>
      </p>
      <p class="hidden-lg">
        <button class="btn btn-primary btn-lg btn-block" type="submit" :disabled="questionnaire._loading">
          <span v-if="questionnaire._loading" class="fa fa-cog fa-spin"></span>
          <span v-else class="fa fa-check"></span>
          {{ gettext('Save and close') }}
        </button>
      </p>
      <p class="hidden-lg">
        <button class="btn btn-default btn-block" type="button" @click="removeSelfWithConfirm()">{{ gettext('Remove from questionnaire') }}</button>
      </p>
    </NativeDialog>

    <DjangoDialog ref="dlgEditDatafield" maxWidth="992px" @close="emit('invalidate:datafields')"></DjangoDialog>
  </Teleport>
</template>
