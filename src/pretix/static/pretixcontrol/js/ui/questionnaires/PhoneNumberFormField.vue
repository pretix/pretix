<script setup lang="ts">
import { fromJsonScript } from '@/pretix/static/pretixcontrol/js/ui/questionnaires/helper'
</script>
<template>
  <div class="nameparts-form-group">
    <select autocomplete="tel-country-code" class="form-control">
      <option v-for="[value, text] in fromJsonScript('phone_prefix_choices')" :value="value">{{ text }}</option>
    </select>
    <input type="text" autocomplete="tel-national" class="form-control">
  </div>
</template>
