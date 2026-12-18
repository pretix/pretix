<script setup lang="ts">

import { fromJsonScript } from '@/pretix/static/pretixcontrol/js/ui/questionnaires/helper'
import { inject, ref } from 'vue'
import NamePartsFormField from '@/pretix/static/pretixcontrol/js/ui/questionnaires/NamePartsFormField.vue'
import { localize_string } from '@/pretix/static/pretixbase/js/i18n'
import '@/pretix/static/pretixbase/js/gettextstub'

const { gettext } = globalThis
const emit = defineEmits(['previewInput'])

const event_settings = inject('pretix:env:event:settings') as Record<string, any>
const dlgEventSettings = inject('pretix:dialogs:eventsettings')

const isBusiness = ref(fromJsonScript('is_business_heuristic') ? 'business' : 'individual')

</script>
<template>
  <details class="questionnaire-panel">
    <summary class="questionnaire-panel-heading">
      <div class="editor-row">
        <div class="editor-preview-area">
          {{ ' ' }} {{ gettext('Customer name and invoice address') }}
        </div>
        <div class="editor-action-area">
          <button
            class="btn btn-default" :title="gettext('Configure invoice address form')" data-toggle="tooltip"
            @click="dlgEventSettings.open(fromJsonScript('invoiceaddress_settings_url') + '?notify_parent=true')"
          >
            <span class="fa fa-wrench"></span>
          </button>
        </div>
      </div>
    </summary>
    <div class="questionnaire-panel-body">
      <div class="form-horizontal">

        <div v-if="!(event_settings.invoice_address_asked || event_settings.invoice_name_required)" class="settings-reference editor-row">
          <div class="editor-preview-area">
            <span class="text-muted">{{ gettext('(No customer name or invoice address asked)') }}</span>
          </div>
          <div class="editor-action-area">
          </div>
        </div>

        <div v-if="localize_string(event_settings.invoice_address_explanation_text || '') && (event_settings.invoice_address_asked || event_settings.invoice_name_required)" class="settings-reference editor-row">
          <div class="editor-preview-area">
            {{ localize_string(event_settings.invoice_address_explanation_text || '') }}
          </div>
          <div class="editor-action-area">
          </div>
        </div>

        <div v-if="event_settings.invoice_address_asked" class="editor-row">
          <div class="editor-preview-area">
            <div class="form-group">
              <div class="col-md-3 control-label label-empty"></div>
              <div class="col-md-9">
                <div v-if="!event_settings.invoice_address_company_required" class="radio"><label for="id_is_business_0"><span class="fa fa-cog fa-spin" style="display: none;"></span>
                  <input id="id_is_business_0" v-model="isBusiness" type="radio" name="is_business" value="individual" data-trigger-address-info="on" class="" title="" checked @input="emit('previewInput')">
                  {{ gettext('Individual customer') }}
                </label></div>
                <div class="radio"><label for="id_is_business_1">
                  <input id="id_is_business_1" v-model="isBusiness" type="radio" name="is_business" value="business" data-trigger-address-info="on" class="" title="" @input="emit('previewInput')">
                  {{ gettext('Business or institutional customer') }}
                </label></div>
              </div>
            </div>
            <div v-if="isBusiness === 'business'" class="form-group">
              <label class="col-md-3 control-label" for="name">
                {{ gettext('Company name') }}
                <i v-if="event_settings.invoice_address_required" class="label-required">{{ gettext('required') }}</i>
              </label>
              <div class="col-md-9">
                <input type="text" class="form-control" @input="emit('previewInput')" />
              </div>
            </div>
          </div>
          <div class="editor-action-area">
          </div>
        </div>

        <div v-if="event_settings.invoice_address_asked || event_settings.invoice_name_required" class="editor-row">
          <div class="editor-preview-area">
            <div class="form-group">
              <label class="col-md-3 control-label" for="name">
                {{ gettext('Name') }}
                <i v-if="event_settings.invoice_name_required" class="label-required">{{ gettext('required') }}</i>
              </label>
              <div class="col-md-9">
                <NamePartsFormField @input="emit('previewInput')" />
              </div>
            </div>
          </div>
          <div class="editor-action-area">
            <button
              class="btn btn-default" :title="gettext('Configure name format')" data-toggle="tooltip"
              @click="dlgEventSettings.open(fromJsonScript('namescheme_settings_url') + '?notify_parent=true')"
            >
              <span class="fa fa-cog"></span>
            </button>
          </div>
        </div>
        <template v-if="event_settings.invoice_address_asked">
          <div class="editor-row">
            <div class="editor-preview-area">
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('Address') }}
                  <i v-if="event_settings.invoice_address_required" class="label-required">{{ gettext('required') }}</i>
                </label>
                <div class="col-md-9">
                  <textarea class="form-control" @input="emit('previewInput')" />
                </div>
              </div>
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('ZIP code') }}
                  <i v-if="event_settings.invoice_address_required" class="label-required">{{ gettext('required') }}</i>
                </label>
                <div class="col-md-9">
                  <input type="text" class="form-control" @input="emit('previewInput')" />
                </div>
              </div>
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('City') }}
                  <i v-if="event_settings.invoice_address_required" class="label-required">{{ gettext('required') }}</i>
                </label>
                <div class="col-md-9">
                  <input type="text" class="form-control" @input="emit('previewInput')" />
                </div>
              </div>
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('Country') }}
                  <i v-if="event_settings.invoice_address_required" class="label-required">{{ gettext('required') }}</i>
                </label>
                <div class="col-md-9">
                  <select class="form-control" @input="emit('previewInput')"></select>
                </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div v-if="event_settings.invoice_address_vatid && isBusiness === 'business'" class="editor-row">
            <div class="editor-preview-area">
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('VAT ID') }}
                  <!-- TODO i class="label-required" v-if="event_settings.invoice_address_vatid_required_countries">{{ gettext('required') }}</i -->
                </label>
                <div class="col-md-9">
                  <input type="text" class="form-control" @input="emit('previewInput')" />
                  <p class="help-block">{{ gettext('Optional, but depending on the country you reside in we might need to charge you additional taxes if you do not enter it.') }}</p>
                </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div v-if="isBusiness === 'business'" class="editor-row">
            <div class="editor-preview-area">
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('Internal reference') }}
                </label>
                <div class="col-md-9">
                  <input type="text" class="form-control" @input="emit('previewInput')" />
                  <p class="help-block">{{ gettext('This reference will be printed on your invoice for your convenience.') }}</p>
                </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div v-if="event_settings.invoice_address_beneficiary" class="editor-row">
            <div class="editor-preview-area">
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('Beneficiary') }}
                </label>
                <div class="col-md-9">
                  <textarea class="form-control" rows="3" @input="emit('previewInput')" />
                </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div v-if="event_settings.invoice_address_custom_field && localize_string(event_settings.invoice_address_custom_field)" class="editor-row">
            <div class="editor-preview-area">
              <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ localize_string(event_settings.invoice_address_custom_field) }}
                </label>
                <div v-if="event_settings.invoice_address_custom_field_helptext && localize_string(event_settings.invoice_address_custom_field_helptext)" class="col-md-9">
                  <input type="text" class="form-control" @input="emit('previewInput')" />
                  <p class="help-block">{{ localize_string(event_settings.invoice_address_custom_field_helptext) }}</p>
                </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div class="editor-row">
            <div class="editor-preview-area">
              <div class="form-group">
                <div class="col-md-9 col-md-offset-3">
                  <p class="help-block">{{ gettext('More fields regarding invoice transmission might show up depending on invoicing settings and country.') }}</p>
                </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>
        </template>
      </div>
    </div>
  </details>
</template>
