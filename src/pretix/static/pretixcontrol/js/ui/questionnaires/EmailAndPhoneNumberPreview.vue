<script setup lang="ts">
import { fromJsonScript } from '@/pretix/static/pretixcontrol/js/ui/questionnaires/helper'
import { inject } from 'vue'
import { localize_string } from '@/pretix/static/pretixbase/js/i18n'
import '@/pretix/static/pretixbase/js/gettextstub'
import PhoneNumberFormField from '@/pretix/static/pretixcontrol/js/ui/questionnaires/PhoneNumberFormField.vue'

const { gettext } = globalThis
const emit = defineEmits(['previewInput'])

const event_settings = inject('pretix:env:event:settings') as Record<string, any>
const dlgEventSettings = inject('pretix:dialogs:eventsettings')

</script>
<template>
  <details class="questionnaire-panel">
    <summary class="questionnaire-panel-heading">
      <div class="editor-row">
        <div class="editor-preview-area">
          {{ ' ' }} {{ gettext('Email and phone number') }}
        </div>
        <div class="editor-action-area">
          <button
            class="btn btn-default" :title="gettext('Contact info settings')" data-toggle="tooltip"
            @click="dlgEventSettings.open(fromJsonScript('ordercontact_settings_url') + '?notify_parent=true')"
          >
            <span class="fa fa-wrench"></span>
          </button>
        </div>
      </div>
    </summary>
    <div class="questionnaire-panel-body">
      <div class="form-horizontal">

        <div class="editor-row">
          <div class="editor-preview-area">
            <div class="form-group">
              <label class="col-md-3 control-label" for="name">
                {{ gettext('Email') }}
                <i class="label-required">{{ gettext('required') }}</i>
              </label>
              <div class="col-md-9">
                <input type="email" class="form-control" @input="emit('previewInput')" />
                <p v-if="event_settings.checkout_email_helptext" class="help-block">{{ localize_string(event_settings.checkout_email_helptext) }}</p>
              </div>
            </div>
            <div v-if="event_settings.order_email_asked_twice" class="form-group">
              <label class="col-md-3 control-label" for="name">
                {{ gettext('Email address (repeated)') }}
                <i class="label-required">{{ gettext('required') }}</i>
              </label>
              <div class="col-md-9">
                <input type="email" class="form-control" @input="emit('previewInput')" />
                <p class="help-block">{{ gettext('Please enter the same email address again to make sure you typed it correctly.') }}</p>
              </div>
            </div>
          </div>
          <div class="editor-action-area">
          </div>
        </div>

        <div v-if="event_settings.order_phone_asked" class="editor-row">
          <div class="editor-preview-area">
            <div class="form-group">
              <label class="col-md-3 control-label" for="name">
                {{ gettext('Phone number') }}
                <i v-if="event_settings.order_phone_required" class="label-required">{{ gettext('required') }}</i>
              </label>
              <div class="col-md-9">
                <PhoneNumberFormField @input="emit('previewInput')" />
                <p v-if="event_settings.checkout_phone_helptext" class="help-block">{{ localize_string(event_settings.checkout_phone_helptext) }}</p>
              </div>
            </div>
          </div>
          <div class="editor-action-area">
          </div>
        </div>

      </div>
    </div>
  </details>
</template>
