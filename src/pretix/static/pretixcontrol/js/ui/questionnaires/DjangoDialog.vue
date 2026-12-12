<script setup lang="ts">

import NativeDialog from './NativeDialog.vue'
import { inject, onMounted, onUnmounted, ref } from 'vue'

const props = defineProps({
	defaultUrl: { type: String, default: null },
	maxWidth: { type: String, default: '43em' },
})
const emit = defineEmits(['confirm', 'close'])
const dlgDjangoDialog = ref()
const url = ref(props.defaultUrl)
const frameHeight = ref(400)
const frameLoading = ref(true)
const toaster = inject('pretix:toaster')

function messageEvent (e: MessageEvent) {
	// console.log('messageEvent', e.origin, e.source, e.data)
	if (!dlgDjangoDialog.value.visible) return
	if (e.origin === location.origin && e.data.type === 'pretix:dialog-loaded') {
		frameHeight.value = Math.min(window.innerHeight - 120, e.data.contentHeight || 0)
		frameLoading.value = false
	}
	if (e.origin === location.origin && e.data.type === 'pretix:dialog-resize') {
		frameHeight.value = Math.min(window.innerHeight - 120, e.data.contentHeight || 0)
		frameLoading.value = false
	}
	if (e.origin === location.origin && e.data.type === 'pretix:notify-parent') {
		dlgDjangoDialog.value.close()
		emit('confirm', e.data.data)
		if (e.data.data.messages?.length) {
			for (const msg of e.data.data.messages) {
				toaster.value.addToast(msg)
			}
		}
	}
}
onMounted(() => {
	window.addEventListener('message', messageEvent)
})
onUnmounted(() => {
	window.removeEventListener('message', messageEvent)
})

defineExpose({
	dialog: dlgDjangoDialog,
	open: (newUrl) => {
		frameLoading.value = true
		frameHeight.value = 400
		url.value = newUrl
		dlgDjangoDialog.value.show()
	},
})
</script>

<template>
  <NativeDialog ref="dlgDjangoDialog" class="modal-card modal-django-dialog" :noPadding="true" :noScroll="true" :maxWidth="maxWidth" @close="emit('close')">
    <div :style="{'height': frameHeight + 'px'}">
      <div v-if="frameLoading" class="text-center"><i class="fa fa-cog big-rotating-icon"></i></div>
      <iframe v-if="dlgDjangoDialog.visible" :src="url" :height="frameHeight" :style="{'opacity': frameLoading ? '0' : '1'}"></iframe>
    </div>
  </NativeDialog>
</template>
