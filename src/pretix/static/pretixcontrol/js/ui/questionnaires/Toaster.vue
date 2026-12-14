<script setup lang="ts">
import '@/pretix/static/pretixbase/js/gettextstub'
import { ref } from 'vue'
import { Toast } from './model'

const toasts = ref<Toast[]>([])
const id = ref(0)

function addToast (toast: Toast) {
	toast._id = ++id.value
	toasts.value.push(toast)
}

defineExpose({ addToast })

function removeToastIfDone (event: AnimationEvent, toast: Toast) {
	const toastElem = event.target as HTMLElement
	Promise.all(toastElem.getAnimations().map(animation =>
		animation.finished
	)).then(() => {
		const toastIdx = toasts.value.findIndex(x => Object.is(x, toast))
		toasts.value.splice(toastIdx, 1)
	})
}

</script>

<template>
  <Teleport to=".toaster-wrapper">
    <div class="toaster">
      <output v-for="toast in toasts" :key="toast._id" :class="['alert', toast.level]" @animationstart.once="(e) => removeToastIfDone(e, toast)">
        {{ toast.message }}
      </output>
    </div>
  </Teleport>
</template>
