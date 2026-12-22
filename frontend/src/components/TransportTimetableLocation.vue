<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import TransportAddressSearch from './TransportAddressSearch.vue'
import { searchTimetableStops } from '../api/transport.js'
import { isAddressSelected, selectTimetableStop } from '../api/transportAddress.js'

const props = defineProps({ label: { type: String, required: true }, mode: { type: String, required: true }, codeLabel: String })
const place = defineModel({ type: Object, required: true })
const stops = ref([]), pending = ref(false), error = ref(''), notice = ref('')
const stopLabel = computed(() => ({ RAIL: '열차역', BUS: '버스터미널', FLIGHT: '공항' })[props.mode] || '정류장')
const lookupKey = computed(() => isAddressSelected(place.value)
  ? `${props.mode}:${place.value.searchText}:${place.value.latitude}:${place.value.longitude}` : '')
let request = null
let serial = 0
const serviceLabels = { TAGO_TRAIN: '열차', TAGO_EXPRESS_BUS: '고속버스', TAGO_INTERCITY_BUS: '시외버스', TAGO_DOMESTIC_FLIGHT: '국내항공' }

function cancel() { serial++; request?.abort(); request = null; pending.value = false }
function clearStop() {
  place.value = { ...place.value, name: place.value.addressName || place.value.name,
    externalId: '', tagoProvider: '', timetableMode: '', stationAddress: '' }
}
function choose(stop) {
  try { place.value = selectTimetableStop(place.value, stop, props.mode) }
  catch (e) { error.value = e.message }
}
async function lookup() {
  cancel()
  stops.value = []
  error.value = ''
  notice.value = ''
  clearStop()
  if (!lookupKey.value) return
  const id = serial
  const key = lookupKey.value
  const controller = new AbortController()
  request = controller
  pending.value = true
  try {
    const data = await searchTimetableStops(props.mode,
      { latitude: place.value.latitude, longitude: place.value.longitude }, controller.signal)
    if (id !== serial || key !== lookupKey.value || controller.signal.aborted) return
    stops.value = data.results
    if (stops.value.length) {
      choose(stops.value[0])
      notice.value = `검색된 후보 중 가까운 ${stopLabel.value}을 연결했어요. 다른 곳으로 바꿀 수 있어요.`
    } else notice.value = `주변에서 TAGO 코드가 확인된 ${stopLabel.value}을 찾지 못했어요. 이용할 ${stopLabel.value} 이름으로 주소를 다시 검색해 주세요.`
    if (data.warnings?.includes('TAGO_PARTIAL_LOOKUP')) notice.value += ' 일부 시간표 정보를 불러오지 못했어요.'
  } catch (e) {
    if (id !== serial || controller.signal.aborted) return
    error.value = e.response?.status === 429 ? '검색 요청이 많아요. 잠시 후 다시 찾아 주세요.'
      : e.response?.status === 401 ? '로그인 후 주소를 검색해 주세요.'
      : `${stopLabel.value} 정보를 불러오지 못했어요. 잠시 후 다시 찾아 주세요.`
  } finally { if (id === serial) pending.value = false }
}
watch(lookupKey, lookup, { immediate: true })
onBeforeUnmount(cancel)
function distance(value) { return value < 1000 ? `${value}m` : `${(value / 1000).toFixed(1)}km` }
function hasMultipleCodes(stop) {
  return stops.value.filter(item => item.name === stop.name && item.service_provider === stop.service_provider).length > 1
}
</script>

<template>
  <div class="d-grid gap-3">
    <TransportAddressSearch v-model="place" :label="label" stop :hide-summary="!!place.externalId" />
    <p v-if="pending" class="small text-secondary mb-0" role="status">주변 {{ stopLabel }}을 찾고 있어요…</p>
    <div v-if="place.externalId" class="linked-stop" role="status">
      <span class="small text-secondary d-block">{{ label }} {{ stopLabel }}</span>
      <strong class="h5 d-block mb-0">{{ place.name }}</strong>
      <span v-if="place.stationAddress" class="small d-block">{{ place.stationAddress }}</span>
    </div>
    <p v-if="notice" class="small text-secondary mb-0" role="status">{{ notice }}</p>
    <div v-if="stops.length > 1" class="d-grid gap-2" :aria-label="`${label} ${stopLabel} 후보`">
      <button v-for="stop in stops" :key="`${stop.service_provider}:${stop.external_id}`" type="button"
        class="btn btn-outline-secondary text-start" :class="{ 'selected-stop': place.externalId === stop.external_id && place.tagoProvider === stop.service_provider }"
        :aria-pressed="place.externalId === stop.external_id && place.tagoProvider === stop.service_provider" @click="choose(stop)">
        <strong>{{ stop.name }}</strong> <span class="small">{{ serviceLabels[stop.service_provider] }}<template v-if="hasMultipleCodes(stop)"> · 코드 {{ stop.external_id }}</template> · 직선거리 약 {{ distance(stop.distance_m) }}</span>
      </button>
    </div>
    <details v-if="place.externalId" class="small">
      <summary>상세정보</summary>
      <dl class="mb-0 mt-2">
        <dt>TAGO {{ codeLabel }} (자동 입력)</dt>
        <dd class="mb-0">{{ place.externalId }}</dd>
      </dl>
    </details>
    <p v-if="error" class="small text-danger mb-0" role="alert">{{ error }}</p>
    <button v-if="error && lookupKey" type="button" class="btn btn-outline-secondary" :disabled="pending" @click="lookup">{{ stopLabel }} 다시 찾기</button>
    <p v-if="place.externalId" class="small text-secondary mb-0">시간표는 선택한 {{ stopLabel }} 사이의 운행편이에요. 주소에서 {{ stopLabel }}까지 이동은 포함하지 않아요.</p>
  </div>
</template>

<style scoped>
.selected-stop { background: var(--accent); border-color: var(--primary); }
.linked-stop { overflow-wrap: anywhere; padding: .75rem; background: var(--accent); border-radius: .5rem; }
</style>
