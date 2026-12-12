<script setup lang="ts">
import Editor from './Editor.vue'
import { provide, ref } from 'vue'
import * as api from './api'
import { sort, numericComp, groupBy } from './helper'
import { GroupedItems, Item, SalesChannel } from './model'
import '@/pretix/static/pretixbase/js/gettextstub'
import Toaster from './Toaster.vue'

const { gettext } = globalThis

const sales_channels_list = ref<SalesChannel[]>()
const all_items = ref<Record<string, Item>>()
const grouped_items = ref<GroupedItems>()
const toaster = ref<typeof Toaster>()

provide('pretix:env:organizer:sales_channels', sales_channels_list)
provide('pretix:env:event:items', all_items)
provide('pretix:env:event:grouped_items', grouped_items)
provide('pretix:toaster', toaster)

async function loadEnvironmentData () {
	sales_channels_list.value = await api.getSalesChannels()
	const items_list = await api.getItems()
	const categories_list = await api.getCategories()
	const categories = Object.fromEntries(categories_list.map(cat => [cat.id, cat]))
	categories['null'] = { position: -1, internal_name: gettext('Uncategorized'), name: null, id: null }
	sort(items_list, numericComp(item => categories[item.category]?.position), numericComp(item => item.position))
	grouped_items.value = [...groupBy(items_list, item => categories[item.category])]
	all_items.value = Object.fromEntries(items_list.map(item => [item.id, item]))
}
loadEnvironmentData()

</script>

<template>
  <Toaster ref="toaster" />
  <Suspense>
    <Editor />

    <template #fallback>
      <div class="questionnaires-big-load-indicator"><i class="fa fa-cog big-rotating-icon"></i></div>
    </template>
  </Suspense>
</template>
