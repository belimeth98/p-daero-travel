<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api/client.js'
const props = defineProps({ cities: { type: Array, default: () => [] }, disabled: Boolean })
const emit = defineEmits(['pick'])
const cityId = ref(props.cities[0]?.city_id ?? '')
const search = ref('')
const places = ref([])
const loading = ref(false)
const error = ref('')
let controller
async function load() {
  controller?.abort()
  const request = (controller = new AbortController())
  loading.value = true
  error.value = ''
  try {
    const params = { page_size: 20 }
    if (cityId.value) params.city_id = cityId.value
    if (search.value.trim()) params.search = search.value.trim()
    const { data } = await api.get('destinations/', { params, signal: request.signal })
    if (!request.signal.aborted) places.value = data.results ?? []
  } catch {
    if (!request.signal.aborted) error.value = '관광지를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}
watch(cityId, load, { immediate: true })
onBeforeUnmount(() => controller?.abort())
</script>
<template>
  <div>
    <h2>관광지</h2>
    <p class="small text-secondary">방문 도시의 관광지를 찾아 일정에 추가해 보세요.</p>
    <form class="d-flex flex-wrap gap-2 mb-3" @submit.prevent="load">
      <select v-model="cityId" class="form-select w-auto" aria-label="도시">
        <option v-for="city in cities" :key="city.city_id" :value="city.city_id">{{ city.name_ko || city.city_name || `도시 ${city.city_id}` }}</option>
      </select>
      <input v-model="search" class="form-control w-auto flex-grow-1" maxlength="200" placeholder="장소명·주소" aria-label="장소 검색" />
      <button class="btn btn-outline-secondary" :disabled="loading">찾기</button>
    </form>
    <p v-if="loading" class="text-secondary" role="status">불러오는 중…</p>
    <p v-else-if="error" class="alert alert-warning" role="alert">{{ error }}</p>
    <p v-else-if="!places.length" class="text-secondary">조건에 맞는 관광지가 없어요.</p>
    <ul v-else class="list-unstyled mb-0 d-grid gap-2">
      <li v-for="place in places" :key="place.id" class="border rounded p-3 d-flex justify-content-between align-items-center gap-2">
        <div class="min-w-0">
          <strong>{{ place.name }}</strong>
          <small class="d-block text-secondary">{{ place.address || place.city_name }}</small>
        </div>
        <button type="button" class="btn btn-outline-secondary btn-sm text-nowrap" :disabled="disabled || !place.city_id" @click="emit('pick', place)">일정에 추가</button>
      </li>
    </ul>
  </div>
</template>
