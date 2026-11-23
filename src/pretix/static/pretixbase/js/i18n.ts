export type LocalizableString = null | string | Record<string, string>

export function localize_string (s: LocalizableString, locale?: string): string | null {
	if (typeof s === 'string') {
		return s
	}
	if (s === null) {
		return null
	}
	if (!locale) {
		locale = document.body.attributes['data-pretixlocale']!.value
	}

	const closest_locale = find_closest_locale(s, locale)
	if (s[closest_locale]) return s[closest_locale]

	if (s['en']) return s['en']

	for (const k of Object.keys(s)) {
		if (s[k]) {
			return s[k]
		}
	}
	return null
}

export function find_closest_locale (s: Record<string, string>, locale: string): string | null {
	if (locale in s) return locale

	const short_locale = locale.split('-')[0]
	if (short_locale in s) return short_locale

	for (const k of Object.keys(s)) {
		if (k.split('-')[0] === short_locale && s[k]) {
			return k
		}
	}
}
