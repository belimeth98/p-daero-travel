<script setup>
import TripBreadcrumb from '../components/TripBreadcrumb.vue'
import TripExtras from '../components/TripExtras.vue'
import BetaBadge from '../components/BetaBadge.vue'
import TripConsult from '../components/TripConsult.vue'
import FlightSearchPanel from '../components/FlightSearchPanel.vue'
import FlightAdjust from '../components/FlightAdjust.vue'
import { flightPrefill } from '../api/flightBooking.js'
import TripPackingGuide from '../components/TripPackingGuide.vue'
import TripDestinationPicker from '../components/TripDestinationPicker.vue'
import ExternalPlaceRegistrationForm from '../components/ExternalPlaceRegistrationForm.vue'
import ExternalPlaceDetails from '../components/ExternalPlaceDetails.vue'
import { phaseLabels, phaseFromQuery, suggestedPhase, tripDay, registerExternalPlace } from '../api/tripGuide.js'
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import TripCitiesPanel from '../components/TripCitiesPanel.vue'
import TripItineraryForm from '../components/TripItineraryForm.vue'
import TripTransportPanel from '../components/TripTransportPanel.vue'
import ScheduleValidationReport from '../components/ScheduleValidationReport.vue'
import OverseasCityMap from '../components/OverseasCityMap.vue'
import ItineraryPlaceMap from '../components/ItineraryPlaceMap.vue'
import { placeMapLabel, placeMapLink } from '../api/placeLinks.js'
import { api } from '../api/client'
import { amount, allRows, serviceMessage } from '../api/viewHelpers'
import { overlappingItems } from '../api/scheduleValidation.js'
import { dayTabsFor, flightArrival, isProtectedItinerary, itineraryKinds, itineraryStatuses, tripPlaceEntry, tripError, tripLoginTarget, tripStatuses, writeTrip } from '../api/trips.js'
import { activeItineraries, readTripSegments, routePlanConflict, tripRouteError } from '../api/tripTransport.js'
import { useAuthStore } from '../stores/auth.js'
const props = defineProps({ manualPage: Boolean })
const router = useRouter()
const auth = useAuthStore()
const route = useRoute(),
  trip = ref(null),
  items = ref([]),
  loading = ref(false),
  error = ref(''),
  notFound = ref(false),
  selectedDay = ref(0),
  selected = ref(null),
  loginRequired = ref(false),
  confirmingDelete = ref(false),
  deleting = ref(false),
  writingPlan = ref(false),
  tripActionError = ref(''),
  tripConflict = ref(false)
const shortDate = (value) => { const [, month, day] = value.split('-'); return `${Number(month)}월 ${Number(day)}일` }
const filterCity = ref('')
const phase = ref('before')
const manual = computed(() => props.manualPage)
const duringGuide = ref(false)
const today = computed(() => trip.value ? tripDay(trip.value) : null)
const todayItems = computed(() => items.value.filter(item => item.status !== 'CANCELLED'
  && item.day_index <= today.value && item.end_day_index >= today.value))

function choosePhase(value) {
  if (writingPlan.value) return
  router.replace({ query: { ...route.query, phase: value } })
}

function manualTarget() {
  return { name: 'trip-manual', params: { id: route.params.id }, query: { phase: phase.value } }
}
function aiTarget() {
  return { name: 'trip-detail', params: { id: route.params.id }, query: { phase: phase.value } }
}
const editingSchedule = ref(false)
const schedulePanel = ref(null)
const scheduleDialog = ref(null)
const transportDialog = ref(null), transportOpen = ref(false), openPairKey = ref('')
const samePlace = (a, b) => (a.destination_id != null && a.destination_id === b.destination_id)
  || (!!a.google_place_id && a.google_place_id === b.google_place_id)
const routePairs = computed(() => activeItems.value.slice(1).map((to, index) => ({ from: activeItems.value[index], to })).filter(({ from, to }) => !samePlace(from, to)).map(({ from, to }) => {
  const segment = segments.value?.find((row) => row.from_itinerary_id === from.id && row.to_itinerary_id === to.id) ?? null
  return { key: `${from.id}:${to.id}`, from, to, segment, day: to.day_index }
}))
const routePairDays = computed(() => [...new Set(routePairs.value.map((pair) => pair.day))].sort((a, b) => a - b))
const pendingRoutes = computed(() => routePairs.value.filter((pair) => !pair.segment || pair.segment.status === 'STALE').length)
async function openTransport(pairKey = '') {
  transportOpen.value = true
  openPairKey.value = pairKey
  await nextTick()
  transportDialog.value?.showModal()
}
function closeTransport() {
  transportDialog.value?.close()
  transportOpen.value = false
  openPairKey.value = ''
}
const packingDialog = ref(null), packingOpen = ref(false)
async function openPacking() {
  packingOpen.value = true
  await nextTick()
  packingDialog.value?.showModal()
}
function closePacking() {
  packingDialog.value?.close()
  packingOpen.value = false
}
const flightDialog = ref(null), flightSearchOpen = ref(false)
async function openFlightSearch() {
  flightSearchOpen.value = true
  await nextTick()
  flightDialog.value?.showModal()
}
function closeFlightSearch() {
  flightDialog.value?.close()
  flightSearchOpen.value = false
}
// Pasted booking text stays in memory only, so the second leg can be entered after the first.
const bookingText = ref(''), flightValues = ref(null), flightValuesId = ref(0)
watch(() => route.params.id, () => { bookingText.value = '' })
function addSearchedFlight(leg) {
  closeFlightSearch()
  openSchedule(null, null, true)
  flightValues.value = flightPrefill(trip.value, leg)
  flightValuesId.value += 1
}
const scheduleCityId = ref(null)
const externalSelection = ref(null), externalDialog = ref(null), externalError = ref(''), externalConflict = ref(false)
const externalPreviews = ref({})

function itineraryTitle(item) {
  return externalPreviews.value[item?.id]?.results?.[0]?.name || item?.title || '일정을 선택해 주세요.'
}

async function openExternalPlace(selection) {
  if (writingPlan.value || deleting.value || scheduleConflict.value || tripConflict.value) return
  externalError.value = ''; externalConflict.value = false; externalSelection.value = selection
  await nextTick()
  externalDialog.value?.showModal()
  externalDialog.value?.querySelector('input')?.focus()
}

function closeExternalPlace() {
  externalDialog.value?.close(); externalSelection.value = null
}

