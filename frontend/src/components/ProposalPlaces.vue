<script setup>
import { computed, ref, watch } from 'vue'
import { allRows, serviceMessage } from '../api/viewHelpers.js'

const props = defineProps({ cities: { type: Array, required: true } })
const selected = defineModel({ type: Array, required: true })
const cityId = ref('')
const placeId = ref('')
const places = ref([])
const loading = ref(false)
const error = ref('')
const available = computed(() => places.value.filter((place) => !selected.value.some(({ id }) => id === place.id)))

watch(cityId, async (id, _, onCleanup) => {
  places.value = []
  placeId.value = ''
  error.value = ''
  loading.value = Boolean(id)
  if (!id) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  try {
    const result = await allRows('destinations/', { params: { city_id: id }, signal: request.signal })
    if (!request.signal.aborted) places.value = result
  } catch (e) {
    if (!request.signal.aborted) error.value = serviceMessage(e)
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
})

function addPlace() {
  const place = available.value.find(({ id }) => id === placeId.value)
  if (!place || selected.value.length >= 12) return
  selected.value = [...selected.value, { id: place.id, name: place.name }]
  placeId.value = ''
}
</script>

<template>
  <details v-if="props.cities.length">
    <summary>필수 방문지{{ selected.length ? ` ${selected.length}곳` : '' }}</summary>
    <div class="d-grid gap-2 mt-2">
      <label class="d-grid gap-1">방문 도시
        <select v-model="cityId" class="form-select">
          <option value="">도시 선택</option>
          <option v-for="city in cities" :key="city.city_id" :value="city.city_id">{{ city.name_ko }}</option>
        </select>
      </label>
      <p v-if="loading" class="small mb-0" role="status">관광지를 불러오고 있어요…</p>
      <p v-else-if="error" class="small mb-0" role="alert">{{ error }}</p>
      <div v-else-if="cityId && available.length" class="d-flex flex-wrap gap-2 align-items-end">
        <label class="d-grid gap-1 flex-fill">관광지
          <select v-model="placeId" class="form-select">
            <option value="">관광지 선택</option>
            <option v-for="place in available" :key="place.id" :value="place.id">{{ place.name }}</option>
          </select>
        </label>
        <button type="button" class="btn btn-outline-secondary" :disabled="!placeId || selected.length >= 12" @click="addPlace">추가</button>
      </div>
      <p v-else-if="cityId" class="small text-secondary mb-0">추가할 관광지가 없어요.</p>
      <ul v-if="selected.length" class="list-unstyled mb-0">
        <li v-for="place in selected" :key="place.id" class="d-flex gap-2 align-items-center mb-1">
          {{ place.name }}
          <button type="button" class="btn btn-outline-secondary btn-sm" :aria-label="`${place.name} 제외`"
            @click="selected = selected.filter(({ id }) => id !== place.id)">제외</button>
        </li>
      </ul>
    </div>
  </details>
</template>
