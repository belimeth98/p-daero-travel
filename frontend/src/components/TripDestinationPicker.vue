<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api/client.js'

const props = defineProps({ cities: { type: Array, default: () => [] }, disabled: Boolean })
const emit = defineEmits(['pick'])
const cityId = ref(props.cities[0]?.city_id ?? '')
const search = ref('')
const activeSearch = ref('')
const places = ref([])
const loading = ref(false)
const error = ref('')
const page = ref(1), count = ref(0), hasNext = ref(false), hasPrevious = ref(false)
const retryPage = ref(1)
let controller

function find() {
  activeSearch.value = search.value.trim()
  page.value = 1
  count.value = 0
  hasNext.value = hasPrevious.value = false
  places.value = []
  return load(1)
}

async function load(number = 1) {
  controller?.abort()
  error.value = ''
  if (!cityId.value) {
    places.value = []
    count.value = 0
    hasNext.value = hasPrevious.value = false
    loading.value = false
    return
  }
  const request = (controller = new AbortController())
  retryPage.value = number
  loading.value = true
  try {
    const params = { city_id: cityId.value, page: number, page_size: 10 }
    if (activeSearch.value) params.search = activeSearch.value
    const { data } = await api.get('destinations/', { params, signal: request.signal })
    if (request.signal.aborted) return
    places.value = data.results ?? []
    count.value = data.count ?? places.value.length
    page.value = number
    hasNext.value = Boolean(data.next)
    hasPrevious.value = Boolean(data.previous)
  } catch {
    if (!request.signal.aborted) error.value = '관광지를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

watch(cityId, find, { immediate: true })
watch(() => props.cities.map(city => city.city_id).join(','), () => {
  if (!props.cities.some(city => city.city_id === cityId.value)) cityId.value = props.cities[0]?.city_id ?? ''
})
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <div :aria-busy="loading">
    <h2>관광지</h2>
    <p class="small text-secondary">방문 도시의 관광지를 찾아 일정에 추가해 보세요.</p>
    <form class="d-flex flex-wrap gap-2 mb-3" @submit.prevent="find">
      <select v-model="cityId" class="form-select w-auto" aria-label="도시">
        <option v-for="city in cities" :key="city.city_id" :value="city.city_id">{{ city.name_ko || city.city_name || `도시 ${city.city_id}` }}</option>
      </select>
      <input v-model="search" class="form-control w-auto flex-grow-1" maxlength="200" placeholder="장소명·주소" aria-label="장소 검색" />
      <button class="btn btn-outline-secondary" :disabled="loading || !cityId">찾기</button>
    </form>
    <p v-if="loading" class="text-secondary" role="status">불러오는 중…</p>
    <div v-else-if="error" class="alert alert-warning" role="alert">
      <p class="mb-2">{{ error }}</p>
      <button type="button" class="btn btn-sm btn-outline-secondary" @click="load(retryPage)">다시 시도</button>
    </div>
    <p v-else-if="!places.length" class="text-secondary" role="status">조건에 맞는 관광지가 없어요.</p>
    <template v-else>
      <p class="small text-secondary" role="status">검색 결과 {{ count }}개 · {{ page }} / {{ Math.ceil(count / 10) }}쪽</p>
      <ul class="list-unstyled mb-0 d-grid gap-2">
        <li v-for="place in places" :key="place.id" class="border rounded p-3 d-flex justify-content-between align-items-center gap-2">
          <div class="min-w-0">
            <strong>{{ place.name }}</strong>
            <small class="d-block text-secondary">{{ place.address || place.city_name }}</small>
          </div>
          <button type="button" class="btn btn-outline-secondary btn-sm text-nowrap" :disabled="disabled || !place.city_id" @click="emit('pick', place)">일정에 추가</button>
        </li>
      </ul>
    </template>
    <nav v-if="count > 10" class="d-flex flex-wrap align-items-center justify-content-center gap-3 mt-3" aria-label="관광지 목록 페이지">
      <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="loading || !hasPrevious" @click="load(page - 1)">이전</button>
      <span class="small" aria-live="polite">{{ page }} / {{ Math.ceil(count / 10) }}</span>
      <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="loading || !hasNext" @click="load(page + 1)">다음</button>
    </nav>
  </div>
</template>
