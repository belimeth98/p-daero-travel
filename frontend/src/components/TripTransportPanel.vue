<script setup>
import { amount } from '../api/viewHelpers.js'
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import KakaoMapFrame from './KakaoMapFrame.vue'
import { readSegmentDirections, segmentUsesGoogle } from '../api/tripDirections.js'
import { modeLabels, transportDistance, transportDuration, transportMode, unifiedMode } from '../api/transport.js'
import {
  buildManualRoute, needsRoutePlanRefresh, saveTripRoute, tripRouteError,
} from '../api/tripTransport.js'

const props = defineProps({
  trip: { type: Object, required: true },
  from: { type: Object, required: true },
  to: { type: Object, required: true },
  segment: { type: Object, default: null },
  loadingSegment: Boolean,
  readError: { type: String, default: '' },
  disabled: Boolean,
})
const emit = defineEmits(['session-expired', 'reload-needed', 'saving', 'saved', 'retry'])

const expanded = ref(true)
const editing = ref(false)
const saving = ref(false)
const error = ref('')
const saveNotice = ref('')
const directions = ref(null)
const draft = reactive({ mode: '', duration: '', transfers: '', note: '' })
const modes = computed(() => Object.entries(modeLabels)
  .filter(([mode]) => !props.trip.allowed_modes?.length || props.trip.allowed_modes.map(unifiedMode).includes(mode)))
const directionsKey = computed(() => JSON.stringify([
  props.trip.id, props.trip.plan_version, segmentUsesGoogle(props.trip, props.from, props.to),
  props.from.id, props.from.title, props.from.city_id, props.from.google_place_id,
  props.to.id, props.to.title, props.to.city_id, props.to.google_place_id, props.trip.cities,
]))
let disposed = false
onBeforeUnmount(() => {
  disposed = true
  if (saving.value) emit('saving', false)
})

// Looked up only once the panel is opened, to spare the place search quota.
let placesKey = ''
watch([expanded, directionsKey], async () => {
  const key = directionsKey.value
  if (!expanded.value || key === placesKey) return
  placesKey = key
  directions.value = null
  const found = await readSegmentDirections(props.trip, props.from, props.to)
  if (!disposed && key === directionsKey.value) directions.value = found
}, { immediate: true })

function openForm() {
  editing.value = !editing.value
  error.value = ''
  saveNotice.value = ''
  if (!editing.value) return
  const saved = props.segment
  Object.assign(draft, {
    mode: modes.value.some(([mode]) => mode === unifiedMode(saved?.mode)) ? unifiedMode(saved.mode) : '',
    duration: saved?.duration_sec != null ? Math.ceil(saved.duration_sec / 60) : '',
    transfers: saved?.transfer_count ?? '',
    fare: saved?.amount != null ? Number(saved.amount) : '',
    note: saved?.note ?? '',
  })
}

async function save() {
  if (saving.value || props.disabled) return
  error.value = ''
  saveNotice.value = ''
  const version = props.trip.plan_version
  const tripId = props.trip.id
  try {
    const route = buildManualRoute(draft)
    saving.value = true
    emit('saving', true)
    const segment = await saveTripRoute(tripId, version, {
      from_itinerary_id: props.from.id, to_itinerary_id: props.to.id, ...route,
    })
    if (disposed || props.trip.plan_version !== version) return
    editing.value = false
    saveNotice.value = '이동 구간을 여행 일정에 저장했어요.'
    emit('saved', { tripId, version, segment })
  } catch (e) {
    if (disposed || props.trip.plan_version !== version) return
    if (e.response?.status === 401) emit('session-expired')
    if (needsRoutePlanRefresh(e, true)) emit('reload-needed')
    error.value = tripRouteError(e, true)
  } finally {
    if (saving.value) {
      saving.value = false
      if (!disposed) emit('saving', false)
    }
  }
}
</script>

