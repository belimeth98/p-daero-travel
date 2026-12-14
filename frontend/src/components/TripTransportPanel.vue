<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import TransportLocationFields from './TransportLocationFields.vue'
import TransportResults from './TransportResults.vue'
import { roadModes, timetableModes } from '../api/transport.js'
import { buildSegmentOverrides, searchTripRoutes, tripRouteError } from '../api/tripTransport.js'

const props = defineProps({
  trip: { type: Object, required: true },
  from: { type: Object, required: true },
  to: { type: Object, required: true },
  disabled: Boolean,
})
const emit = defineEmits(['session-expired', 'plan-conflict'])

const emptyLocation = (name) => ({ name, latitude: '', longitude: '', externalId: '' })
const draft = reactive({
  mode: '',
  origin: emptyLocation(props.from.title),
  destination: emptyLocation(props.to.title),
  departure: '',
})
const expanded = ref(false)
const pending = ref(false)
const error = ref('')
const result = ref(null)
const allowedModes = computed(() => props.trip.allowed_modes ?? [])
const allows = (mode) => !allowedModes.value.length || allowedModes.value.includes(mode)
const hasRoadModes = computed(() => Object.keys(roadModes).some(allows))
const allowedTimetables = computed(() => Object.entries(timetableModes).filter(([mode]) => allows(mode)))
const timetable = computed(() => timetableModes[draft.mode])
let disposed = false
onBeforeUnmount(() => { disposed = true })

watch([draft, () => props.trip.plan_version], () => {
  result.value = null
  error.value = ''
})

async function compare() {
  if (pending.value || props.disabled) return
  pending.value = true
  error.value = ''
  result.value = null
  const version = props.trip.plan_version
  try {
    const query = buildSegmentOverrides(draft, props.from, allowedModes.value)
    const data = { from_itinerary_id: props.from.id, to_itinerary_id: props.to.id, ...(query && { query }) }
    const response = await searchTripRoutes(props.trip.id, version, data)
    if (!disposed && props.trip.plan_version === version) result.value = response
  } catch (e) {
    if (disposed || props.trip.plan_version !== version) return
    if (e.response?.status === 401) emit('session-expired')
    if (e.response?.status === 409) emit('plan-conflict')
    error.value = tripRouteError(e)
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <button type="button" class="segment-toggle" :aria-expanded="expanded" aria-controls="trip-segment-compare"
    @click="expanded = !expanded">
    <span class="segment-icon"><AppIcon name="train" :size="23" /></span>
    <span class="flex-fill">
      <strong class="d-block">이전 일정 → 현재 일정 이동</strong>
      <small class="text-secondary">{{ from.title }} → {{ to.title }}</small>
    </span>
    <span class="segment-chevron" aria-hidden="true">{{ expanded ? '⌄' : '›' }}</span>
  </button>

  <div v-show="expanded" id="trip-segment-compare" class="mt-3">
    <form :aria-busy="pending" @submit.prevent="compare">
      <fieldset class="d-grid gap-3" :disabled="pending || disabled">
        <label class="d-grid gap-1">조회할 위치
          <select v-model="draft.mode" class="form-select">
            <option value="">일정에 등록된 위치</option>
            <option v-if="hasRoadModes" value="COORDINATE">위도·경도 직접 입력</option>
            <option v-for="[mode, item] in allowedTimetables" :key="mode" :value="mode">{{ item.label }} 시간표</option>
          </select>
        </label>
        <p v-if="!draft.mode && hasRoadModes" class="small text-secondary mb-0">
          일정 위치가 같거나 장소 위치가 비어 있으면 위도·경도를 직접 입력해 주세요.
        </p>
        <template v-if="draft.mode">
          <TransportLocationFields v-model="draft.origin" label="출발지" :code-label="timetable?.codeLabel" />
          <TransportLocationFields v-model="draft.destination" label="도착지" :code-label="timetable?.codeLabel" />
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
    <TransportResults v-if="result" :result="result" embedded />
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