async function saveExternalPlace(input) {
  if (!trip.value || writingPlan.value || deleting.value || externalConflict.value) return
  const current = trip.value
  writingPlan.value = true; externalError.value = ''
  try {
    const response = await registerExternalPlace(current.id, current.plan_version, input)
    if (trip.value !== current) return
    const { place_preview, ...saved } = response
    items.value = [...items.value, saved].sort((a, b) => a.day_index - b.day_index || a.sort_order - b.sort_order)
    current.plan_version = saved.plan_version; current.routes_need_recalculation = true
    externalPreviews.value[saved.id] = place_preview
    selected.value = saved; scheduleReport.value = null
    if (selectedDay.value) selectedDay.value = saved.day_index
    if (filterCity.value && filterCity.value !== saved.city_id) filterCity.value = ''
    closeExternalPlace()
  } catch (issue) {
    if (trip.value !== current) return
    externalError.value = tripError(issue); externalConflict.value = issue.response?.status === 409
    if (issue.response?.status === 401) await requireLogin()
  } finally { writingPlan.value = false }
}
const editingFlight = ref(false)
const editingFixed = ref(false)
const draftItem = ref(null)
const flightDetail = ref(null)
const flightError = ref('')
const flightLoading = ref(false)
const incomingPlace = ref(null)
const incomingManual = ref(false), initialScheduleTitle = ref('')
const selectedPlace = ref(null)
const placeEntryError = ref('')
const removingItem = ref(null)
const confirmedRemoval = ref(false)
const scheduleError = ref('')
const scheduleConflict = ref(false)
const checkingSchedule = ref(false)
const scheduleReport = ref(null)
const overlapNotice = ref('')
const validationError = ref('')
const manualTab = ref('schedule')
const segments = ref(null)
const segmentsLoading = ref(false)
const segmentsError = ref('')
const activeItems = computed(() => activeItineraries(items.value))
const previous = computed(() => {
  const index = activeItems.value.findIndex((item) => item.id === selected.value?.id)
  return index > 0 ? activeItems.value[index - 1] : null
})
const savedSegment = computed(() => segments.value?.find((segment) => (
  segment.from_itinerary_id === previous.value?.id && segment.to_itinerary_id === selected.value?.id
)) ?? null)
const routesNeedRecalculation = computed(() => {
  if (segments.value === null) return trip.value?.routes_need_recalculation
  const fresh = new Set(segments.value.filter((segment) => segment.status !== 'STALE')
    .map((segment) => `${segment.from_itinerary_id}:${segment.to_itinerary_id}`))
  return activeItems.value.some((item, index) => index > 0 && !fresh.has(`${activeItems.value[index - 1].id}:${item.id}`))
})
const flightDuration = computed(() => {
  const seconds = flightDetail.value?.duration_seconds
  if (seconds == null) return '미확인'
  const minutes = Math.floor(seconds / 60)
  const rest = Math.floor(seconds % 60)
  return [minutes >= 60 ? `${Math.floor(minutes / 60)}시간` : '', minutes ? `${minutes % 60}분` : '', rest ? `${rest}초` : '']
    .filter(Boolean).join(' ') || '1초 미만'
})
const filteredItems = computed(() => items.value.filter((item) => !filterCity.value || item.city_id === filterCity.value))
const cities = computed(() => [...new Map(trip.value?.cities.map((city) => [city.city_id, city])).values()])
const dayTabs = computed(() => dayTabsFor(trip.value))
const visibleDays = computed(() => selectedDay.value
  ? [selectedDay.value]
  : [...new Set(filteredItems.value.map((item) => item.day_index))].sort((a, b) => a - b))

function setDay(day) {
  if (writingPlan.value) return
  selectedDay.value = day
  if (day && selected.value?.day_index !== day) {
    selected.value = filteredItems.value.find((item) => item.day_index === day) || null
  }
}

const selectedPlaceSearchLink = computed(() => {
  const item = selected.value
  const city = cities.value.find(entry => entry.city_id === item?.city_id)
  return item && !item.google_place_id && ['VISIT', 'ACTIVITY'].includes(item.kind) && city
    ? item.kakao_place_url || placeMapLink(item.title, city.country_code, city.name_ko) : ''
})
// In a trip with both, the selected stop's country decides which map is shown.
const showOverseasMap = computed(() => trip.value.cities.some(c => c.country_code !== 'KR')
  && trip.value.cities.find(c => c.city_id === selected.value?.city_id)?.country_code !== 'KR')
const selectedPlaceMapLabel = computed(() => placeMapLabel(cities.value.find(entry => entry.city_id === selected.value?.city_id)?.country_code))

function cityName(cityId) {
  const departure = cityId === trip.value?.departure_city_id ? trip.value.departure_city_name : null
  return cities.value.find((city) => city.city_id === cityId)?.name_ko ?? departure ?? '일정 도시'
}

function itineraryName(id) {
  return items.value.find((item) => item.id === id)?.title ?? `일정 ${id}`
}

function browseItem(item) {
  selected.value = item
  editingSchedule.value = false
  removingItem.value = null
}

// 직접 작성에서도 AI 일정 화면과 같은 교통편 창을 연다. 고른 일정이 있으면 그 구간을 펼친다.
async function showTransport() {
  if (writingPlan.value) return
  editingSchedule.value = false
  const pair = selected.value && previous.value ? `${previous.value.id}:${selected.value.id}` : ''
  await openTransport(pair)
}

async function openSchedule(item = null, place = null, flight = false, fixed = false, cityId = null) {
  if (writingPlan.value || deleting.value || scheduleConflict.value) return
  scheduleError.value = ''
  removingItem.value = null
  draftItem.value = item
  flightValues.value = null
  selectedPlace.value = place
  editingFlight.value = flight
  editingFixed.value = fixed
  scheduleCityId.value = cityId
  editingSchedule.value = true
  await nextTick()
  if (!manual.value) {
    scheduleDialog.value?.showModal()
    scheduleDialog.value?.querySelector('input, select, button')?.focus()
  } else {
    schedulePanel.value?.focus({ preventScroll: true })
    schedulePanel.value?.scrollIntoView({ block: 'nearest' })
  }
}

function startFromPlace() {
  if (incomingPlace.value && trip.value.cities.some(({ city_id }) => city_id === incomingPlace.value.city_id)) {
    openSchedule(null, incomingPlace.value)
  }
}

function clearPlaceEntry() {
  const { destination, place_entry, place_title, ...query } = route.query
  incomingPlace.value = null
  selectedPlace.value = null
  incomingManual.value = false; initialScheduleTitle.value = ''
  placeEntryError.value = ''
  if (destination || place_entry) router.replace({ name: manual.value ? 'trip-manual' : 'trip-detail', params: { id: route.params.id }, query })
}

