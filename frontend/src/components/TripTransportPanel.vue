<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import TransportLocationFields from './TransportLocationFields.vue'
import TransportResults from './TransportResults.vue'
import { roadModes, travelModes, timetableModes, transportCost, transportDistance, transportDuration, transportMode } from '../api/transport.js'
import {
  buildSegmentOverrides, needsRoutePlanRefresh, saveTripRoute, searchTripRoutes, tripRouteError, verifyRouteVersion,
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

const roadModeCodes = Object.keys({ ...roadModes, ...travelModes })
const emptyLocation = (name) => ({ name, latitude: '', longitude: '', externalId: '' })
const draft = reactive({
  mode: (!props.from.destination_id || !props.to.destination_id)
    && roadModeCodes.some(mode => !props.trip.allowed_modes?.length || props.trip.allowed_modes.includes(mode))
    ? 'COORDINATE' : '',
  origin: emptyLocation(props.from.title),
  destination: emptyLocation(props.to.title),
  departure: '',
})
const expanded = ref(false)
const pending = ref(false)
const error = ref('')
const result = ref(null)
const selectedId = ref('')
const saving = ref(false)
const saveNotice = ref('')
const allowedModes = computed(() => props.trip.allowed_modes ?? [])
const allows = (mode) => !allowedModes.value.length || allowedModes.value.includes(mode)
const hasRoadModes = computed(() => roadModeCodes.some(allows))
const allowedTimetables = computed(() => Object.entries(timetableModes).filter(([mode]) => allows(mode)))
const timetable = computed(() => timetableModes[draft.mode])
let disposed = false
let searched
onBeforeUnmount(() => {
  disposed = true
  if (saving.value) emit('saving', false)
})

function clearComparison() {
  searched = null
  result.value = null
  selectedId.value = ''
}

watch([draft, () => props.trip.plan_version], () => {
  clearComparison()
  error.value = ''
})

async function compare() {
  if (pending.value || saving.value || props.disabled) return
  pending.value = true
  error.value = ''
  saveNotice.value = ''
  clearComparison()
  const version = props.trip.plan_version
  try {
    const query = buildSegmentOverrides(draft, props.from, allowedModes.value)
    const data = { from_itinerary_id: props.from.id, to_itinerary_id: props.to.id, ...(query && { query }) }
    const response = await searchTripRoutes(props.trip.id, version, data)
    if (disposed || props.trip.plan_version !== version) return
    verifyRouteVersion(response, version)
    searched = { version, data }
    result.value = response
  } catch (e) {
    if (disposed || props.trip.plan_version !== version) return
    if (e.response?.status === 401) emit('session-expired')
    if (needsRoutePlanRefresh(e)) emit('reload-needed')
    error.value = tripRouteError(e)
  } finally {
    pending.value = false
  }
}

async function save() {
  if (pending.value || saving.value || props.disabled || searched?.version !== props.trip.plan_version) return
  const option = result.value?.options.find((item) => item.option_id === selectedId.value)
  if (option?.selection_allowed !== true) return
  const { version, data } = searched
  const tripId = props.trip.id
  saving.value = true
  error.value = ''
  saveNotice.value = ''
  emit('saving', true)
  try {
    const segment = await saveTripRoute(tripId, version, data, option.option_id)
    if (disposed || props.trip.plan_version !== version) return
    clearComparison()
    saveNotice.value = '이동 구간을 여행 일정에 저장했어요.'
    emit('saved', { tripId, version, segment })
  } catch (e) {
    if (disposed || props.trip.plan_version !== version) return
    if (e.response?.status === 401) emit('session-expired')
    const needsRefresh = needsRoutePlanRefresh(e, true)
    if (needsRefresh || e.response?.status === 409) clearComparison()
    if (needsRefresh) emit('reload-needed')
    error.value = tripRouteError(e, true)
  } finally {
    saving.value = false
    if (!disposed) emit('saving', false)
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
        · 비용 {{ transportCost(segment, segment.mode) }}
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

  <div v-show="expanded" id="trip-segment-compare" class="mt-3">
    <p v-if="segment && segment.status === 'UNVERIFIED'" class="small text-secondary">
      교통편은 저장됐어요. 공급원에서 저장할 수 있는 정보만 표시돼요.
    </p>
    <form :aria-busy="pending" @submit.prevent="compare">
      <fieldset class="d-grid gap-3" :disabled="pending || saving || disabled">
        <label class="d-grid gap-1">조회할 위치
          <select v-model="draft.mode" class="form-select">
            <option value="">일정에 등록된 위치</option>
            <option v-if="hasRoadModes" value="COORDINATE">주소로 위치 선택</option>
            <option v-for="[mode, item] in allowedTimetables" :key="mode" :value="mode">{{ item.label }} 시간표</option>
          </select>
        </label>
        <p v-if="!draft.mode && hasRoadModes" class="small text-secondary mb-0">
          일정 위치가 같거나 장소 위치가 비어 있으면 주소로 위치를 검색해 선택해 주세요.
        </p>
        <template v-if="draft.mode">
          <TransportLocationFields v-model="draft.origin" label="출발지" :code-label="timetable?.codeLabel" :timetable-mode="draft.mode" />
          <TransportLocationFields v-model="draft.destination" label="도착지" :code-label="timetable?.codeLabel" :timetable-mode="draft.mode" />
          <label v-if="timetable && !from.end_at" class="d-grid gap-1">출발 시각 (한국 시간)
            <input v-model="draft.departure" class="form-control" type="datetime-local" required />
          </label>
        </template>
        <button type="submit" class="btn btn-primary btn-sm justify-self-start">
          <AppIcon name="search" :size="18" /> {{ pending ? '조회 중…' : '교통편 비교' }}
        </button>
      </fieldset>
    </form>
    <p v-if="error" class="alert alert-danger mt-3 mb-0" role="alert">{{ error }}</p>
    <form v-if="result" :aria-busy="saving" @submit.prevent="save">
      <fieldset :disabled="saving || disabled" aria-label="일정에 저장할 교통편">
        <TransportResults :result="result" embedded>
          <template #action="{ option }">
            <label v-if="option.selection_allowed === true" class="d-flex align-items-center gap-2 mt-2 small">
              <input v-model="selectedId" type="radio" name="trip-route-option" :value="option.option_id" class="form-check-input mt-0" />
              {{ transportMode(option) }} 선택
            </label>
            <p v-else class="small text-secondary mt-2 mb-0">이 후보는 저장할 수 없어요.</p>
          </template>
        </TransportResults>
        <button v-if="result.options.some((option) => option.selection_allowed === true)" type="submit" class="btn btn-primary btn-sm"
          :disabled="!selectedId || saving || disabled">{{ saving ? '저장 중…' : '선택한 교통편 저장' }}</button>
      </fieldset>
    </form>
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
</style>
