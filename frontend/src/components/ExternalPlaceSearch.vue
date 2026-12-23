<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { tripError, writeTrip } from '../api/trips.js'

// Live Kakao / Google results for places the catalog lacks. Names and addresses are only shown here.
const props = defineProps({
  tripId: { type: Number, required: true },
  cityId: { type: Number, default: null },
  countryCode: { type: String, default: '' },
  query: { type: String, default: '' },
  selected: { type: Object, default: null },
})
const emit = defineEmits(['select', 'clear'])

const provider = computed(() => props.countryCode === 'KR' ? '카카오맵' : 'Google Maps')
const term = computed(() => props.query.trim())
const results = ref([]), searched = ref(''), searching = ref(false), error = ref('')
let request = 0

function reset() {
  ++request
  results.value = []; searched.value = ''; searching.value = false; error.value = ''
}
watch(() => [props.cityId, props.query], reset)
onBeforeUnmount(reset)

async function search() {
  const current = ++request
  const query = term.value
  searching.value = true
  error.value = ''
  results.value = []
  try {
    const { data } = await writeTrip('post', `trips/${props.tripId}/place-lookup/`, { data: { city_id: props.cityId, query } })
    if (current !== request) return
    results.value = data.results
    searched.value = query
  } catch (e) {
    if (current === request) error.value = tripError(e)
  } finally {
    if (current === request) searching.value = false
  }
}
</script>

<template>
  <div class="d-grid gap-2" :aria-busy="searching">
    <div v-if="selected" class="border rounded p-3 d-grid gap-2" aria-label="선택한 외부 장소">
      <div class="place-description">
        <span class="small text-secondary d-block">{{ provider }}에서 선택한 장소</span>
        <strong class="d-block">{{ selected.name }}</strong>
        <small class="d-block text-secondary">일정에는 직접 입력한 이름과 장소 연결 정보만 저장돼요.</small>
      </div>
      <div><button type="button" class="btn btn-sm btn-outline-secondary" @click="emit('clear')">연결 해제</button></div>
    </div>
    <template v-else>
      <p class="small text-secondary mb-0">목록에 없나요? 위 검색어로 {{ provider }}에서 찾을 수 있어요.</p>
      <button type="button" class="btn btn-outline-secondary" :disabled="!cityId || term.length < 2 || searching" @click="search">
        {{ searching ? '찾는 중…' : `${provider}에서 찾기` }}
      </button>
      <p v-if="error" class="text-danger small mb-0" role="alert">{{ error }}</p>
      <p v-else-if="searched && !results.length" class="text-secondary small mb-0" role="status">{{ provider }}에도 없어요. 장소 이름만 적어 저장할 수 있어요.</p>
      <ul v-if="results.length" class="list-unstyled d-grid gap-2 mb-0" :aria-label="`${provider} 검색 결과`">
        <li v-for="place in results" :key="place.id" class="border rounded p-3 d-flex justify-content-between align-items-center gap-2">
          <span class="place-description">
            <strong class="d-block">{{ place.name }}</strong>
            <small class="d-block">{{ place.address }}</small>
            <a :href="place.map_url" target="_blank" rel="noopener noreferrer" class="small">지도에서 확인 ↗</a>
            <small v-for="row in place.attributions" :key="row.provider" class="d-block text-secondary">{{ row.provider }}</small>
          </span>
          <button type="button" class="btn btn-sm btn-outline-secondary text-nowrap"
            @click="emit('select', { id: place.id, query: searched, name: place.name })">선택</button>
        </li>
      </ul>
      <small v-if="results.length" class="text-secondary" translate="no">{{ provider }}</small>
    </template>
  </div>
</template>