function closeSchedule() {
  scheduleDialog.value?.close()
  editingSchedule.value = false
  if (selectedPlace.value || incomingManual.value) clearPlaceEntry()
}

function confirmScheduleRemoval(item) {
  scheduleError.value = ''
  editingSchedule.value = false
  removingItem.value = item
  confirmedRemoval.value = false
}
let requestId = 0
async function load() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  notFound.value = false
  loginRequired.value = false
  confirmingDelete.value = false
  tripActionError.value = ''
  tripConflict.value = false
  externalSelection.value = null; externalPreviews.value = {}; externalError.value = ''
  trip.value = null
  overlapNotice.value = ''
  items.value = []
  selected.value = null
  selectedDay.value = 0
  filterCity.value = ''
  editingSchedule.value = false
  incomingPlace.value = null
  incomingManual.value = false; initialScheduleTitle.value = ''
  selectedPlace.value = null
  placeEntryError.value = ''
  removingItem.value = null
  scheduleError.value = ''
  scheduleConflict.value = false
  scheduleReport.value = null
  validationError.value = ''
  try {
    // Capture the plan version before its itinerary so a concurrent edit
    // cannot pair old rows with a newer version that would accept a write.
    const path = `trips/${route.params.id}/`
    const { data } = await api.get(path)
    if (id !== requestId) return
    const schedule = await allRows(`${path}itineraries/`)
    if (id !== requestId) return
    trip.value = data
    items.value = schedule
    selected.value = items.value[0] || null
    const entry = tripPlaceEntry(route.query)
    const { destination } = entry
    if (destination) {
      try {
        const { data } = await api.get(`destinations/${destination}/`)
        if (id !== requestId) return
        if (!data.city_id) placeEntryError.value = '방문 도시가 등록된 관광지만 일정에 연결할 수 있어요.'
        else {
          incomingPlace.value = data
          startFromPlace()
        }
      } catch (e) {
        if (id === requestId) placeEntryError.value = tripError(e)
      }
    } else if (entry.place_entry === 'manual') {
      incomingManual.value = true
      initialScheduleTitle.value = entry.place_title || ''
      await nextTick()
      if (id !== requestId) return
      await openSchedule()
    }
  } catch (e) {
    if (id === requestId) {
      notFound.value = e.response?.status === 404
      error.value = notFound.value ? '존재하지 않거나 열람할 수 없는 여행이에요. 내 여행 목록에서 다시 선택해 주세요.' : serviceMessage(e)
      loginRequired.value = e.response?.status === 401
      if (loginRequired.value) auth.account = null
    }
  } finally {
    if (id === requestId) {
      loading.value = false
      if (editingSchedule.value) {
        await nextTick()
        schedulePanel.value?.scrollIntoView({ block: 'nearest' })
      }
    }
  }
}
async function deleteTrip() {
  if (!trip.value || deleting.value || writingPlan.value || tripConflict.value) return
  const current = trip.value
  deleting.value = true
  tripActionError.value = ''
  try {
    await writeTrip('delete', `trips/${current.id}/`, { version: current.plan_version })
    if (trip.value?.id === current.id) await router.replace({ name: 'trips' })
  } catch (e) {
    if (trip.value?.id !== current.id) return
    tripActionError.value = tripError(e)
    tripConflict.value = e.response?.status === 409
    if (e.response?.status === 401) {
      auth.account = null
      await router.replace(tripLoginTarget(route))
    }
  } finally {
    deleting.value = false
  }
}
function applyCityChange({ removed, visit, version }) {
  const id = removed ?? visit.id
  const updated = trip.value.cities.filter((item) => item.id !== id)
  if (visit) updated.push(visit)
  trip.value.cities = updated.sort((a, b) => a.visit_order - b.visit_order)
  trip.value.plan_version = version
  trip.value.routes_need_recalculation = true
  scheduleReport.value = null
}
async function requireLogin() {
  if (!['trip-detail', 'trip-manual'].includes(route.name)) return
  auth.account = null
  await router.replace(tripLoginTarget(route))
}

let segmentRequestId = 0
async function loadSegments() {
  const id = ++segmentRequestId
  const current = trip.value
  segments.value = null
  segmentsError.value = ''
  segmentsLoading.value = !!current
  if (!current) return
  const version = current.plan_version
  const isCurrent = () => id === segmentRequestId && trip.value === current && current.plan_version === version
  try {
    const rows = await readTripSegments(current.id, version)
    if (isCurrent()) segments.value = rows
  } catch (e) {
    if (!isCurrent()) return
    segmentsError.value = tripRouteError(e)
    if (e.response?.status === 401) await requireLogin()
    if (routePlanConflict(e)) scheduleConflict.value = true
  } finally {
    if (isCurrent()) segmentsLoading.value = false
  }
}

function applySegmentSelection({ tripId, version, segment }) {
  if (trip.value?.id !== tripId || trip.value.plan_version !== version) return
  trip.value.plan_version = segment.plan_version
  scheduleReport.value = null
}

async function reloadItineraries(current) {
  const version = current.plan_version
  try {
    const rows = await allRows(`trips/${current.id}/itineraries/`)
    if (trip.value !== current || current.plan_version !== version) return
    items.value = rows
    selected.value = rows.find((row) => row.id === (selected.value?.itinerary_id ?? selected.value?.id)) ?? selected.value
  } catch {
    // The saved entry is already shown; the order is refreshed on the next load.
  }
}

