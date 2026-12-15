import MarkdownIt from 'markdown-it'
import sanitizeHtml from 'sanitize-html'

const ALLOWED_TAGS_SNIPPET = [
	'a',
	'abbr',
	'acronym',
	'b',
	'br',
	'code',
	'em',
	'i',
	'strong',
	'span',
	'strike',
	's',
	// Update doc/user/markdown.rst and src/pretix/base/templatetags/rich_text.py if you change this!
]

const ALLOWED_TAGS = [
	...ALLOWED_TAGS_SNIPPET,
	'blockquote',
	'li',
	'ol',
	'ul',
	'p',
	'table',
	'tbody',
	'thead',
	'tr',
	'td',
	'th',
	'div',
	'hr',
	'h1',
	'h2',
	'h3',
	'h4',
	'h5',
	'h6',
	'pre',
	// Update doc/user/markdown.rst and src/pretix/base/templatetags/rich_text.py if you change this!
]

const ALLOWED_ATTRIBUTES = {
	a: ['href', 'title', 'class'],
	abbr: ['title'],
	acronym: ['title'],
	table: ['width'],
	td: ['width', 'align'],
	div: ['class'],
	p: ['class'],
	span: ['class', 'title'],
	ol: ['start'],
	// Update doc/user/markdown.rst and src/pretix/base/templatetags/rich_text.py if you change this!

}

const ALLOWED_PROTOCOLS = [
	'http',
	'https',
	'mailto',
	'tel'
	// Update doc/user/markdown.rst and src/pretix/base/templatetags/rich_text.py if you change this!
]

const markdownIt = MarkdownIt({
	linkify: true,
	breaks: true,
	html: true,
})

const richText = (content: string) => {
	return sanitizeHtml(markdownIt.render(content), {
		allowedTags: ALLOWED_TAGS,
		allowedAttributes: ALLOWED_ATTRIBUTES,
		disallowedTagsMode: 'discard',
		allowedSchemes: ALLOWED_PROTOCOLS,
		allowProtocolRelative: false,
	})
}
const richTextSnippet = (content: string) => {
	return sanitizeHtml(markdownIt.render(content), {
		allowedTags: ALLOWED_TAGS_SNIPPET,
		allowedAttributes: ALLOWED_ATTRIBUTES,
		disallowedTagsMode: 'discard',
		allowedSchemes: ALLOWED_PROTOCOLS,
		allowProtocolRelative: false,
	})
}

export { richText, richTextSnippet }
