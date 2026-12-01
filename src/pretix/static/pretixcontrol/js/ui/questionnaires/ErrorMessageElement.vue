<script setup lang="ts">
const props = defineProps(['err_mes'])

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
  <div class="alert alert-warning" v-if="err_mes">
    <ul v-if="err_mes.api_error">
      <li v-for="message in flatten_error(err_mes.api_error)">{{ message }}</li>
    </ul>
    <p v-else>{{ err_mes }}</p>
  </div>
</template>