async function changeItinerary(method, item, data) {
  if (!trip.value || writingPlan.value || deleting.value || scheduleConflict.value || tripConflict.value) return
  const current = trip.value
  const version = current.plan_version
  const flight = method === 'delete' ? item.kind === 'FLIGHT' : editingFlight.value
  const entryId = flight && method === 'delete' ? item.flight_id : item?.id
  const calendarId = item?.itinerary_id ?? item?.id
  const path = flight ? 'flights' : 'itineraries'
  const url = `trips/${current.id}/${path}/${entryId ? `${entryId}/` : ''}`
  const params = method === 'delete' && confirmedRemoval.value ? { confirm: true } : undefined
  writingPlan.value = true
  scheduleError.value = ''
  overlapNotice.value = ''
  try {
    const { data: response } = await writeTrip(method, url, { data, version, params })
    if (trip.value !== current) return
    const saved = flight && method !== 'delete'
      ? { ...response, id: response.itinerary_id, flight_id: response.id }
      : response
    const updated = items.value.filter((entry) => entry.id !== calendarId)
    if (method !== 'delete') updated.push(saved)
    items.value = updated.sort((a, b) => a.day_index - b.day_index || a.sort_order - b.sort_order)
    current.plan_version = method === 'delete' ? version + 1 : saved.plan_version
    current.routes_need_recalculation = true
    scheduleReport.value = null
    if (method === 'delete') {
      if (selected.value?.id === calendarId) selected.value = null
    } else {
      selected.value = saved
      if (selectedDay.value) selectedDay.value = saved.day_index
      if (filterCity.value && saved.city_id !== filterCity.value) filterCity.value = ''
      const overlaps = overlappingItems(updated, saved)
      overlapNotice.value = overlaps.length
        ? `‘${saved.title}’이(가) ${overlaps.map((entry) => `‘${entry.title}’`).join(', ')}과(와) 시간이 겹쳐요. 시간을 조정하거나 일정 검증으로 확인해 주세요.`
        : ''
    }
    closeSchedule()
    removingItem.value = null
    // The server keeps a day in clock order, so other entries may have moved too.
    if (method !== 'delete') await reloadItineraries(current)
  } catch (e) {
    if (trip.value !== current) return
    scheduleError.value = tripError(e)
    scheduleConflict.value = e.response?.status === 409
    if (e.response?.status === 401) await requireLogin()
  } finally {
    writingPlan.value = false
  }
}

async function loadFlight() {
  flightDetail.value = null
  flightError.value = ''
  const item = selected.value
  flightLoading.value = !!item?.flight_id
  if (!item?.flight_id || !trip.value) return
  try {
    const { data } = await api.get(`trips/${trip.value.id}/flights/${item.flight_id}/`)
    if (selected.value === item) flightDetail.value = data
  } catch (e) {
    if (selected.value !== item) return
    flightError.value = tripError(e)
    if (e.response?.status === 401) await requireLogin()
  } finally {
    if (selected.value === item) flightLoading.value = false
  }
}