<template>
  <button type="button" class="segment-toggle" :aria-expanded="expanded" aria-controls="trip-segment-compare"
    @click="expanded = !expanded">
    <span class="segment-icon"><AppIcon name="train" :size="23" /></span>
    <span class="flex-fill">
      <strong class="d-block">이전 일정 → 현재 일정 이동</strong>
      <small class="d-block text-secondary">{{ from.title }} → {{ to.title }}</small>
      <small v-if="segment?.status === 'STALE'" class="d-block text-secondary">
        {{ transportMode(segment) }} · 재조회 필요
      </small>
      <small v-else-if="segment" class="d-block text-secondary">
        {{ transportMode(segment) }} · 소요 {{ transportDuration(segment.duration_sec) }}
        <template v-if="segment.distance_m != null"> ({{ transportDistance(segment.distance_m) }})</template>
        <template v-if="segment.transfer_count != null"> · 환승 {{ segment.transfer_count }}회</template>
        <template v-if="segment.amount != null"> · 교통비 {{ amount(segment.amount, segment.currency_code) }}</template>
        <span v-if="segment.note" class="d-block">{{ segment.note }}</span>
      </small>
      <small v-else-if="loadingSegment" class="d-block text-secondary">저장된 교통편 확인 중…</small>
      <small v-else-if="!readError" class="d-block text-secondary">교통편 미선택</small>
    </span>
    <span class="segment-chevron" aria-hidden="true">{{ expanded ? '⌄' : '›' }}</span>
  </button>
  <p v-if="saveNotice" class="small mt-2 mb-0" role="status">{{ saveNotice }}</p>
  <div v-if="readError" class="mt-2 small" role="alert">
    {{ readError }}
    <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="disabled" @click="emit('retry')">다시 불러오기</button>
  </div>

  <div v-if="expanded" id="trip-segment-compare" class="mt-3">
    <p v-if="!directions" class="small text-secondary" role="status">장소를 확인하는 중…</p>
    <div v-else-if="directions.provider === 'GOOGLE'" class="google-directions">
      <strong>Google Maps에서 교통편 확인</strong>
      <p class="small text-secondary mb-0">출발지와 도착지를 입력한 길찾기를 새 탭에서 열어요. 대중교통·도보·자동차 경로를 확인해 주세요.</p>
      <div class="small"><span class="text-secondary">출발지</span> {{ from.title }}</div>
      <div class="small"><span class="text-secondary">도착지</span> {{ to.title }}</div>
      <a :href="directions.url" target="_blank" rel="noopener noreferrer" class="btn btn-outline-secondary btn-sm justify-self-start"
        :aria-label="`${from.title}에서 ${to.title}까지 Google Maps 길찾기 새 탭에서 열기`">Google Maps 길찾기 ↗</a>
    </div>
    <template v-else>
      <p v-if="directions.unfound" class="small text-secondary" role="status">
        위치를 확인하지 못한 장소가 있어요. 지도에서 직접 검색해 주세요.
      </p>
      <KakaoMapFrame :key="directions.url" :src="directions.url" :title="`${from.title}에서 ${to.title}까지 카카오맵 길찾기`" />
    </template>

    <button type="button" class="btn btn-primary btn-sm mt-3" :aria-expanded="editing" :disabled="saving || disabled"
      @click="openForm">{{ editing ? '입력 닫기' : '교통편 직접 저장' }}</button>

    <form v-if="editing" class="mt-3" :aria-busy="saving" @submit.prevent="save">
      <fieldset class="d-grid gap-3" :disabled="saving || disabled">
        <p class="small text-secondary mb-0">확인한 내용을 직접 입력해 주세요. 교통비는 여행 날짜가 있으면 지출에도 기록돼요.</p>
        <div class="manual-fields">
          <label class="d-grid gap-1">교통수단
            <select v-model="draft.mode" class="form-select" required>
              <option disabled value="">선택해 주세요</option>
              <option v-for="[mode, label] in modes" :key="mode" :value="mode">{{ label }}</option>
            </select>
          </label>
          <label class="d-grid gap-1">소요 시간(분)
            <input v-model="draft.duration" class="form-control" type="number" min="1" max="10080" required />
          </label>
          <label class="d-grid gap-1">환승 횟수(선택)
            <input v-model="draft.transfers" class="form-control" type="number" min="0" max="99" />
          </label>
          <label class="d-grid gap-1">교통비(선택, 전체 인원)
            <input v-model="draft.fare" class="form-control" type="number" min="0" step="any" />
          </label>
        </div>
        <label class="d-grid gap-1">메모(선택)
          <input v-model="draft.note" class="form-control" maxlength="200" placeholder="202번, 오죽헌 정류장 승차" />
        </label>
        <button type="submit" class="btn btn-primary btn-sm justify-self-start">{{ saving ? '저장 중…' : '저장' }}</button>
      </fieldset>
    </form>
    <p v-if="error" class="alert alert-danger mt-3 mb-0" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.segment-toggle {
  display: flex;
  align-items: center;
  width: 100%;
  gap: .75rem;
  padding: .75rem;
  text-align: left;
  color: inherit;
  background: var(--white);
  border: 1px solid var(--line);
  border-radius: var(--radius);
}

.segment-icon {
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 2.5rem;
  height: 2.5rem;
  background: var(--soft);
  border-radius: .5rem;
}

.segment-chevron { font-size: 1.4em; }
.justify-self-start { justify-self: start; }
.google-directions {
  display: grid;
  gap: .75rem;
  padding: 1rem;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--soft);
}
.manual-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr));
  gap: 1rem;
}
</style>
