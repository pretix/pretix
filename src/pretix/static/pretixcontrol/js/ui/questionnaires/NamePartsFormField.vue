<script setup lang="ts">

import {fromJsonScript} from "@/pretix/static/pretixcontrol/js/ui/questionnaires/helper";
import {computed, inject} from "vue";

const event_settings = inject('pretix:env:event:settings')

type NameScheme = {
  fields: [string, string, number][],
  sample: Record<string, string>,
};

const schemes = fromJsonScript('person_name_schemes') as Record<string, NameScheme>;
const title_groups = fromJsonScript('person_name_title_groups') as Record<string, [string, string[]]>;
const salutations = fromJsonScript('person_name_salutations') as [string, string][];

const model = defineModel()

const fields = computed(() => schemes[event_settings.value.name_scheme || 'given_family'].fields)
const titles = computed(() => title_groups[event_settings.value.name_scheme_titles]?.[1])

</script>
<template>
  <div class="nameparts-form-group">
    <template v-for="[ident, label, weight] in fields">
      <select v-if="ident === 'title' && titles" class="form-control">
        <option></option>
        <option v-for="title in titles">{{ title }}</option>
      </select>
      <select v-else-if="ident === 'salutation'" class="form-control">
        <option></option>
        <option v-for="[value, label] in salutations" :value="value">{{ label }}</option>
      </select>
      <input v-else type="text" :placeholder="label" :data-size="weight" class="form-control">
    </template>
  </div>
</template>