async function checkSchedule() {
  if (!trip.value || checkingSchedule.value || writingPlan.value || deleting.value) return
  const current = trip.value
  const version = current.plan_version
  checkingSchedule.value = true
  validationError.value = ''
  overlapNotice.value = ''
  scheduleReport.value = null
  try {
    const { data } = await writeTrip('post', `trips/${current.id}/itinerary-validation/`, { data: {} })
    if (trip.value === current && current.plan_version === version) scheduleReport.value = data
  } catch (e) {
    if (trip.value !== current) return
    validationError.value = tripError(e)
    if (e.response?.status === 401) await requireLogin()
  } finally {
    checkingSchedule.value = false
  }
}
watch(() => route.params.id, load, { immediate: true })
watch(() => [route.query.destination, route.query.place_entry, route.query.place_title], () => {
  if (Object.keys(tripPlaceEntry(route.query)).length && trip.value && !loading.value) load()
})
watch(manual, () => { closeSchedule(); closeTransport(); removingItem.value = null })
watch(selected, loadFlight)
watch([trip, () => trip.value?.plan_version], loadSegments)
watch([() => trip.value?.id, () => route.query.phase, () => route.query.manual], () => {
  if (!trip.value) return
  const nextPhase = phaseFromQuery(route.query.phase) || suggestedPhase(trip.value)
  if (phase.value !== nextPhase) {
    phase.value = nextPhase
    duringGuide.value = false
    editingSchedule.value = false
  }
  if (route.query.manual === '1' && !manual.value) router.replace(manualTarget())
  if (phase.value === 'during' && today.value >= 1 && today.value <= trip.value.duration_days) {
    selectedDay.value = today.value
    selected.value = todayItems.value[0] || null
  }
}, { immediate: true })
</script>
<template>
  <section class="shell py-5">
    <TripBreadcrumb :trip-id="manual ? route.params.id : null" :current="manual ? '직접 일정 작성' : '여행 상세'" />
    <header class="page-heading">
      <div class="d-flex flex-wrap align-items-center gap-2">
        <h1>{{ trip?.title || '여행 일정' }}</h1>
        <span v-if="trip" class="status-tag" :class="trip.status">{{ tripStatuses[trip.status] }}</span>
        <BetaBadge v-if="trip?.cities?.some((c) => c.country_code !== 'KR')" />
      </div>
      <div v-if="trip" class="page-heading-actions flex-wrap">
        <RouterLink v-if="manual" class="btn btn-guide-outline" :to="aiTarget()">AI 추천으로 돌아가기</RouterLink>
        <button v-else type="button" class="btn btn-guide-outline" :disabled="writingPlan || deleting" @click="router.push(manualTarget())">직접 작성</button>
        <button v-if="!manual && phase === 'before'" type="button" class="btn btn-guide-outline" :disabled="deleting || activeItems.length < 2" :title="activeItems.length < 2 ? '일정을 먼저 반영해 주세요' : undefined" @click="openTransport()">교통편</button>
        <button v-if="!manual && phase === 'before' && trip.trip_type === 'INTERNATIONAL'" type="button" class="btn btn-guide-outline" :disabled="writingPlan || deleting" @click="openFlightSearch">항공편 검색</button>
        <button v-if="!manual && phase === 'before'" type="button" class="btn btn-guide-outline" :disabled="deleting" @click="openPacking">준비물 추천</button>
        <RouterLink v-if="phase === 'after' || manual" class="btn btn-outline-secondary" :to="{ name: 'course-share', params: { id: trip.id } }">
          <AppIcon name="route" />공유하기</RouterLink
        ><RouterLink v-if="manual" :to="{ name: 'trip-edit', params: { id: trip.id } }" class="btn btn-outline-secondary">
          <AppIcon name="edit" />여행 수정</RouterLink
        ><button v-if="manual" type="button" class="btn btn-outline-danger" :disabled="deleting || writingPlan || scheduleConflict" @click="confirmingDelete = true">여행 삭제</button>
      </div>
    </header>
    <p v-if="trip && !manual && phase === 'before' && activeItems.length < 2" class="small text-secondary">교통편은 일정이 2개 이상 반영되면 정할 수 있어요.</p>
    <ApiNotice :loading="loading" :error="error" :retryable="!notFound" @retry="load" />
    <RouterLink v-if="notFound && !loading" :to="{ name: 'trips' }" class="btn btn-pdaero mt-3">내 여행 목록으로</RouterLink>
    <RouterLink v-if="loginRequired" class="btn btn-primary" :to="tripLoginTarget(route)">로그인</RouterLink>
    <div v-if="confirmingDelete" class="panel mb-3">
      <p>이 여행을 삭제하면 여행에 속한 방문 도시와 일정도 삭제돼요.</p>
      <div class="d-flex flex-wrap gap-2">
        <button type="button" class="btn btn-outline-secondary" :disabled="deleting" @click="confirmingDelete = false">취소</button>
        <button type="button" class="btn btn-danger" :disabled="deleting || writingPlan || tripConflict || scheduleConflict" @click="deleteTrip">여행과 일정 삭제</button>
      </div>
    </div>
    <p v-if="tripActionError" class="alert alert-danger" role="alert">{{ tripActionError }}</p>
    <button v-if="tripConflict" type="button" class="btn btn-outline-secondary mb-3" @click="load">최신 정보 불러오기</button>
    <p v-if="placeEntryError" class="alert alert-danger" role="alert">{{ placeEntryError }}</p>
    <div v-if="incomingPlace && !editingSchedule && !loading" class="notice-panel">
      <p class="mb-0">{{ incomingPlace.name }} 일정 추가</p>
      <div class="d-flex flex-wrap gap-2">
        <span v-if="!cities.some(({ city_id }) => city_id === incomingPlace.city_id)">
          방문 도시({{ incomingPlace.city_name }}) 추가가 먼저 필요해요.
        </span>
        <button v-else type="button" class="btn btn-primary btn-sm" :disabled="writingPlan || deleting" @click="startFromPlace">일정 추가</button>
        <button type="button" class="btn btn-outline-secondary btn-sm" @click="clearPlaceEntry">닫기</button>
      </div>
    </div>
    <template v-if="trip && !loading">
      <TripExtras v-if="!manual && phase === 'before'" :key="trip.id" :id="trip.id" />
      <p class="small text-secondary">{{ trip.start_date ? `${shortDate(trip.start_date)} ~ ${shortDate(trip.end_date)}` : '날짜 미정' }} · {{ trip.duration_days }}일 · {{ trip.party_size }}명<template v-if="trip.budget != null"> · 예산 {{ amount(trip.budget, trip.base_currency_code) }}</template></p>
      <nav v-if="!manual" class="trip-phase-tabs" aria-label="여행 단계">
        <button v-for="(label, key) in phaseLabels" :key="key" type="button" :class="{ selected: phase === key }" :aria-pressed="phase === key" :disabled="writingPlan || deleting" @click="choosePhase(key)"><strong>{{ label }}</strong><small>{{ key === 'before' ? '준비하기' : key === 'during' ? '오늘에 집중' : '기록 정리' }}</small></button>
      </nav>
      <FlightAdjust v-if="!manual && phase === 'before'" :key="`${trip.id}-adjust`" :trip="trip" :items="items" :disabled="writingPlan || deleting || tripConflict || scheduleConflict" @busy="writingPlan = $event" @changed="load" />
      <TripConsult v-if="!manual && phase === 'before'" :key="`${trip.id}-consult`" :trip="trip" :items="items" :disabled="deleting || tripConflict || scheduleConflict" @busy="writingPlan = $event" @changed="load" @transport="openTransport()" @packing="openPacking" @session-expired="requireLogin" />
      <section v-if="!manual && phase === 'during'" class="panel mb-4" aria-labelledby="today-title">
        <h2 id="today-title">오늘 여행에 집중해요</h2>
        <p>{{ today >= 1 && today <= trip.duration_days ? `여행 ${today}일차 · 예정된 일정 ${todayItems.length}개` : '현재 날짜가 여행 기간 밖이에요. 일차를 선택해 일정을 확인할 수 있어요.' }}</p>
        <div class="d-flex gap-2 flex-wrap mt-3">
          <RouterLink class="btn btn-guide-primary" :to="`/trips/${trip.id}/visits`">다녀온 장소 기록</RouterLink>
          <button type="button" class="btn btn-guide-outline" :disabled="writingPlan || deleting" :aria-expanded="duringGuide" @click="duringGuide = !duringGuide">{{ duringGuide ? 'AI 조정 닫기' : '일정이 밀렸어요 · AI와 조정' }}</button>
        </div>
        <p class="small text-secondary mt-3 mb-0">방문 기록은 실제 경험으로 남겨요. 기존 계획은 자동으로 완료 처리하지 않아요.</p>
      </section>
      <TripConsult v-if="!manual && phase === 'during' && duringGuide" :key="`${trip.id}-replan`" purpose="REPLAN" :trip="trip" :items="items" :disabled="deleting || tripConflict || scheduleConflict" @busy="writingPlan = $event" @changed="load" @session-expired="requireLogin" />
      <section v-if="!manual && phase === 'after'" class="panel mb-4" aria-labelledby="review-title">
        <h2 id="review-title">다녀온 여행을 정리해요</h2><p class="text-secondary">남겨 둔 기록을 확인하고 빠진 내용만 보완해 보세요. 공유할 코스는 따로 고를 수 있어요.</p>
        <div class="trip-review-actions">
          <RouterLink class="btn btn-guide-outline" :to="`/trips/${trip.id}/visits`">방문 기록 보완</RouterLink>
          <RouterLink class="btn btn-guide-outline" :to="{ name: 'trip-analysis', params: { id: trip.id } }">시간·동선 분석</RouterLink>
          <RouterLink class="btn btn-guide-primary" :to="{ name: 'course-share', params: { id: trip.id } }">공개할 코스 고르기</RouterLink>
        </div>
      </section>
    </template>
    <div v-if="trip && !loading && (manual || phase === 'during') && (items.length || manual)" class="trip-workspace">
      <aside v-if="manual" class="trip-manual-tools">
        <div class="panel">
          <dl>
            <dd>
              <AppIcon name="calendar" />
              {{ trip.start_date ? `${trip.start_date} ~ ${trip.end_date}` : '날짜 미정' }} ·
              {{ trip?.duration_days || '—' }}일
            </dd>
            <dd><AppIcon name="users" /> {{ trip?.party_size || '—' }}명</dd>
          </dl>
        </div>
        <TripCitiesPanel :trip="trip" v-model:busy="writingPlan" :disabled="deleting || tripConflict || scheduleConflict"
          @updated="applyCityChange" @session-expired="requireLogin" @reload="load" />
        <nav class="app-sidebar" aria-label="직접 작성 메뉴">
          <button type="button" class="sidebar-link w-100 border-0 text-start" :class="{ selected: manualTab === 'schedule' }" :aria-pressed="manualTab === 'schedule'"
            :disabled="writingPlan" @click="manualTab = 'schedule'"><AppIcon name="calendar" />일정 관리</button
          ><button type="button" class="sidebar-link w-100 border-0 text-start" :class="{ selected: transportOpen }" :aria-pressed="transportOpen"
            :disabled="writingPlan" @click="showTransport"><AppIcon name="train" />교통편</button
          ><button type="button" class="sidebar-link w-100 border-0 text-start" :class="{ selected: manualTab === 'places' }" :aria-pressed="manualTab === 'places'"
            :disabled="writingPlan" @click="manualTab = 'places'; editingSchedule = false"><AppIcon name="pin" />관광지</button>
        </nav>
      </aside>
      <section class="panel" :class="{ 'schedule-only': !selected && !editingSchedule && !(manual && manualTab === 'places') }">
        <div class="section-heading">
          <h2>여행 일정</h2>
          <div v-if="manual" class="d-flex gap-2 flex-wrap">
            <RouterLink :to="{ name: 'trip-proposals', params: { id: trip.id } }" class="btn btn-outline-secondary btn-sm">일정 변경 이력</RouterLink>
            <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="checkingSchedule || writingPlan || deleting || !items.length"
              @click="checkSchedule">{{ checkingSchedule ? '확인 중…' : '일정 검증' }}</button>
            <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="writingPlan || deleting || scheduleConflict || tripConflict"
              @click="openSchedule()"><AppIcon name="plus" :size="18" /> 일정 추가</button>
            <button v-if="trip.trip_type === 'INTERNATIONAL'" type="button" class="btn btn-outline-secondary btn-sm" :disabled="writingPlan || deleting" @click="openFlightSearch">항공편 검색</button>
            <button v-if="trip.trip_type === 'INTERNATIONAL'" type="button" class="btn btn-outline-secondary btn-sm" :disabled="writingPlan || deleting || scheduleConflict || tripConflict"
              @click="openSchedule(null, null, true)"><AppIcon name="plane" :size="18" /> 수동 국제선 추가</button>
          </div>
        </div>
        <div class="tabs-row" role="group" aria-label="여행 일차">
          <button
            :class="{ selected: selectedDay === 0 }"
            :aria-pressed="selectedDay === 0"
            :disabled="writingPlan"
            @click="setDay(0)"
          >
            전체</button
          ><button
            v-for="day in dayTabs"
            :key="day"
            :class="{ selected: selectedDay === day }"
            :aria-pressed="selectedDay === day"
            :disabled="writingPlan"
            @click="setDay(day)"
          >
            {{ day }}일차
          </button>
        </div>
        <div class="d-flex flex-wrap gap-2 my-3">
          <label v-if="!dayTabs.length" class="flex-fill">일차 선택
            <input :value="selectedDay || ''" class="form-control" type="number" min="1" :max="trip.duration_days"
              placeholder="전체" :disabled="writingPlan" @change="setDay(Math.max(0, Math.min(trip.duration_days, Math.trunc(Number($event.target.value)))))" />
          </label>
          <label v-if="cities.length > 1" class="flex-fill">도시별 일정
            <select v-model="filterCity" class="form-select">
              <option value="">모든 도시</option>
              <option v-for="city in cities" :key="city.city_id" :value="city.city_id">{{ city.name_ko }}</option>
            </select>
          </label>
        </div>
        <p v-if="routesNeedRecalculation" class="small text-secondary">미선택 또는 재조회가 필요한 이동 구간이 있어요.</p>
        <p v-if="validationError" class="alert alert-danger" role="alert">{{ validationError }}</p>
        <p v-if="overlapNotice" class="alert alert-warning" role="alert">{{ overlapNotice }}</p>
        <FlightAdjust v-if="manual" :key="`${trip.id}-adjust`" :trip="trip" :items="items" :disabled="writingPlan || deleting || tripConflict || scheduleConflict" @busy="writingPlan = $event" @changed="load" />
        <ScheduleValidationReport v-if="scheduleReport" :report="scheduleReport" :items="items" />
        <p v-if="!visibleDays.length" class="text-secondary py-4 text-center">표시할 일정이 없어요.</p>
        <div v-for="day in visibleDays" :key="day" class="day-group">
          <div class="day-title">{{ day }}일차</div>
          <button
            v-for="item in filteredItems.filter((i) => i.day_index === day)"
            :key="item.id"
            class="itinerary-row w-100 border-0 bg-white text-start"
            :aria-pressed="selected?.id === item.id"
            :disabled="writingPlan"
            @click="browseItem(item)"
          >
            <span class="time-chip">{{
              item.local_start_time?.slice(0, 5) || '미정'
            }}</span
            ><AppIcon :name="item.kind === 'FLIGHT' ? 'plane' : 'pin'" :size="20" />
            <span><strong>{{ itineraryTitle(item) }}</strong><small v-if="item.kind === 'FLIGHT'" class="d-block">{{ flightArrival(item) }}</small><small class="d-block text-secondary">{{ cityName(item.city_id) }} · {{ itineraryStatuses[item.status] }}{{ item.is_fixed ? ' · 고정' : '' }}</small></span>
          </button>
          <p v-if="!filteredItems.some((item) => item.day_index === day)" class="text-secondary mt-3 mb-0">등록된 일정이 없어요.</p>
        </div>
      </section>
      <section v-if="manual && editingSchedule" ref="schedulePanel" class="panel" tabindex="-1">
        <p v-if="incomingManual" class="small text-secondary" role="status">검색한 장소 이름을 옮겼어요. 방문 도시와 일차를 확인한 뒤 저장해 주세요.</p>
        <TripItineraryForm
          :key="`${editingFlight ? 'flight' : 'schedule'}-${draftItem?.id ?? selectedPlace?.id ?? 'new'}-${flightValuesId}`"
          :trip="trip" :items="items" :item="draftItem"
          :destination="selectedPlace" :flight="editingFlight" :fixed="editingFixed" :initial-day="selectedDay || 1" :initial-city-id="scheduleCityId" :initial-title="initialScheduleTitle" :flight-prefill="flightValues"
          :saving="writingPlan" :error="scheduleError" :conflict="scheduleConflict || tripConflict"
          @save="(data) => changeItinerary(draftItem ? 'patch' : 'post', draftItem, data)" @close="closeSchedule" @reload="load"
        />
      </section>
      <section v-else-if="manual && manualTab === 'places'" class="panel">
        <TripDestinationPicker :cities="cities" :disabled="writingPlan || deleting || scheduleConflict || tripConflict" @pick="(place) => openSchedule(null, place)" />
      </section>
      <section v-else-if="selected" class="panel">
        <h2>{{ selected ? `${selected.day_index}일차` : '일정 상세' }}</h2>
          <OverseasCityMap v-if="showOverseasMap" :trip="trip" :day="selectedDay" />
          <ItineraryPlaceMap v-else :destination-id="selected.destination_id"
            :trip-id="trip.id" :itinerary-id="selected.id" :plan-version="trip.plan_version"
            :kakao-place-id="selected.kakao_place_id"
            :place-name="selected.title || ''" :city-name="trip.cities.find((c) => c.city_id === selected.city_id)?.name_ko || ''"
            :country-code="trip.cities.find((c) => c.city_id === selected.city_id)?.country_code || ''" />
        <hr />
        <h3><AppIcon name="pin" /> 일정 정보</h3>
        <p class="mt-3">{{ itineraryTitle(selected) }}</p>
        <a v-if="selectedPlaceSearchLink" :href="selectedPlaceSearchLink" target="_blank" rel="noopener noreferrer" class="d-inline-block mb-3">{{ selectedPlaceMapLabel }}에서 장소 확인 ↗</a>
        <ExternalPlaceDetails v-if="selected?.google_place_id" :key="`${trip.id}-${selected.id}`" :trip-id="trip.id" :item-id="selected.id"
          :preview="externalPreviews[selected.id]" :disabled="writingPlan || deleting || scheduleConflict || tripConflict"
          @busy="writingPlan = $event" @session-expired="requireLogin"
          @loaded="({ itemId, preview }) => externalPreviews[itemId] = preview" />
        <p class="text-secondary">
          {{ selected?.local_start_time?.slice(0, 5) || '—' }} ~
          {{ selected?.local_end_time?.slice(0, 5) || '—' }}
        </p>
        <template v-if="selected">
          <p class="small text-secondary">
            {{ itineraryKinds[selected.kind] || '항공' }} · {{ cityName(selected.city_id) }} · {{ itineraryStatuses[selected.status] }}
          </p>
          <p class="small text-secondary">
            {{ selected.start_date || '날짜 미정' }} ({{ selected.start_timezone }}) ~ {{ selected.end_date || '날짜 미정' }} ({{ selected.end_timezone }})
          </p>
          <p v-if="selected.private_note">{{ selected.private_note }}</p>
          <ApiNotice v-if="selected.kind === 'FLIGHT'" :loading="flightLoading" :error="flightError" @retry="loadFlight" />
          <dl v-if="flightDetail" class="small">
            <dt>출발 공항 → 도착 공항</dt>
            <dd>{{ flightDetail.departure_airport }} → {{ flightDetail.arrival_airport }}</dd>
            <template v-if="flightDetail.flight_number">
              <dt>항공편명</dt><dd>{{ flightDetail.flight_number }}</dd>
            </template>
            <dt>실제 이동시간</dt><dd>{{ flightDuration }}</dd>
          </dl>
          <RouterLink v-if="selected.destination_id" class="d-inline-block mb-3"
            :to="{ name: 'destination-detail', params: { id: selected.destination_id } }">연결된 관광지 보기</RouterLink>
          <div v-if="manual && !removingItem" class="d-flex flex-wrap gap-2">
            <button v-if="selected.kind !== 'FLIGHT'" type="button" class="btn btn-outline-secondary btn-sm" :disabled="writingPlan || deleting || scheduleConflict"
              @click="openSchedule(selected)">일정 수정</button>
            <button v-else type="button" class="btn btn-outline-secondary btn-sm" :disabled="!flightDetail || writingPlan || deleting || scheduleConflict"
              @click="openSchedule(flightDetail, null, true)">항공 일정 수정</button>
            <button type="button" class="btn btn-outline-danger btn-sm" :disabled="writingPlan || deleting || scheduleConflict"
              @click="confirmScheduleRemoval(selected)">일정 삭제</button>
          </div>
        </template>
        <div v-if="removingItem" class="mt-3">
          <p>{{ removingItem.title }} 일정을 삭제할까요?</p>
          <label v-if="isProtectedItinerary(removingItem)" class="d-flex align-items-center gap-2 mb-2">
            <input v-model="confirmedRemoval" class="form-check-input" type="checkbox" :disabled="writingPlan" />
            고정 또는 방문 완료 일정의 삭제를 확인했어요.
          </label>
          <div class="d-flex flex-wrap gap-2">
            <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="writingPlan" @click="removingItem = null">취소</button>
            <button type="button" class="btn btn-danger btn-sm"
              :disabled="writingPlan || scheduleConflict || (isProtectedItinerary(removingItem) && !confirmedRemoval)"
              @click="changeItinerary('delete', removingItem)">삭제 확인</button>
          </div>
        </div>
        <p v-if="scheduleError && !editingSchedule" class="alert alert-danger mt-3" role="alert">{{ scheduleError }}</p>
        <button v-if="scheduleConflict" type="button" class="btn btn-outline-secondary" @click="load">최신 정보 불러오기</button>
      </section>
    </div>
    <dialog v-if="trip && transportOpen" ref="transportDialog" class="panel appointment-dialog transport-dialog" aria-labelledby="transport-dialog-title" @cancel.prevent="!writingPlan && closeTransport()" @click.self="!writingPlan && closeTransport()">
      <div class="d-flex align-items-start justify-content-between gap-2 mb-2">
        <div>
          <h2 id="transport-dialog-title" class="h4 mb-1">교통편 정하기</h2>
          <p class="small text-secondary mb-0">일정 사이 이동 수단을 골라 저장해요. 건너뛰어도 괜찮아요.</p>
        </div>
        <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="writingPlan" @click="closeTransport">닫기</button>
      </div>
      <p v-if="routePairs.length" class="small mb-3" role="status">{{ pendingRoutes ? `교통편을 정하지 않은 구간이 ${pendingRoutes}개 있어요.` : '모든 구간의 교통편을 정했어요.' }}</p>
      <ApiNotice v-if="segmentsLoading || segmentsError" :loading="segmentsLoading" :error="segmentsError" @retry="loadSegments" />
      <p v-if="!routePairs.length" class="text-secondary">일정이 두 개 이상 있어야 교통편을 정할 수 있어요.</p>
      <section v-for="day in routePairDays" :key="day" class="mb-3">
        <h3 class="h6">{{ day }}일차</h3>
        <div v-for="pair in routePairs.filter((entry) => entry.day === day)" :key="pair.key" class="border rounded mb-2">
          <button type="button" class="w-100 border-0 bg-white text-start p-3 d-flex justify-content-between align-items-center gap-2 rounded"
            :aria-expanded="openPairKey === pair.key" :disabled="writingPlan" @click="openPairKey = openPairKey === pair.key ? '' : pair.key">
            <span><strong>{{ itineraryTitle(pair.from) }} → {{ itineraryTitle(pair.to) }}</strong>
              <small class="d-block text-secondary">{{ !pair.segment ? '교통편 미선택' : pair.segment.status === 'STALE' ? '일정이 바뀌어 다시 확인이 필요해요' : '교통편 선택됨' }}</small></span>
            <AppIcon name="chevron" :size="18" />
          </button>
          <div v-if="openPairKey === pair.key" class="p-3 pt-0">
            <TripTransportPanel :key="`${trip.id}-${pair.key}`" :trip="trip" :from="pair.from" :to="pair.to" :segment="pair.segment"
              :loading-segment="segmentsLoading" :read-error="segmentsError" :disabled="writingPlan || deleting || scheduleConflict || tripConflict"
              @session-expired="requireLogin" @reload-needed="scheduleConflict = true" @retry="loadSegments"
              @saving="writingPlan = $event" @saved="applySegmentSelection" />
          </div>
        </div>
      </section>
    </dialog>
    <dialog v-if="trip && flightSearchOpen" ref="flightDialog" class="panel appointment-dialog" aria-labelledby="flight-dialog-title" @cancel.prevent="closeFlightSearch" @click.self="closeFlightSearch">
      <div class="d-flex align-items-start justify-content-between gap-2 mb-3">
        <h2 id="flight-dialog-title" class="h4 mb-0">항공편 검색</h2>
        <button type="button" class="btn btn-outline-secondary btn-sm" @click="closeFlightSearch">닫기</button>
      </div>
      <FlightSearchPanel v-model:booking="bookingText" :trip="trip" :disabled="writingPlan || deleting || scheduleConflict || tripConflict" @add="addSearchedFlight" />
    </dialog>
    <dialog v-if="trip && !manual && packingOpen" ref="packingDialog" class="panel appointment-dialog" aria-labelledby="packing-dialog-title" @cancel.prevent="!writingPlan && closePacking()" @click.self="!writingPlan && closePacking()">
      <div class="d-flex align-items-start justify-content-between gap-2 mb-2">
        <div>
          <h2 id="packing-dialog-title" class="h4 mb-1">준비물 추천</h2>
          <p class="small text-secondary mb-0">일정에 맞춰 준비물을 추천받으면 여행 전 준비가 끝나요.</p>
        </div>
        <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="writingPlan" @click="closePacking">닫기</button>
      </div>
      <TripPackingGuide :trip="trip" :disabled="deleting || tripConflict || scheduleConflict" @busy="writingPlan = $event" @session-expired="requireLogin" @complete="closePacking" />
    </dialog>
    <dialog v-if="trip && externalSelection" ref="externalDialog" class="panel appointment-dialog" aria-labelledby="external-place-register-title" @cancel.prevent="!writingPlan && closeExternalPlace()">
      <ExternalPlaceRegistrationForm :trip="trip" :selection="externalSelection" :initial-day="selectedDay || 1"
        :saving="writingPlan" :error="externalError" :conflict="externalConflict"
        @save="saveExternalPlace" @close="closeExternalPlace" @reload="load" />
    </dialog>
    <dialog v-if="trip && !manual && editingSchedule" ref="scheduleDialog" class="panel appointment-dialog" aria-labelledby="appointment-dialog-title" @cancel.prevent="!writingPlan && closeSchedule()">
      <h2 id="appointment-dialog-title" class="visually-hidden">{{ editingFlight ? '확정 항공편 등록' : editingFixed ? '약속 직접 등록' : '일정 직접 등록' }}</h2>
      <TripItineraryForm
        :key="`modal-${editingFlight ? 'flight' : 'schedule'}-${draftItem?.id ?? 'new'}-${flightValuesId}`"
        :trip="trip" :items="items" :item="draftItem" :destination="selectedPlace"
        :flight="editingFlight" :fixed="editingFixed" :initial-day="selectedDay || 1" :initial-city-id="scheduleCityId" :initial-title="initialScheduleTitle" :flight-prefill="flightValues"
        :saving="writingPlan" :error="scheduleError" :conflict="scheduleConflict || tripConflict"
        @save="(data) => changeItinerary(draftItem ? 'patch' : 'post', draftItem, data)" @close="closeSchedule" @reload="load"
      />
    </dialog>
  </section>
