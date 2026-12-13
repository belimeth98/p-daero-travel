<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { api } from '../api/client.js'
import { isProtectedItinerary, itineraryKinds, itineraryStatuses, tripError } from '../api/trips.js'
import { rows } from '../api/viewHelpers.js'

const props = defineProps({
  trip: { type: Object, required: true },
  items: { type: Array, required: true },
  item: { type: Object, default: null },
  destination: { type: Object, default: null },
  initialDay: { type: Number, default: 1 },
  saving: Boolean,
  error: String,
  conflict: Boolean,
})
const emit = defineEmits(['save', 'close', 'reload'])
const original = props.item
const startDay = original?.day_index ?? props.initialDay
const nextOrder = (day) => Math.max(0, ...props.items.filter((item) => item.day_index === day).map((item) => item.sort_order)) + 1
const draft = reactive({
  visit: original ? original.trip_city_id ?? ''
    : props.trip.cities.find(({ city_id }) => city_id === props.destination?.city_id)?.id ?? props.trip.cities[0]?.id ?? '',
  title: original?.title ?? '',
  kind: original?.kind ?? 'VISIT',
  day_index: startDay,
  end_day_index: original?.end_day_index ?? startDay,
  sort_order: original?.sort_order ?? nextOrder(startDay),
  local_start_time: original?.local_start_time ?? '',
  local_end_time: original?.local_end_time ?? '',
  start_utc_offset_minutes: original?.start_utc_offset_minutes ?? '',
  end_utc_offset_minutes: original?.end_utc_offset_minutes ?? '',
  status: original?.status ?? 'PLANNED',
  is_fixed: original?.is_fixed ?? false,
  private_note: original?.private_note ?? '',
})
const confirmed = ref(false)
const duplicateConfirmed = ref(false)
const destinationId = ref(props.destination?.id ?? original?.destination_id ?? null)
const places = ref(props.destination ? [props.destination] : [])
const placeSearch = ref('')
const searchingPlaces = ref(false)
const searchedPlaces = ref(false)
const placeError = ref('')
let placeRequest = 0
const visit = computed(() => props.trip.cities.find(({ id }) => id === draft.visit))
const cityId = computed(() => visit.value?.city_id ?? original?.city_id)
const linkedPlace = computed(() => places.value.find(({ id }) => id === destinationId.value))
const duplicate = computed(() => !!destinationId.value && destinationId.value !== original?.destination_id
  && props.items.some((item) => item.id !== original?.id && item.destination_id === destinationId.value))
const zone = computed(() => visit.value?.city_id === original?.city_id
  ? original?.start_timezone : visit.value?.timezone ?? original?.start_timezone)
const optional = (value) => value === '' ? null : value
const changes = computed(() => {
  const { visit: visitId, ...values } = draft
  const payload = {
    ...values,
    ...(values.title.trim() || !destinationId.value ? { title: values.title.trim() } : {}),
    city_id: cityId.value,
    destination_id: destinationId.value,
    trip_city_id: optional(visitId),
    private_note: optional(values.private_note),
    local_start_time: optional(values.local_start_time),
    local_end_time: optional(values.local_end_time),
    start_utc_offset_minutes: optional(values.start_utc_offset_minutes),
    end_utc_offset_minutes: optional(values.end_utc_offset_minutes),
  }
  return original
    ? Object.fromEntries(Object.entries(payload).filter(([key, value]) => value !== original[key]))
    : payload
})
const confirmationNeeded = computed(() => isProtectedItinerary(original) &&
  Object.keys(changes.value).some((key) => key !== 'is_fixed' && key !== 'status'))

watch(() => draft.day_index, (day, previous) => {
  if (draft.end_day_index === previous) draft.end_day_index = day
  if (!original && draft.sort_order === nextOrder(previous)) draft.sort_order = nextOrder(day)
})
watch(cityId, () => {
  placeRequest++
  places.value = []
  destinationId.value = null
  duplicateConfirmed.value = false
  searchingPlaces.value = false
  searchedPlaces.value = false
  placeError.value = ''
})
watch(destinationId, () => { duplicateConfirmed.value = false })

async function findPlaces() {
  if (!cityId.value || props.saving || searchingPlaces.value) return
  const request = ++placeRequest
  searchingPlaces.value = true
  searchedPlaces.value = false
  placeError.value = ''
  try {
    const { data } = await api.get('destinations/', { params: { city_id: cityId.value, search: placeSearch.value.trim(), page_size: 20 } })
    if (request !== placeRequest) return
    const selected = linkedPlace.value
    places.value = rows(data)
    searchedPlaces.value = !places.value.length
    if (selected && !places.value.some(({ id }) => id === selected.id)) places.value.unshift(selected)
  } catch (e) {
    if (request === placeRequest) placeError.value = tripError(e)
  } finally {
    if (request === placeRequest) searchingPlaces.value = false
  }
}

function submit() {
  if (props.saving || props.conflict || (confirmationNeeded.value && !confirmed.value) || (duplicate.value && !duplicateConfirmed.value)) return
  if (original && !Object.keys(changes.value).length) {
    emit('close')
    return
  }
  emit('save', { ...changes.value, ...(confirmationNeeded.value ? { confirm: true } : {}) })
}
</script>

