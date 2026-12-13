<script setup lang="ts">
defineProps(['err_mes'])

const { gettext } = globalThis

const flatten_error = (err_json) => {
	if (typeof err_json === 'string') {
		return [err_json]
	} else if (Array.isArray(err_json)) {
		return err_json.map(e => flatten_error(e)).flat(Infinity)
	} else if (typeof err_json === 'object') {
		return Object.values(err_json).map(e => flatten_error(e)).flat(Infinity)
	}
}
</script>
<template>
  <div v-if="err_mes" class="alert alert-danger">
    <p>
      {{ gettext("Your changes could not be saved due to the following errors:") }}
    </p>
    <ul v-if="err_mes.api_error">
      <li v-for="message in flatten_error(err_mes.api_error)">{{ message }}</li>
    </ul>
    <p v-else>{{ err_mes }}</p>
  </div>
</template>
