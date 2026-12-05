<script setup lang="ts">
import {
  fromJsonScript,
  QUESTION_TYPE,
  QUESTION_TYPE_LABEL_FROM_VALUE,
  SYSTEM_DATAFIELDS
} from './helper';
import NativeDialog from './NativeDialog.vue';
import I18nInput from '@/pretix/static/pretixbase/components/i18n-input.vue';
import {useId, ref, computed, onMounted, inject} from 'vue'
import {getDatafieldEditUrl, getDatafieldViewUrl, getEventLocales} from "./api";
import DjangoDialog from "./DjangoDialog.vue";
import {localize_string} from "@/pretix/static/pretixbase/js/i18n";
import NamePartsFormField from "@/pretix/static/pretixcontrol/js/ui/questionnaires/NamePartsFormField.vue";
import PhoneNumberFormField from "@/pretix/static/pretixcontrol/js/ui/questionnaires/PhoneNumberFormField.vue";

const locales = getEventLocales();

const id = useId();
const props = defineProps(['question', 'datafields', 'editable', 'possible_dependencies'])
const emit = defineEmits(['removeSelf', 'update', 'invalidate:datafields']);
const gettext = (window as any).gettext;
const question = ref(props.question);

const dlgEditDatafield = ref()
const dlgEventSettings = inject('pretix:dialogs:eventsettings')

const df = computed(() => question.value.datafield === null ?
    null :
    question.value.datafield.startsWith('@') ?
		SYSTEM_DATAFIELDS[question.value.datafield] :
		props.datafields.find(el => el.identifier === question.value.datafield)
);

const dependency_values_options = computed(() => {
  const dependency = props.datafields.find(el => el.identifier === question.value.dependency_datafield)
  if (dependency?.type === 'B') return [{identifier: 'True', answer: {_: gettext('Yes')}}, {identifier: 'False', answer: {_: gettext('No')}}]
  else return dependency?.options
});
const dependency_values_resolved = computed(() => question.value.dependency_values.map(ident => localize_string(dependency_values_options.value.find(opt => opt.identifier === ident)?.answer) ?? ident));

if (!question.value.label) question.value.label = {};
if (!question.value.help_text) question.value.help_text = {};

const editor = ref();

onMounted(() => {
  if (props.question._newly_added) {
    editor.value.show()
    delete props.question._newly_added
  }
})

function removeSelfWithConfirm() {
  if (globalThis.confirm(gettext('Are you sure?')))
    emit('removeSelf')
}
</script>

