<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api } from '../api/client.js'
import { defaultEndTime, isProtectedItinerary, itineraryKinds, itineraryStatuses, tripError } from '../api/trips.js'
import { allRows, rows } from '../api/viewHelpers.js'
import { flightEnds } from '../api/flightBooking.js'
import ExternalPlaceSearch from './ExternalPlaceSearch.vue'

const props = defineProps({
  trip: { type: Object, required: true },
  items: { type: Array, required: true },
  item: { type: Object, default: null },
  destination: { type: Object, default: null },
  flight: Boolean,
  fixed: Boolean,
  initialDay: { type: Number, default: 1 },
  initialCityId: { type: Number, default: null },
  initialTitle: { type: String, default: '' },
  flightPrefill: { type: Object, default: null },
  saving: Boolean,
  error: String,
  conflict: Boolean,
})
const emit = defineEmits(['save', 'close', 'reload'])
const advanced = ref(props.fixed)
const original = props.item
const startDay = original?.day_index ?? props.initialDay
const nextOrder = (day) => Math.max(0, ...props.items.filter((item) => item.day_index === day).map((item) => item.sort_order)) + 1
const standAloneDeparture = computed(() => props.trip.departure_city_id && !props.trip.cities.some(
  ({ city_id }) => city_id === props.trip.departure_city_id,
))
const draft = reactive({
  visit: original ? original.trip_city_id ?? ''
    : props.flight && standAloneDeparture.value ? 'departure'
    : props.trip.cities.find(({ city_id }) => city_id === (props.destination?.city_id ?? props.initialCityId))?.id ?? props.trip.cities[0]?.id ?? '',
  title: original?.title ?? props.initialTitle,
  kind: original?.kind ?? (props.flight ? 'FLIGHT' : 'VISIT'),
  day_index: startDay,
  end_day_index: original?.end_day_index ?? startDay,
  sort_order: original?.sort_order ?? nextOrder(startDay),
  local_start_time: original?.local_start_time ?? '',
  local_end_time: original?.local_end_time ?? '',
  start_utc_offset_minutes: original?.start_utc_offset_minutes ?? '',
  end_utc_offset_minutes: original?.end_utc_offset_minutes ?? '',
  status: original?.status ?? 'PLANNED',
  is_fixed: original?.is_fixed ?? (props.flight || props.fixed),
  private_note: original?.private_note ?? '',
})
const flightFields = reactive({
  arrival_city_id: original?.arrival_city_id ?? '',
  departure_airport: original?.departure_airport ?? '',
  arrival_airport: original?.arrival_airport ?? '',
  flight_number: original?.flight_number ?? '',
})
// A new flight can start from a searched or pasted booking; the user still reviews and saves it.
const prefill = !original && props.flight ? props.flightPrefill : null
if (prefill) {
  draft.visit = prefill.visit ?? draft.visit
  draft.sort_order = nextOrder(prefill.dayIndex)
  Object.assign(draft, {
    day_index: prefill.dayIndex, end_day_index: prefill.endDayIndex,
    local_start_time: prefill.startTime, local_end_time: prefill.endTime,
  })
  Object.assign(flightFields, {
    arrival_city_id: prefill.arrivalCityId ?? '', departure_airport: prefill.departureAirport,
    arrival_airport: prefill.arrivalAirport, flight_number: prefill.flightNumber,
  })
}
// A prefilled flight picks airports instead of cities: Korea on one side, the trip's cities on the other.
const ends = prefill ? flightEnds(props.trip) : null
const airportSides = computed(() => ends && [
  { field: 'departure_airport', label: '출발', korean: prefill.outbound },
  { field: 'arrival_airport', label: '도착', korean: !prefill.outbound },
].map((side) => {
  const options = side.korean ? ends.korean : ends.overseas
  const current = flightFields[side.field]
  return {
    ...side,
    // A booked airport outside the trip's cities stays selectable.
    options: !current || options.some(({ code }) => code === current) ? options : [...options, { code: current, label: current }],
  }
}))
function pickAirport(side) {
  const city = !side.korean && ends.overseas.find(({ code }) => code === flightFields[side.field])
  if (!city) return
  if (side.field === 'departure_airport') draft.visit = city.tripCityId
  else flightFields.arrival_city_id = city.cityId
}
const impliedEnd = computed(() => !props.flight && draft.local_start_time && !draft.local_end_time
  && Number(draft.end_day_index) === Number(draft.day_index) ? defaultEndTime(draft.local_start_time) : null)
