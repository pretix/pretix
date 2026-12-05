<script setup lang="ts">

import {fromJsonScript, QUESTION_TYPE} from "@/pretix/static/pretixcontrol/js/ui/questionnaires/helper";
import {computed, inject, ref} from "vue";
import NamePartsFormField from "@/pretix/static/pretixcontrol/js/ui/questionnaires/NamePartsFormField.vue";
import {localize_string} from "@/pretix/static/pretixbase/js/i18n";
import { gettext } from "./gettextstub";

const event_settings = inject('pretix:env:event:settings') as Record<string, any>
const dlgEventSettings = inject('pretix:dialogs:eventsettings')

const isBusiness = ref('business')

</script>
<template>
  <details class="questionnaire-panel">
    <summary class="questionnaire-panel-heading">
			<div class="editor-row">
				<div class="editor-preview-area">
          {{ ' ' }} {{ gettext('Customer name and invoice address') }}
        </div>
				<div class="editor-action-area">
          <button class="btn btn-default" :title="gettext('Configure invoice address form')" data-toggle="tooltip"
                  @click="dlgEventSettings.open(fromJsonScript('invoiceaddress_settings_url') + '?notify_parent=true')">
            <span class="fa fa-wrench"></span>
          </button>
				</div>
      </div>
    </summary>
    <div class="questionnaire-panel-body">
      <div class="form-horizontal">

        <div class="settings-reference editor-row" v-if="!(event_settings.invoice_address_asked || event_settings.invoice_name_required)">
          <div class="editor-preview-area">
            <span class="text-muted">{{ gettext('(No customer name or invoice address asked)') }}</span>
          </div>
          <div class="editor-action-area">
          </div>
        </div>

        <div class="settings-reference editor-row" v-if="localize_string(event_settings.invoice_address_explanation_text || '') && (event_settings.invoice_address_asked || event_settings.invoice_name_required)">
          <div class="editor-preview-area">
            {{ localize_string(event_settings.invoice_address_explanation_text || '') }}
          </div>
          <div class="editor-action-area">
          </div>
        </div>

        <div class="editor-row" v-if="event_settings.invoice_address_asked">
          <div class="editor-preview-area">
            <div class="form-group">
    					<div class="col-md-3 control-label label-empty"></div>
              <div class="col-md-9">
                <div class="radio" v-if="!event_settings.invoice_address_company_required"><label for="id_is_business_0"><span class="fa fa-cog fa-spin" style="display: none;"></span><input type="radio" name="is_business" value="individual" v-model="isBusiness" data-trigger-address-info="on" class="" title="" id="id_is_business_0" checked>Individual customer</label></div>
                <div class="radio"><label for="id_is_business_1"><input type="radio" name="is_business" value="business" v-model="isBusiness" data-trigger-address-info="on" class="" title="" id="id_is_business_1">Business or institutional customer</label></div>
              </div>
            </div>
            <div class="form-group" v-if="isBusiness === 'business'">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('Company name') }}
                  <i class="label-required" v-if="event_settings.invoice_address_required">{{ gettext('required') }}</i>
                </label>
                <div class="col-md-9">
                  <input type="text" class="form-control" />
                </div>
            </div>
          </div>
          <div class="editor-action-area">
          </div>
        </div>

        <div class="editor-row" v-if="event_settings.invoice_address_asked || event_settings.invoice_name_required">
          <div class="editor-preview-area">
            <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('Name') }}
                  <i class="label-required" v-if="event_settings.invoice_name_required">{{ gettext('required') }}</i>
                </label>
                <div class="col-md-9">
                  <NamePartsFormField />
                </div>
            </div>
          </div>
          <div class="editor-action-area">
            <button class="btn btn-default" :title="gettext('Configure name format')" data-toggle="tooltip"
                    @click="dlgEventSettings.open(fromJsonScript('namescheme_settings_url') + '?notify_parent=true')">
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
                    <i class="label-required" v-if="event_settings.invoice_address_required">{{ gettext('required') }}</i>
                  </label>
                  <div class="col-md-9">
                    <textarea class="form-control" />
                  </div>
              </div>
              <div class="form-group">
                  <label class="col-md-3 control-label" for="name">
                    {{ gettext('ZIP code') }}
                    <i class="label-required" v-if="event_settings.invoice_address_required">{{ gettext('required') }}</i>
                  </label>
                  <div class="col-md-9">
                    <input type="text" class="form-control" />
                  </div>
              </div>
              <div class="form-group">
                  <label class="col-md-3 control-label" for="name">
                    {{ gettext('City') }}
                    <i class="label-required" v-if="event_settings.invoice_address_required">{{ gettext('required') }}</i>
                  </label>
                  <div class="col-md-9">
                    <input type="text" class="form-control" />
                  </div>
              </div>
              <div class="form-group">
                  <label class="col-md-3 control-label" for="name">
                    {{ gettext('Country') }}
                    <i class="label-required" v-if="event_settings.invoice_address_required">{{ gettext('required') }}</i>
                  </label>
                  <div class="col-md-9">
                    <select class="form-control"></select>
                  </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div class="editor-row" v-if="event_settings.invoice_address_vatid && isBusiness === 'business'">
            <div class="editor-preview-area">
              <div class="form-group">
                  <label class="col-md-3 control-label" for="name">
                    {{ gettext('VAT ID') }}
                    <!-- TODO i class="label-required" v-if="event_settings.invoice_address_vatid_required_countries">{{ gettext('required') }}</i -->
                  </label>
                  <div class="col-md-9">
                    <input type="text" class="form-control" />
                    <p class="help-block">{{ gettext('Optional, but depending on the country you reside in we might need to charge you additional taxes if you do not enter it.') }}</p>
                  </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div class="editor-row" v-if="isBusiness === 'business'">
            <div class="editor-preview-area">
              <div class="form-group">
                  <label class="col-md-3 control-label" for="name">
                    {{ gettext('Internal reference') }}
                  </label>
                  <div class="col-md-9">
                    <input type="text" class="form-control" />
                    <p class="help-block">{{ gettext('This reference will be printed on your invoice for your convenience.') }}</p>
                  </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div class="editor-row" v-if="event_settings.invoice_address_beneficiary">
            <div class="editor-preview-area">
              <div class="form-group">
                  <label class="col-md-3 control-label" for="name">
                    {{ gettext('Beneficiary') }}
                  </label>
                  <div class="col-md-9">
                    <textarea class="form-control" rows="3" />
                  </div>
              </div>
            </div>
            <div class="editor-action-area">
            </div>
          </div>

          <div class="editor-row" v-if="event_settings.invoice_address_custom_field && localize_string(event_settings.invoice_address_custom_field)">
            <div class="editor-preview-area">
              <div class="form-group">
                  <label class="col-md-3 control-label" for="name">
                    {{ localize_string(event_settings.invoice_address_custom_field) }}
                  </label>
                  <div class="col-md-9" v-if="event_settings.invoice_address_custom_field_helptext && localize_string(event_settings.invoice_address_custom_field_helptext)">
                    <input type="text" class="form-control" />
                    <p class="help-block">{{ localize_string(event_settings.invoice_address_custom_field_helptext) }}</p>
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