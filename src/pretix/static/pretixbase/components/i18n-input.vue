<script setup lang="ts">
import { watchEffect } from 'vue'
import { localize_string } from '../js/i18n';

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
	// If the key is just a string, construct a Record where all locales are pointed to that string
	if (typeof modelValue.value === 'string') {
		const oldVal = modelValue.value
		modelValue.value = Object.fromEntries(
			Object.keys(props.locales).map((x): [string, string] => [x, oldVal]),
		)
	}
	// Remove any locales that we don't know. If that would leave us with no locales, construct a new modelValue with the locales in props.locales mapping to what they would currently show
	const localeKeys = new Set(Object.keys(props.locales))
	const modelKeys = new Set(Object.keys(modelValue.value))
	const additionalLocales = modelKeys.difference(localeKeys)
	const hasAnyLocale = Object.values(modelValue.value).some(v => !!v)
	const hasRemainingLocales = Object.entries(modelValue.value).some(([k, v]) => localeKeys.has(k) && !!v)
	if (hasAnyLocale && !hasRemainingLocales) {
		const newVal = Object.fromEntries(
			// We do localize_string here for every locale so that switching between different variants of a locale (e.g. {de, en} to {de-informal, en}) keeps that of the closest locale instead of the default one
			Object.keys(props.locales).map((locale): [string, string] => [locale, localize_string(modelValue.value, locale)]),
		)
		modelValue.value = newVal
	} else {
		for (const additionalLocale of additionalLocales) {
			delete modelValue.value[additionalLocale]
		}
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