const confirmed = ref(false)
const duplicateConfirmed = ref(false)
const destinationId = ref(props.destination?.id ?? original?.destination_id ?? null)
const places = ref([])
const placeSearch = ref('')
const external = ref(null)
const searchingPlaces = ref(false)
const searchedPlaces = ref(false)
const placeError = ref('')
const placePage = ref(1), placeCount = ref(0), placeNext = ref(false)
const selectedPlace = ref(props.destination ?? null)
const choosingPlace = ref(false)
const placeSearchInput = ref(null)
const changePlaceButton = ref(null)
let placeRequest = 0
let placeAbort
const linkedPlaceAbort = new AbortController()
onBeforeUnmount(() => { ++placeRequest; placeAbort?.abort(); linkedPlaceAbort.abort() })
const visit = computed(() => props.trip.cities.find(({ id }) => id === draft.visit))
const cityId = computed(() => draft.visit === 'departure' ? props.trip.departure_city_id : visit.value?.city_id ?? original?.city_id)
const flightCities = computed(() => {
  const cities = new Map(props.trip.cities.map(({ city_id, name_ko, country_code, timezone }) => [
    city_id, { id: city_id, name_ko, country_code, timezone },
  ]))
  const departureId = props.trip.departure_city_id
  if (standAloneDeparture.value) cities.set(departureId, { id: departureId, name_ko: props.trip.departure_city_name ?? '여행 출발 도시' })
  const country = cities.get(cityId.value)?.country_code
  return [...cities.values()].filter((city) => city.id !== cityId.value && (!country || city.country_code !== country))
})
const countryCode = computed(() => props.trip.cities.find(({ city_id }) => city_id === cityId.value)?.country_code ?? '')
const departureZone = computed(() => visit.value?.timezone ?? (cityId.value === original?.city_id ? original?.start_timezone : ''))
const arrivalZone = computed(() => flightCities.value.find(({ id }) => id === flightFields.arrival_city_id)?.timezone
  ?? (flightFields.arrival_city_id === original?.arrival_city_id ? original?.end_timezone : ''))
const pagePlace = computed(() => places.value.find(({ id }) => id === destinationId.value))
const linkedPlace = computed(() => pagePlace.value
  ?? (selectedPlace.value?.id === destinationId.value ? selectedPlace.value : null))
const duplicate = computed(() => !!destinationId.value && destinationId.value !== original?.destination_id
  && props.items.some((item) => item.id !== original?.id && item.destination_id === destinationId.value))
const zone = computed(() => visit.value?.city_id === original?.city_id
  ? original?.start_timezone : visit.value?.timezone ?? original?.start_timezone)
