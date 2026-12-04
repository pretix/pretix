<script setup lang="ts">

import {fromJsonScript} from "@/pretix/static/pretixcontrol/js/ui/questionnaires/helper";
import {computed, inject} from "vue";
import NamePartsFormField from "@/pretix/static/pretixcontrol/js/ui/questionnaires/NamePartsFormField.vue";
import {localize_string} from "@/pretix/static/pretixbase/js/i18n";
import { gettext } from "./gettextstub";

const event_settings = inject('pretix:env:event:settings') as Record<string, any>
const dlgEventSettings = inject('pretix:dialogs:eventsettings')


</script>
<template>
  <details class="questionnaire-panel">
    <summary class="questionnaire-panel-heading">
			<div class="editor-row">
				<div class="editor-preview-area">
          {{ gettext('Name and invoice address') }}
        </div>
				<div class="editor-action-area">
          <div class="btn-group">
            <button class="btn btn-default dropdown-toggle" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
              <span class="fa fa-wrench"></span>
            </button>
            <ul class="dropdown-menu dropdown-menu-right">
              <li><a href="javascript:" @click="dlgEventSettings.open(fromJsonScript('invoiceaddress_settings_url') + '?notify_parent=true')">{{ gettext('Configure invoice address form') }}</a></li>
              <li><a href="javascript:" @click="dlgEventSettings.open(fromJsonScript('namescheme_settings_url') + '?notify_parent=true')">{{ gettext('Configure name format') }}</a></li>
            </ul>
          </div>
				</div>
      </div>
    </summary>
    <div class="questionnaire-panel-body">
      <div class="form-horizontal">

        <div class="settings-reference editor-row" v-if="localize_string(event_settings.invoice_address_explanation_text || '')">
          <div class="editor-preview-area">
            {{ localize_string(event_settings.invoice_address_explanation_text || '') }}
          </div>
        </div>

        <div class="editor-row">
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
          </div>
        </div>

        <div class="editor-row">
          <div class="editor-preview-area">
            <div class="form-group">
                <label class="col-md-3 control-label" for="name">
                  {{ gettext('Address') }}
                  <i class="label-required" v-if="event_settings.invoice_address_required">{{ gettext('required') }}</i>
                </label>
                <div class="col-md-9">
                  <textarea type="text" class="form-control" />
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

      </div>
    </div>
  </details>
</template>