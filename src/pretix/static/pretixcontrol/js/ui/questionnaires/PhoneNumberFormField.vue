<script setup lang="ts">
import { fromJsonScript } from '@/pretix/static/pretixcontrol/js/ui/questionnaires/helper'
</script>
<template>
  <div class="nameparts-form-group">
    <select autocomplete="section-1458 tel-country-code" class="form-control">
      <option v-for="[value, text] in fromJsonScript('phone_prefix_choices')" :value="value">{{ text }}</option>
    </select>
    <input type="text" autocomplete="section-1458 tel-national" class="form-control">
  </div>
</template>