<template>
  <form class="d-grid gap-3" :aria-busy="saving" @submit.prevent="submit">
    <h3 class="mb-0">{{ item ? '일정 수정' : '일정 추가' }}</h3>
    <p v-if="error" class="alert alert-danger mb-0" role="alert">{{ error }}</p>
    <button v-if="conflict" type="button" class="btn btn-outline-secondary" @click="emit('reload')">최신 정보 불러오기</button>
    <fieldset class="d-grid gap-3" :disabled="saving || conflict">
      <label class="d-grid gap-1">일정 이름
        <input v-model="draft.title" class="form-control" :required="!destinationId" maxlength="200"
          :placeholder="destinationId ? '관광지 이름으로 저장' : undefined" />
      </label>
      <fieldset class="d-grid gap-2">
        <legend class="h6 mb-0">관광지 연결</legend>
        <div class="d-flex flex-wrap gap-2 mt-2">
          <input v-model="placeSearch" class="form-control flex-fill w-auto" aria-label="이 도시의 관광지 검색"
            placeholder="관광지 이름" maxlength="200" @keydown.enter.prevent="findPlaces" />
          <button type="button" class="btn btn-outline-secondary" :disabled="!cityId || searchingPlaces"
            @click="findPlaces">{{ searchingPlaces ? '검색 중…' : '검색' }}</button>
        </div>
        <p v-if="placeError" class="text-danger small mb-0" role="alert">{{ placeError }}</p>
        <p v-else-if="searchedPlaces" class="text-secondary small mb-0" role="status">검색 결과가 없어요.</p>
        <select v-model="destinationId" class="form-select" aria-label="연결할 관광지">
          <option :value="null">관광지 선택 안 함</option>
          <option v-if="destinationId && !linkedPlace" :value="destinationId">기존에 연결된 관광지</option>
          <option v-for="place in places" :key="place.id" :value="place.id">{{ place.name }}</option>
        </select>
        <label v-if="duplicate" class="d-flex align-items-center gap-2">
          <input v-model="duplicateConfirmed" class="form-check-input" type="checkbox" required />
          같은 관광지를 일정에 다시 추가할게요.
        </label>
      </fieldset>
      <label class="d-grid gap-1">일정 도시
        <select v-model="draft.visit" class="form-select">
          <option v-if="item && item.trip_city_id == null" value="">기존 일정 도시</option>
          <option v-for="city in trip.cities" :key="city.id" :value="city.id">
            {{ city.visit_order }}. {{ city.name_ko }} ({{ city.timezone }})
          </option>
        </select>
      </label>
      <label class="d-grid gap-1">유형
        <select v-model="draft.kind" class="form-select">
          <option v-for="(label, code) in itineraryKinds" :key="code" :value="code">{{ label }}</option>
        </select>
      </label>
      <div class="row g-2">
        <label class="col-6">시작 일차
          <input v-model="draft.day_index" class="form-control" type="number" min="1" :max="trip.duration_days" required />
        </label>
        <label class="col-6">종료 일차
          <input v-model="draft.end_day_index" class="form-control" type="number" :min="draft.day_index || 1" :max="trip.duration_days" required />
        </label>
        <label class="col-6">현지 시작 시각
          <input v-model="draft.local_start_time" class="form-control" type="time" step="any" />
        </label>
        <label class="col-6">현지 종료 시각
          <input v-model="draft.local_end_time" class="form-control" type="time" step="any" />
        </label>
      </div>
      <p v-if="zone" class="small text-secondary mb-0">시간대 {{ zone }}</p>
      <details>
        <summary>UTC 오프셋 설정 (분)</summary>
        <div class="row g-2 mt-1">
          <label class="col-6">시작 오프셋
            <input v-model="draft.start_utc_offset_minutes" class="form-control" type="number" min="-840" max="840" />
          </label>
          <label class="col-6">종료 오프셋
            <input v-model="draft.end_utc_offset_minutes" class="form-control" type="number" min="-840" max="840" />
          </label>
        </div>
      </details>
      <div class="row g-2">
        <label class="col-6">일차 내 순서
          <input v-model="draft.sort_order" class="form-control" type="number" min="1" max="2147483647" required />
        </label>
        <label class="col-6">방문 상태
          <select v-model="draft.status" class="form-select">
            <option v-for="(label, code) in itineraryStatuses" :key="code" :value="code">{{ label }}</option>
          </select>
        </label>
      </div>
      <label class="d-grid gap-1">메모 (선택)
        <textarea v-model="draft.private_note" class="form-control" rows="2"></textarea>
      </label>
      <label class="d-flex align-items-center gap-2"><input v-model="draft.is_fixed" class="form-check-input" type="checkbox" /> 일정 고정</label>
      <label v-if="confirmationNeeded" class="d-flex align-items-center gap-2">
        <input v-model="confirmed" class="form-check-input" type="checkbox" required /> 고정 또는 방문 완료 일정의 변경을 확인했어요.
      </label>
    </fieldset>
    <div class="d-flex justify-content-end flex-wrap gap-2">
      <button type="button" class="btn btn-outline-secondary" :disabled="saving" @click="emit('close')">취소</button>
      <button class="btn btn-primary" :disabled="saving || conflict || (confirmationNeeded && !confirmed) || (duplicate && !duplicateConfirmed)">
        {{ saving ? '저장 중…' : '일정 저장' }}
      </button>
    </div>
  </form>
</template>
