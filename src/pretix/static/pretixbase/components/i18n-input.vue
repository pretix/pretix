<script setup lang="ts">
import { watchEffect } from 'vue'
import { find_closest_locale, localize_string } from '../js/i18n'

defineOptions({
	inheritAttrs: false,
})

const props = defineProps<{
	placeholders?: Record<string, string>;
	locales: Record<string, string>;
	errors?: string[];
	multiline?: boolean;
}>()

const modelValue = defineModel<Record<string, string> | string>({ default: () => ({}) })

watchEffect(() => {
	// Make sure modelValue is a LocalizableString in the "classic" form: a mapping from the locales in props.locales to strings
	// If the key is just a string, set the first language to it
	if (typeof modelValue.value === 'string') {
		const firstLocale = Object.keys(props.locales)[0]
		modelValue.value = { [firstLocale]: modelValue.value }
	}
	// Cleanup inactive locales (e.g. from deactivating languages), keeping entries for similar languages
	// (e.g. if you deactivate "de-informal" and activate "de" for your event, the modelValue will have de-informal,
	// but locales will have de. in this the value of de-informal should be moved to de)
	const localeKeys = new Set(Object.keys(props.locales))
	const modelKeys = new Set(Object.keys(modelValue.value))
	const additionalLocales = modelKeys.difference(localeKeys)
	const hasAnyLocale = Object.values(modelValue.value).some(v => !!v)
	if (hasAnyLocale && additionalLocales.size > 0) {
		const oldVal = modelValue.value
		const firstLocale = Object.keys(props.locales)[0]
		const newVal = { [firstLocale]: localize_string(modelValue.value, firstLocale) }
		for (const locale of localeKeys) {
			const closest = find_closest_locale(modelValue.value, locale)
			if (closest && (closest !== locale || !localeKeys.has(closest))) {
				newVal[locale] = oldVal[closest]
			}
		}
		modelValue.value = newVal
	}
})
</script>

<template lang="pug">
    template(v-if="!!modelValue")
        div.i18n-form-group
            component.form-control(
                :is="multiline ? 'textarea' : 'input'"
                v-for="(human_readable, locale) in locales"
                v-bind="$attrs"
                :key="locale"
                :lang="locale"
                :title="human_readable"
                :placeholder="placeholders?.[locale] || human_readable"
                :value="modelValue[locale]"
                @input="event => modelValue[locale] = event.target.value"
            )
        template(v-if="!!errors")
            .help-block(v-for="error in errors") {{ error }}
</template>