</template>

<style scoped>
.appointment-dialog { width: min(42rem, calc(100vw - 2rem)); max-height: calc(100dvh - 2rem); overflow-y: auto; margin: auto; border: 1px solid var(--line); }
.transport-dialog { width: min(60rem, calc(100vw - 2rem)); }
.appointment-dialog::backdrop { background: rgb(20 32 44 / 40%); }
:global(body:has(.appointment-dialog[open])) { overflow: hidden; }
.trip-phase-tabs { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .75rem; margin: 1.25rem 0 1.5rem; }
.trip-phase-tabs button { border: 1px solid var(--line); border-radius: var(--radius); color: var(--ink); background: var(--white); padding: 1rem .5rem; }
.trip-phase-tabs button.selected { background: #cfdffa; border-color: #8fb0e8; color: #1f3f7a; }
.trip-phase-tabs button.selected small { color: #3a5a8c; }
.trip-phase-tabs small { display: block; margin-top: .3rem; color: var(--muted); }
.trip-workspace { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1.25rem; align-items: start; }
.trip-workspace > *, .trip-manual-tools > * { min-width: 0; overflow-wrap: anywhere; }
.schedule-only { grid-column: 1 / -1; }
.itinerary-row[aria-pressed='true'] { background: #e4eefc !important; box-shadow: inset 4px 0 0 #5b8def; }
.itinerary-row .time-chip { flex-shrink: 0; white-space: nowrap; }
.trip-manual-tools { grid-column: 1 / -1; display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
.trip-manual-tools .panel { margin: 0; }
.trip-manual-tools .app-sidebar { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: .5rem; }
.trip-manual-tools .sidebar-link { width: auto !important; }
.trip-review-actions { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 1.5rem; }
@media (max-width: 767px) { .trip-workspace, .trip-manual-tools { grid-template-columns: minmax(0, 1fr); } .trip-phase-tabs { gap: .4rem; } .trip-manual-tools .app-sidebar { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