<template>
	<div class="editor-row">
		<div class="editor-preview-area">
			<div class="form-group">

				<template v-if="df">
					<div v-if="question.dependency_datafield" class="dependency-info debuginfo">
						<span><span class="fa fa-link"></span> {{ question.dependency_datafield }} = {{ dependency_values_resolved }}</span>
					</div>
					<div class="col-md-3 control-label label-empty" v-if="df.type === QUESTION_TYPE.BOOLEAN"></div>
					<label class="col-md-3 control-label" :for="id" v-else>
						{{ localize_string(question.label) }}
						<i class="label-required" v-if="question.required">{{ gettext('required') }}</i>
					</label>
					<div class="col-md-9">
            <NamePartsFormField :id="id" v-if="question.datafield === '@attendee_name_parts'"/>
						<input :id="id" type="text" v-else-if="df.type === QUESTION_TYPE.STRING" class="form-control">
						<textarea :id="id" v-if="df.type === QUESTION_TYPE.TEXT" class="form-control"></textarea>
						<div class="checkbox" v-if="df.type === QUESTION_TYPE.BOOLEAN">
							<label :for="id">
								<input :id="id" type="checkbox"> {{ localize_string(question.label) }}
							</label>
						</div>
						<input :id="id" type="number" v-if="df.type === QUESTION_TYPE.NUMBER" class="form-control">
						<input :id="id" type="file" v-if="df.type === QUESTION_TYPE.FILE" class="form-control">
						<select :id="id" class="form-control"
							v-if="df.type === QUESTION_TYPE.CHOICE || df.type === QUESTION_TYPE.COUNTRYCODE">
							<option></option>
							<option v-for="opt in df.options">{{ localize_string(opt.answer) }}</option>
						</select>
						<div class="checkbox" v-if="df.type === QUESTION_TYPE.CHOICE_MULTIPLE" v-for="(opt, index) in df.options">
							<label :for="`${id}-${index}`">
								<input :id="`${id}-${index}`" type="checkbox"> {{ localize_string(opt.answer) }}
							</label>
						</div>
            <PhoneNumberFormField v-if="df.type === QUESTION_TYPE.PHONENUMBER" :id="id"/>
						<div class="help-block" v-html="question.rendered_help_text" v-if="question.rendered_help_text"></div>
					</div>
				</template>
				<div v-else class="col-md-9 col-md-push-3">
					<h4>{{ localize_string(question.label) }}</h4>
					<p v-html="question.rendered_help_text" v-if="question.rendered_help_text"></p>
				</div>
			</div>
		</div>
		<aside class="editor-action-area">
			<div class="btn-group" v-if="editable">
				<a v-drag-handle class="btn btn-default drag-handle" :title="gettext('Click and drag this button to reorder.')"><i class="fa fa-arrows"></i></a>
				<button class="btn btn-default" @click="editor.show()"><i class="fa fa-edit"></i></button>
			</div>
		</aside>
	</div>

  <Teleport to="body">
    <NativeDialog ref="editor" class="modal-card"
                  :title="df ? gettext('Edit question') : gettext('Edit text block')">
        <div class="form-group">
          <label class="col-md-3 control-label">
            {{ df ? gettext('Question') : gettext('Headline') }}
          </label>
          <div class="col-md-9">
            <I18nInput :locales="locales" v-model="question.label"/>
          </div>
        </div>
        <div class="form-group">
          <label class="col-md-3 control-label">
            {{ gettext('Help text') }}
          </label>
          <div class="col-md-9">
            <I18nInput :multiline="true" :locales="locales" v-model="question.help_text"/>
            <div class="help-block">{{ gettext('If the question needs to be explained or clarified, do it here!') }}</div>
          </div>
        </div>
        <div class="form-group" v-if="df">
          <label class="col-md-3 control-label">
            {{ gettext('Data field') }}
          </label>
          <div class="col-md-9">
            <div class="form-control-static">
							<template v-if="question.datafield.startsWith('@')">
								{{ localize_string(df.question) }} <span class="label label-default pull-right">{{gettext('System-defined field')}}</span>
							</template>
							<template v-else>
								{{ df.internal_name }}
							</template>
              <div class="text-muted"><small>{{ gettext('Internal reference') }}: <code>{{ df.identifier }}</code> &middot; {{ gettext('Question type') }}: {{ QUESTION_TYPE_LABEL_FROM_VALUE[df.type] }}
              </small></div>
              <div v-if="!question.datafield.startsWith('@')">
                <a class="btn btn-sm btn-default" href="javascript:" @click="dlgEditDatafield.open(getDatafieldEditUrl(df.id))"><span class="fa fa-cog"></span> {{ gettext('Manage data field details') }}</a>
								{{ ' ' }}
                <a class="btn btn-sm btn-default" :href="getDatafieldViewUrl(df.id)" target="_blank"><span class="fa fa-external-link"></span> {{ gettext('View answers') }}</a>
              </div>
              <div v-else-if="question.datafield === '@attendee_name_parts'">
                <a class="btn btn-sm btn-default" href="javascript:" @click="dlgEventSettings.open(fromJsonScript('namescheme_settings_url') + '?notify_parent=true')"><span class="fa fa-cog"></span> {{ gettext('Configure name format') }}</a>
              </div>
						</div>
          </div>
        </div>
        <div class="form-group" v-if="df">
        	<label class="col-md-3 control-label label-empty">&nbsp;</label>
          <div class="col-md-9">
          	<div class="checkbox">
							<label>
								<input type="checkbox" v-model="question.required">
								{{ gettext('Required question') }}
							</label>
              <div class="help-block" v-if="(question.datafield == '@street' || question.datafield == '@zipcode' || question.datafield == '@city') && question.required">
                {{ gettext('Always optional if a country is selected where street addresses are not guaranteed to have this field.') }}
              </div>
						</div>
          </div>
        </div>

        <div class="form-group" v-if="question.datafield != '@state'">
          <label class="col-md-3 control-label">
            {{ gettext('Only visible if...') }}
          </label>
          <div class="col-md-9">
            <select v-model="question.dependency_datafield" class="form-control">
              <option :value="null">{{ gettext('(none)') }}</option>
              <option v-for="(qc, index) in possible_dependencies" :value="qc.datafield">{{ localize_string(qc.label) }}</option>
            </select>
            <select v-model="question.dependency_values" class="form-control" multiple>
              <option v-for="(qc, index) in dependency_values_options" :value="qc.identifier">{{ localize_string(qc.answer) }}</option>
            </select>
						<div v-if="question.dependency_datafield">
							<p><span class="debuginfo">depends on {{ question.dependency_datafield }} = {{ dependency_values_resolved }}</span></p>
						</div>
          </div>
        </div>
        <div class="form-group" v-else>
          <label class="col-md-3 control-label">
            {{ gettext('Only visible if...') }}
          </label>
          <div class="col-md-9">
            <div class="help-block">
              {{ gettext('the user selects a country where street addresses usually contain a state.') }}
            </div>
          </div>
        </div>

				<p class="modal-card-confirm modal-card-confirm-spread visible-flex-lg">
					<button @click="editor.close(); emit('update')" class="btn btn-primary btn-lg"><span class="fa fa-check"></span> {{ gettext('Save and close') }}</button>
					<button @click="emit('removeSelf')" class="btn btn-default btn-lg">{{ gettext('Remove from questionnaire') }}</button>
				</p>
				<p class="hidden-lg">
					<button @click="editor.close(); emit('update')" class="btn btn-primary btn-lg btn-block"><span class="fa fa-check"></span> {{ gettext('Save and close') }}</button>
        </p>
				<p class="hidden-lg">
					<button @click="removeSelfWithConfirm()" class="btn btn-default btn-block">{{ gettext('Remove from questionnaire') }}</button>
				</p>
    </NativeDialog>

		<DjangoDialog ref="dlgEditDatafield" @confirm="emit('invalidate:datafields')" max-width="992px"></DjangoDialog>
  </Teleport>
</template>