const optional = (value) => value === '' ? null : value
const changes = computed(() => {
  const { visit: visitId, title, ...values } = draft
  const normalizedTitle = title.trim()
  const payload = {
    ...values,
    ...(normalizedTitle || (!destinationId.value && !props.flight) ? { title: normalizedTitle } : {}),
    city_id: cityId.value,
    ...(props.flight ? {
      ...flightFields,
      departure_airport: flightFields.departure_airport.trim(),
      arrival_airport: flightFields.arrival_airport.trim(),
      flight_number: optional(flightFields.flight_number.trim()),
    } : { destination_id: destinationId.value }),
    trip_city_id: typeof visitId === 'number' ? visitId : null,
    ...(external.value && !destinationId.value ? { external_place: { id: external.value.id, query: external.value.query } } : {}),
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
  if (props.flight) {
    if (!flightCities.value.some(({ id }) => id === flightFields.arrival_city_id)) flightFields.arrival_city_id = ''
    return
  }
  resetPlaceSearch()
  external.value = null
  destinationId.value = null
  selectedPlace.value = null
  choosingPlace.value = false
  duplicateConfirmed.value = false
})
watch(placeSearch, resetPlaceSearch)
watch(destinationId, (id) => {
  duplicateConfirmed.value = false
  if (id) external.value = null
  if (!id) selectedPlace.value = null
  else if (pagePlace.value) selectedPlace.value = pagePlace.value
})

function resetPlaceSearch() {
  ++placeRequest
  placeAbort?.abort()
  if (linkedPlace.value) selectedPlace.value = linkedPlace.value
  places.value = []
  placePage.value = 1; placeCount.value = 0; placeNext.value = false
  searchingPlaces.value = false; searchedPlaces.value = false; placeError.value = ''
}

onMounted(() => {
  loadLinkedPlace()
})

async function loadLinkedPlace() {
  const id = destinationId.value
  if (props.flight || !id || selectedPlace.value) return
  try {
    const { data } = await api.get(`destinations/${id}/`, { signal: linkedPlaceAbort.signal })
    if (!linkedPlaceAbort.signal.aborted && destinationId.value === id) selectedPlace.value = data
  } catch {
    // The existing link stays intact even if its display information is unavailable.
  }
}

async function pickPlace(place) {
  selectedPlace.value = place
  destinationId.value = place.id
  choosingPlace.value = false
  await nextTick()
  changePlaceButton.value?.focus()
}

function pickExternal(place) {
  external.value = place
  if (!draft.title.trim()) draft.title = place.query
}

async function changePlace() {
  choosingPlace.value = true
  await nextTick()
  placeSearchInput.value?.focus()
}

async function unlinkPlace() {
  destinationId.value = null
  selectedPlace.value = null
  choosingPlace.value = false
  await nextTick()
  placeSearchInput.value?.focus()
}

async function findPlaces(page = 1) {
  if (!cityId.value || props.saving || props.conflict || searchingPlaces.value) return
  const request = ++placeRequest
  placeAbort?.abort()
  placeAbort = new AbortController()
  searchingPlaces.value = true
  placeError.value = ''
  if (page === 1) {
    places.value = []
    placePage.value = 1
    placeCount.value = 0
    placeNext.value = false
    searchedPlaces.value = false
  }
  try {
    const { data } = await api.get('destinations/', {
      params: { city_id: cityId.value, search: placeSearch.value.trim(), page, page_size: 5 },
      signal: placeAbort.signal,
    })
    if (request !== placeRequest) return
    if (linkedPlace.value) selectedPlace.value = linkedPlace.value
    const incoming = rows(data)
    places.value = page === 1 ? incoming : [...new Map([...places.value, ...incoming].map(place => [place.id, place])).values()]
    if (pagePlace.value) selectedPlace.value = pagePlace.value
    placePage.value = page
    placeCount.value = data.count ?? places.value.length
    placeNext.value = Boolean(data.next)
    searchedPlaces.value = true
  } catch (e) {
    if (request === placeRequest) placeError.value = tripError(e)
  } finally {
    if (request === placeRequest) searchingPlaces.value = false
  }
}

// A flight may land at an earlier local clock time in another time zone, so only visits are checked here.
const orderError = computed(() => {
  const start = Number(draft.day_index), end = Number(draft.end_day_index)
  if (start && end && end < start) return '종료 일차가 시작 일차보다 빨라요.'
  if (!props.flight && start === end && draft.local_start_time && draft.local_end_time
    && draft.local_end_time < draft.local_start_time) return '종료 시각이 시작 시각보다 빨라요.'
  return ''
})

function submit() {
  if (orderError.value) return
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
    <h3 class="mb-0">{{ flight ? (item ? '국제선 일정 수정' : '수동 국제선 추가') : (item ? '일정 수정' : '일정 추가') }}</h3>
    <button v-if="conflict" type="button" class="btn btn-outline-secondary" @click="emit('reload')">최신 정보 불러오기</button>
    <fieldset class="d-grid gap-3" :disabled="saving || conflict">
      <label class="d-grid gap-1">{{ flight ? '항공 일정 이름 (선택)' : '어디에 가거나 무엇을 하나요?' }}
        <input v-model="draft.title" class="form-control" :required="!destinationId && !flight" maxlength="200"
          :placeholder="flight ? '공항 이름으로 자동 생성' : destinationId ? '관광지 이름으로 저장' : undefined" />
      </label>
      <section v-if="!flight" class="d-grid gap-2" aria-label="관광지 연결">
        <h4 class="h6 mb-0">관광지 연결 (선택)</h4>
        <div v-if="destinationId" class="border rounded p-3 d-grid gap-2" aria-label="선택한 관광지">
          <div class="place-description">
            <span class="small text-secondary d-block">선택한 관광지</span>
            <strong>{{ linkedPlace?.name ?? '기존에 연결된 관광지' }}</strong>
            <small v-if="linkedPlace?.address || linkedPlace?.city_name" class="d-block text-secondary">{{ linkedPlace.address || linkedPlace.city_name }}</small>
            <RouterLink v-if="!linkedPlace" class="d-block small" :to="{ name: 'destination-detail', params: { id: destinationId } }">관광지 정보 보기</RouterLink>
          </div>
          <div class="d-flex flex-wrap gap-2">
            <button ref="changePlaceButton" type="button" class="btn btn-sm btn-outline-secondary" :aria-expanded="choosingPlace" @click="changePlace">변경</button>
            <button type="button" class="btn btn-sm btn-outline-secondary" @click="unlinkPlace">연결 해제</button>
            <button v-if="choosingPlace" type="button" class="btn btn-sm btn-outline-secondary" @click="choosingPlace = false">변경 취소</button>
          </div>
        </div>
        <div v-if="!destinationId || choosingPlace" class="d-grid gap-2" :aria-busy="searchingPlaces">
          <div class="d-flex flex-wrap gap-2">
            <input ref="placeSearchInput" v-model="placeSearch" class="form-control flex-fill w-auto" aria-label="이 도시의 관광지 검색"
              placeholder="관광지 이름·주소" maxlength="200" @keydown.enter.prevent="findPlaces()" />
            <button type="button" class="btn btn-outline-secondary" :disabled="!cityId || searchingPlaces"
              @click="findPlaces()">검색</button>
          </div>
          <p v-if="placeError" class="text-danger small mb-0" role="alert">{{ placeError }}</p>
          <p v-if="searchingPlaces" class="text-secondary small mb-0" role="status">{{ placePage && places.length ? '관광지를 더 불러오는 중…' : '검색 중…' }}</p>
          <p v-else-if="searchedPlaces && !places.length" class="text-secondary small mb-0" role="status">검색 결과가 없어요.</p>
          <p v-else-if="!searchedPlaces && !placeError" class="text-secondary small mb-0">방문할 관광지를 검색하거나, 연결하지 않고 직접 작성할 수 있어요.</p>
          <template v-if="places.length">
            <p class="small text-secondary mb-0" role="status">검색 결과 {{ placeCount }}개 · {{ places.length }}개 표시</p>
            <ul class="list-unstyled d-grid gap-2 mb-0" aria-label="관광지 검색 결과">
              <li v-for="place in places" :key="place.id">
                <button type="button" class="btn btn-outline-secondary w-100 p-3 text-start d-flex justify-content-between align-items-center gap-2"
                  :aria-pressed="destinationId === place.id" :disabled="searchingPlaces" @click="pickPlace(place)">
                  <span class="place-description">
                    <strong class="d-block">{{ place.name }}</strong>
                    <small class="d-block">{{ place.address || place.city_name }}</small>
                  </span>
                  <span class="small text-nowrap">{{ destinationId === place.id ? '선택됨' : '선택' }}</span>
                </button>
              </li>
            </ul>
            <button v-if="placeNext" type="button" class="btn btn-outline-secondary" :disabled="searchingPlaces" @click="findPlaces(placePage + 1)">
              {{ searchingPlaces ? '불러오는 중…' : placeError ? '더 보기 다시 시도' : '더 보기' }}
            </button>
          </template>
        </div>
        <p v-if="original?.google_place_id || original?.kakao_place_id" class="small text-secondary mb-0">외부 지도의 장소가 연결된 일정이에요.</p>
        <ExternalPlaceSearch v-else-if="!destinationId && countryCode" :trip-id="trip.id" :city-id="cityId ?? null" :country-code="countryCode"
          :query="placeSearch" :selected="external" @select="pickExternal" @clear="external = null" />
        <label v-if="duplicate" class="d-flex align-items-center gap-2">
          <input v-model="duplicateConfirmed" class="form-check-input" type="checkbox" required />
          같은 관광지를 일정에 다시 추가할게요.
        </label>
      </section>
      <template v-if="airportSides">
        <label v-for="side in airportSides" :key="side.field" class="d-grid gap-1">{{ side.label }} {{ side.korean ? '(한국 공항)' : '(여행 도시)' }}
          <select v-model="flightFields[side.field]" class="form-select" required @change="pickAirport(side)">
            <option value="">공항 선택</option>
            <option v-for="option in side.options" :key="option.code" :value="option.code">{{ option.label }}</option>
          </select>
        </label>
      </template>
      <label v-if="!airportSides && (flight || trip.cities.length > 1 || advanced)" class="d-grid gap-1">{{ flight ? '출발 도시' : '일정 도시' }}
        <select v-model="draft.visit" class="form-select">
          <option v-if="item && item.trip_city_id == null" value="">기존 일정 도시</option>
          <option v-if="flight && standAloneDeparture" value="departure">{{ trip.departure_city_name ?? '여행 출발 도시' }}</option>
          <option v-for="city in trip.cities" :key="city.id" :value="city.id">
            {{ city.visit_order }}. {{ city.name_ko }} ({{ city.timezone }})
          </option>
        </select>
      </label>
      <template v-if="flight && !airportSides">
        <label class="d-grid gap-1">도착 도시
          <select v-model="flightFields.arrival_city_id" class="form-select" required>
            <option value="">도착 도시 선택</option>
            <option v-for="city in flightCities" :key="city.id" :value="city.id">{{ city.name_ko }}</option>
          </select>
        </label>
        <p v-if="!flightCities.length" class="small text-secondary mb-0">여행 수정이나 방문 도시 관리에서 다른 국가의 도시를 추가해 주세요.</p>
        <div class="row g-2">
          <label class="col-6">출발 공항
            <input v-model.trim="flightFields.departure_airport" class="form-control" maxlength="150" required />
          </label>
          <label class="col-6">도착 공항
            <input v-model.trim="flightFields.arrival_airport" class="form-control" maxlength="150" required />
          </label>
        </div>
      </template>
      <template v-if="flight">
        <label class="d-grid gap-1">항공편명 (선택)
          <input v-model.trim="flightFields.flight_number" class="form-control" maxlength="20" />
        </label>
      </template>
      <label v-else-if="advanced" class="d-grid gap-1">유형
        <select v-model="draft.kind" class="form-select">
          <option v-for="(label, code) in itineraryKinds" :key="code" :value="code">{{ label }}</option>
        </select>
      </label>
      <div class="row g-2">
        <label class="col-6">{{ flight ? '출발 일차' : '시작 일차' }}
          <input v-model="draft.day_index" class="form-control" type="number" min="1" :max="trip.duration_days" required />
        </label>
        <label v-if="flight || advanced" class="col-6">{{ flight ? '도착 일차' : '종료 일차' }}
          <input v-model="draft.end_day_index" class="form-control" type="number" :min="flight ? 1 : draft.day_index || 1" :max="trip.duration_days" required />
        </label>
        <details v-if="!flight && !advanced" class="col-12" :open="!!draft.local_start_time || !!draft.local_end_time">
          <summary>시간 직접 정하기 (기본 1시간)</summary>
          <div class="row g-2 mt-1">
            <label class="col-6">현지 시작 시각
              <input v-model="draft.local_start_time" class="form-control" type="time" step="any" />
            </label>
            <label class="col-6">현지 종료 시각
              <input v-model="draft.local_end_time" class="form-control" type="time" step="any" />
            </label>
          </div>
        </details>
        <label v-if="flight || advanced" class="col-6">{{ flight ? '현지 출발 시각' : '현지 시작 시각' }}
          <input v-model="draft.local_start_time" class="form-control" type="time" step="any" />
        </label>
        <label v-if="flight || advanced" class="col-6">{{ flight ? '현지 도착 시각' : '현지 종료 시각' }}
          <input v-model="draft.local_end_time" class="form-control" type="time" step="any" />
        </label>
      </div>
      <p v-if="orderError" class="small text-danger mb-0">{{ orderError }}</p>
      <p v-if="flight" class="small text-secondary mb-0">
        출발 시간대 {{ departureZone || '출발 도시 기준' }} · 도착 시간대 {{ arrivalZone || '도착 도시 기준' }}
      </p>
      <p v-else-if="zone" class="small text-secondary mb-0">{{ zone }} 기준 · 순서는 자동으로 정해요. 시간을 정하지 않으면 1시간 방문으로 보고, 시작 시각만 넣으면 종료는 1시간 뒤로 정해져요.
        <strong v-if="impliedEnd" class="d-block">종료 시각은 {{ impliedEnd }}(1시간 뒤)로 자동 입력돼요.</strong></p>
      <details v-if="flight || advanced">
        <summary>같은 현지 시각이 두 번 나타나는 경우</summary>
        <p class="small text-secondary mt-2">서머타임 전환으로 시각이 겹칠 때만 안내받은 UTC 오프셋(분)을 선택해 주세요.</p>
        <div class="row g-2 mt-1">
          <label class="col-6">시작 오프셋
            <input v-model="draft.start_utc_offset_minutes" class="form-control" type="number" min="-840" max="840" />
          </label>
          <label class="col-6">종료 오프셋
            <input v-model="draft.end_utc_offset_minutes" class="form-control" type="number" min="-840" max="840" />
          </label>
        </div>
      </details>
      <div v-if="advanced" class="row g-2">
        <label class="col-6">일차 내 순서
          <input v-model="draft.sort_order" class="form-control" type="number" min="1" max="2147483647" required />
        </label>
        <label class="col-6">방문 상태
          <select v-model="draft.status" class="form-select">
            <option v-for="(label, code) in itineraryStatuses" :key="code" :value="code">{{ label }}</option>
          </select>
        </label>
      </div>
      <label v-if="advanced" class="d-grid gap-1">메모 (선택)
        <textarea v-model="draft.private_note" class="form-control" rows="2"></textarea>
      </label>
      <label v-if="flight || advanced" class="d-flex align-items-center gap-2"><input v-model="draft.is_fixed" class="form-check-input" type="checkbox" /> 일정 고정</label>
      <button type="button" class="btn btn-outline-secondary" :aria-expanded="advanced" @click="advanced = !advanced">
        {{ advanced ? '상세 설정 접기' : '시간·메모·상세 설정' }}
      </button>
      <label v-if="confirmationNeeded" class="d-flex align-items-center gap-2">
        <input v-model="confirmed" class="form-check-input" type="checkbox" required /> 고정 또는 방문 완료 일정의 변경을 확인했어요.
      </label>
    </fieldset>
    <p v-if="orderError || error" class="alert alert-danger mb-0" role="alert">{{ orderError || error }}</p>
    <div class="d-flex justify-content-end flex-wrap gap-2">
      <button type="button" class="btn btn-outline-secondary" :disabled="saving" @click="emit('close')">취소</button>
      <button class="btn btn-primary" :disabled="saving || conflict || (confirmationNeeded && !confirmed) || (duplicate && !duplicateConfirmed)">
        {{ saving ? '저장 중…' : '일정 저장' }}
      </button>
    </div>
  </form>
</template>

<style scoped>
.place-description {
  min-width: 0;
  overflow-wrap: anywhere;
}
</style>
