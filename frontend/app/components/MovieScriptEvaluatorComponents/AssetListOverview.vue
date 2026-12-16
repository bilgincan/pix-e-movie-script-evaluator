<script setup>
import { reactive, watch } from 'vue'

const props = defineProps({
	assets: {
		type: Array,
		default: () => [],
	},
	searchQuery: {
		type: String,
		default: '',
	},
})

const emit = defineEmits(['save', 'cancel'])
const selectedAssets = reactive({ assets: [] })

watch(() => props.assets, (assets) => {
	selectedAssets.assets = selectedAssets.assets.filter((assetId) => assets.some(asset => asset.asset_id === assetId))
}, { deep: true })

function saveAssets() {
	emit('save', { assets: [...selectedAssets.assets] })
}

function isSelected(id) {
  return selectedAssets.assets.includes(id)
}
</script>

<template>
	<UModal
		open
		aria-labelledby="asset-dialog-title"
		@close="emit('cancel')"
	>
		<template #header>
			<h2 id="asset-dialog-title" class="text-lg font-semibold">Select assets for "{{ props.searchQuery }}"</h2>
		</template>

		<template #body>
			<div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
				<div v-for="(asset, index) in props.assets" :key="`${asset.asset_id}-${index}`">
					<UCheckbox
						:model-value="isSelected(asset.asset_id)"
						:value="asset.asset_id"
						@update:model-value="(e) => {
							if (e) {
								if (!isSelected(asset.asset_id)) selectedAssets.assets.push(asset.asset_id)
							} else {
								selectedAssets.assets = selectedAssets.assets.filter(id => id !== asset.asset_id)
							}
						}"

					/>
					<img
							:src="asset.thumbnail_url"
							:alt="`Asset ${index + 1}`"
							class="size-32 object-cover rounded-md"
						/>
				</div>
			</div>
			<p v-if="!props.assets.length">No assets available.</p>
		</template>

		<template #footer>
			<div class="flex justify-end gap-2">
				<UButton color="neutral" variant="outline" type="button" @click="emit('cancel')">Cancel</UButton>
				<UButton type="button" @click="saveAssets">Save Assets</UButton>
			</div>
		</template>
	</UModal>
</template>
