<script setup lang="ts">
import { computed, useId, watchEffect } from 'vue'

const gettext = (window as any).gettext

defineOptions({
	inheritAttrs: false
})

const props = defineProps<{
	label?: string
	choices: Array<SelectEntry>
	errors?: string[],
	helpText?: string
}>()
const modelValue = defineModel<string | null>()
const id = useId()

watchEffect(() => {
	if (props.choices.length === 1) {
		modelValue.value = props.choices[0].value
	} else if (props.choices.length < 1) {
		modelValue.value = null
	}
})

const groupedChoices = computed(() => {
	return Object.groupBy(props.choices, (c) => c.group || '')
})
</script>

<template lang="pug">
	template(v-if="choices.length >= 1")
		label.control-label(v-if="!!label" :for="id") {{ label }}
		select.form-control(:id="id" v-model="modelValue" v-bind="$attrs" required)
			template(v-for="choices, group in groupedChoices")
				optgroup(:label="group || gettext('Other')")
					option(v-for="choice in choices" :key="choice.value" :value="choice.value") {{ choice.label }}

		.help-block(v-if="!!helpText") {{ helpText }}
		template(v-if="!!errors")
			.help-block(v-for="error in errors") {{ error }}
</template>
