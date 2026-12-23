<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import ApiNotice from './ApiNotice.vue'
import AssistantConversation from './AssistantConversation.vue'
import PlaceMention from './PlaceMention.vue'
import ScheduleValidationReport from './ScheduleValidationReport.vue'
import { api } from '../api/client.js'
import { defaultEndTime } from '../api/trips.js'
import { placeMapLabel, placeMapLink } from '../api/placeLinks.js'
import { chatError } from '../api/assistant.js'
import { conditionFeedback } from '../api/tripConsult.js'
import { googlePlaceLink, placeResolutionIssues } from '../api/tripConsult.js'
import { consultThemeGroups, hasTheme, maxSelectedThemes, selectedThemeCount, themeAvailable, toggleTheme } from '../api/consultThemes.js'
import {
  arrangeSchedule, buildEdits, changeLabels, conditionChips, consultError, draftRows, editError, groupRows, moveRow, retimeRow, toggleRemove, consultPreview, createDraft, draftError, firstSelectable, getConditions, placeCheckNotes,
  listTripSessions, mealLabels, noMatchingPlacesFeedback, paceChipLabels, placeInput, remainingRecommendations, saveConditions, scheduleView, startTripSession, withoutChip,
} from '../api/tripConsult.js'
import { approveTripProposal, canApproveProposal, effectiveProposalStatus, getReplanHistory, getTripProposal, proposalError, proposalNotes } from '../api/tripProposals.js'

function draftPlaceLink(row) {
  if (row.kakaoPlaceId) return `https://place.map.kakao.com/${row.kakaoPlaceId}`
  if (row.googlePlaceId && rowCountry(row) !== 'KR') return googlePlaceLink(row.title, row.googlePlaceId)
  return placeMapLink(row.title, rowCountry(row), rowCityName(row))
}
function rowCountry(row) { return props.trip.cities.find(entry => entry.city_id === row.cityId)?.country_code || tripCountry.value }
function rowCityName(row) { return props.trip.cities.find(entry => entry.city_id === row.cityId)?.name_ko || tripCityName.value }

const props = defineProps({ trip: { type: Object, required: true }, items: { type: Array, required: true }, disabled: Boolean, purpose: { type: String, default: 'GENERATE' } })
const replan = computed(() => props.purpose === 'REPLAN')
const emit = defineEmits(['changed', 'busy', 'session-expired', 'packing', 'transport'])
const route = useRoute()
const tripCountry = computed(() => {
  const countries = [...new Set(props.trip.cities.map(city => city.country_code))]
  return countries.length === 1 ? countries[0] : ''
})
const tripCityName = computed(() => props.trip.cities.length === 1 ? props.trip.cities[0].name_ko : '')

const sessions = ref([]), session = ref(null), conditions = ref(null), proposal = ref(null), earlier = ref(null)
const chosen = ref(''), placeNames = ref({}), scheduleValidation = ref(null)
const loading = ref(true), operation = ref(''), error = ref(''), notice = ref(''), dateNotice = ref(false)
const placeNotes = ref([]), arranging = ref(false), working = ref([]), editingKey = ref(''), editNotice = ref('')
const conversationBusy = ref(false), now = ref(Date.now())
const placeFeedback = ref('')
const placeIssues = ref([]), excludedRecommendations = ref([])
const confirmedPlaces = ref([])
const noteError = ref('')
const themesOpen = ref(false)
let disposed = false, token = 0
const readRequest = new AbortController()
const clock = setInterval(() => { now.value = Date.now() }, 15000)

const pending = computed(() => !!operation.value || conversationBusy.value)
const locked = computed(() => props.disabled || pending.value)
const chips = computed(() => conditionChips(conditions.value))
const selectedThemes = computed(() => selectedThemeCount(conditions.value?.notes))
const alternatives = computed(() => remainingRecommendations(conditions.value, props.items, candidate.value))
const status = computed(() => (proposal.value ? effectiveProposalStatus(proposal.value, now.value) : null))
const preview = computed(() => consultPreview(proposal.value ? { ...proposal.value, status: status.value } : null))
const stale = computed(() => status.value === 'VALIDATED' && proposal.value.base_plan_version !== props.trip.plan_version)
const approved = computed(() => status.value === 'APPROVED')
const selectable = computed(() => (proposal.value?.candidates ?? []).filter((candidate) => candidate.selectable))
const candidate = computed(() => (status.value === 'VALIDATED' && !stale.value
  ? proposal.value.candidates.find((row) => row.key === chosen.value) ?? null : null))
const changedIds = computed(() => (approved.value ? (proposal.value.after_snapshot?.items ?? []).map((row) => row.id) : []))
const editing = computed(() => !!candidate.value || arranging.value)
const days = computed(() => (editing.value
  ? groupRows(working.value, placeNames.value)
  : scheduleView(props.items, null, placeNames.value, changedIds.value)))
const edits = computed(() => (editing.value ? buildEdits(working.value) : []))
const messages = computed(() => {
  const source = candidate.value ?? (status.value === 'REJECTED' ? proposal.value?.candidates?.[0] : null)
  return proposalNotes([...(source?.issues ?? []), ...(source?.warnings ?? [])])
})
// The editable list is rebuilt only when a different draft (or candidate) is shown, never while it is being edited.
watch(() => [candidate.value?.key, proposal.value?.id, props.trip.plan_version, arranging.value], resetWorking, { immediate: true })
function resetWorking() {
  working.value = candidate.value ? draftRows(props.items, candidate.value, placeNames.value)
    : arranging.value ? draftRows(props.items, null) : []
  editingKey.value = ''; editNotice.value = ''
}
function applyEdit(result) {
  scheduleValidation.value = null
  working.value = result.rows
  editNotice.value = result.blocked ?? ''
}
const shift = (row, direction) => applyEdit(moveRow(working.value, row.key, direction, dayOptions.value.length))
const retime = (row, values) => applyEdit(retimeRow(working.value, row.key, values))
function removeRow(row) {
  scheduleValidation.value = null
  working.value = toggleRemove(working.value, row.key)
  editingKey.value = ''; editNotice.value = ''
}
const toggleTime = (row) => { editingKey.value = editingKey.value === row.key ? '' : row.key }
function startArranging() { if (!locked.value) { arranging.value = true; notice.value = '' } }
const stopArranging = () => { arranging.value = false }
async function saveArrangement() {
  if (!edits.value.length) return
  await run('arrange', async () => {
    const data = await arrangeSchedule(session.value.id, props.trip.plan_version, edits.value)
    if (disposed) return
    conditions.value = data.conditions
    arranging.value = false
    await loadProposal(data.proposal.id)
    await checkSavedSchedule()
    emit('changed')
  }, (issue) => editError(issue) ?? proposalError(issue))
}
const canApply = computed(() => !!candidate.value && canApproveProposal(proposal.value, props.trip.plan_version, chosen.value, now.value))
const dayOptions = computed(() => Array.from({ length: Math.min(props.trip.duration_days, 60) }, (_, index) => index + 1))

onBeforeUnmount(() => { disposed = true; readRequest.abort(); clearInterval(clock); emit('busy', false) })

// 조건을 바꾸거나 새 초안을 만들어도 직전 초안은 남겨 두어, 비교하거나 되돌릴 수 있게 한다.
function keepEarlier() {
  const row = proposal.value
  if (row && row.candidates?.length && !['APPROVED', 'CANCELLED'].includes(row.status)) earlier.value = row
}
function swapEarlier() {
  const row = earlier.value
  if (!row) return
  earlier.value = proposal.value && proposal.value.candidates?.length ? proposal.value : null
  proposal.value = row; chosen.value = row.selected_key ?? firstSelectable(row); placeFeedback.value = ''; notice.value = ''
}

function fail(issue, describe = consultError) {
  if (disposed) return
  if (operation.value === 'draft') {
    placeIssues.value = placeResolutionIssues(issue)
    if (placeIssues.value.length) { proposal.value = null; chosen.value = ''; arranging.value = false }
  }
  const feedback = conditionFeedback(issue)
  if (feedback) {
    if (operation.value === 'edit') { noteError.value = feedback; return }
    placeFeedback.value = feedback
    if (operation.value === 'draft') {
      keepEarlier(); proposal.value = null; chosen.value = ''; arranging.value = false
    }
    return
  }
  scheduleValidation.value = issue.response?.data?.error?.fields?.validation ?? null
  if (issue.response?.status === 401) emit('session-expired')
  else error.value = describe(issue)
}

async function run(name, action, describe) {
  if (operation.value || props.disabled || disposed) return
  operation.value = name
  emit('busy', true)
  error.value = ''; notice.value = ''; placeFeedback.value = ''; placeNotes.value = []; scheduleValidation.value = null
  try { await action() } catch (issue) { fail(issue, describe) }
  finally { if (!disposed) { operation.value = ''; emit('busy', false) } }
}

async function checkSavedSchedule() {
  try {
    const { data } = await api.post(`trips/${props.trip.id}/itinerary-validation/`, {})
    if (!disposed) scheduleValidation.value = data
  } catch {
    if (!disposed) notice.value = '일정은 반영했어요. 이동시간 검증 결과는 일정 검증에서 다시 확인해 주세요.'
  }
}

async function loadProposal(id) {
  if (proposal.value && proposal.value.id !== id) keepEarlier()
  proposal.value = null; chosen.value = ''; placeFeedback.value = ''
  if (!id) return
  const row = await getTripProposal(props.trip.id, id, readRequest.signal)
  if (disposed) return
  if (row.status === 'APPROVED' && !row.after_snapshot) {
    // The saved snapshot comes with the change history, so a reload can still mark the applied rows.
    const history = await getReplanHistory(props.trip.id, 1, readRequest.signal).catch(() => null)
    row.after_snapshot = history?.results.find((entry) => entry.id === row.id)?.after_snapshot ?? null
  }
  if (disposed) return
  proposal.value = row
  placeFeedback.value = noMatchingPlacesFeedback(row)
  chosen.value = row.selected_key ?? firstSelectable(row)
  const ids = [...new Set(row.candidates.flatMap((entry) => entry.changes.map((change) => change.destination_id).filter(Boolean)))]
  await Promise.allSettled(ids.map(async (id) => {
    const { data } = await api.get(`destinations/${id}/`, { signal: readRequest.signal })
    if (!disposed) placeNames.value[id] = data.name
  }))
}

async function open(entry) {
  confirmedPlaces.value = []
  placeIssues.value = []; excludedRecommendations.value = []
  const mine = ++token
  session.value = entry; conditions.value = null; proposal.value = null; earlier.value = null; placeFeedback.value = ''; noteError.value = ''; dateNotice.value = false; themesOpen.value = false
  try {
    const data = await getConditions(entry.id, readRequest.signal)
    if (disposed || mine !== token) return
    conditions.value = data
    await loadProposal(data.last_proposal_id)
  } catch (issue) { if (mine === token) fail(issue, (e) => chatError(e)) }
}

async function load() {
  loading.value = true; error.value = ''
  try {
    const rows = await listTripSessions(props.trip.id, readRequest.signal)
    if (disposed) return
    sessions.value = rows
    // A deep link keeps its session when it belongs to this trip; otherwise resume the latest consultation.
    const wanted = rows.find((row) => String(row.id) === String(route.query.session)) ?? rows[0]
    if (wanted) await open(wanted)
  } catch (issue) { fail(issue, (e) => chatError(e)) }
  finally { if (!disposed) loading.value = false }
}

async function begin() {
  await run('start', async () => {
    const entry = await startTripSession(props.trip.id)
    if (disposed) return
    sessions.value = [entry, ...sessions.value]
    await open(entry)
  }, (issue) => chatError(issue, 'trip_id'))
}

async function choose(event) {
  const entry = sessions.value.find((row) => String(row.id) === event.target.value)
  if (entry && entry.id !== session.value?.id && !pending.value) await open(entry)
}

function onConditions(next) {
  confirmedPlaces.value = []
  placeIssues.value = []; excludedRecommendations.value = []
  conditions.value = next; placeFeedback.value = ''; noteError.value = ''
  if (proposal.value && next.last_proposal_id !== proposal.value.id) {
    keepEarlier(); proposal.value = null; chosen.value = ''; notice.value = ''
  }
}
function onConversationBusy(value) {
  conversationBusy.value = value
  if (value) placeFeedback.value = ''
}

async function edit(changes) {
  noteError.value = ''
  await run('edit', async () => {
    try {
      onConditions(await saveConditions(session.value.id, conditions.value.revision, changes))
    } catch (issue) {
      if (issue.response?.status === 409) onConditions(await getConditions(session.value.id, readRequest.signal))
      throw issue
    }
  })
}

const dropChip = (chip) => edit(withoutChip(conditions.value, chip))
async function editAirportBuffer(field, event) {
  const text = event.target.value.trim()
  const value = Number(text)
  if (!text || !Number.isInteger(value) || value < 0 || value > 720) {
    noteError.value = '공항 여유 시간은 0~720분 사이의 정수로 입력해 주세요.'
    event.target.value = conditions.value[field]
    return
  }
  await edit({ [field]: value })
}
const changePlace = (index, values) => edit({
  places: conditions.value.places.map((place, at) => placeInput(at === index ? { ...place, ...values } : place)),
})
function themeDisabled(value) {
  return locked.value || !conditions.value || (!hasTheme(conditions.value.notes, value)
    && (selectedThemes.value >= maxSelectedThemes || !themeAvailable(conditions.value, value)))
}
async function chooseTheme(value, event) {
  event.target.checked = hasTheme(conditions.value.notes, value)
  if (themeDisabled(value)) return
  const result = toggleTheme(conditions.value.notes, value)
  if (result.error) { noteError.value = result.error; return }
  await edit({ notes: result.notes })
}

async function makeDraft() {
  if (!props.trip.start_date) { dateNotice.value = true; return }
  dateNotice.value = false
  await run('draft', async () => {
    placeIssues.value = []
    const data = await createDraft(session.value.id, conditions.value.revision, props.trip.plan_version, props.purpose, excludedRecommendations.value, confirmedPlaces.value)
    if (disposed) return
    conditions.value = data.conditions
    placeNotes.value = placeCheckNotes(data.place_checks)
    await loadProposal(data.proposal.id)
    if (!selectable.value.length && !placeFeedback.value) notice.value = '조건에 맞는 승인 가능한 일정을 찾지 못했어요. 조건을 바꿔 다시 만들어 보세요.'
  }, draftError)
  // Conditions remain available for retry; failed condition validation clears the earlier draft.
}

async function prioritizeCandidate(place) {
  if (locked.value) return
  if (conditions.value.places.length >= 8) {
    notice.value = '꼭 갈 장소는 최대 8곳이에요. 기존 장소 조건을 뺀 뒤 선택해 주세요.'
    return
  }
  const revision = conditions.value.revision
  await edit({ places: [...conditions.value.places.map(placeInput), { query: place.query, day_index: null, meal: null }] })
  if (conditions.value.revision > revision) await makeDraft()
}

async function excludeRecommendation(query) {
  if (!placeIssues.value.some(row => row.query === query && row.origin === 'recommendation')) return
  excludedRecommendations.value = [...new Set([...excludedRecommendations.value, query])]
  await makeDraft()
}

async function confirmPlace(issue) {
  if (!issue.confirmation) return
  const { query, city_id, google_place_id } = issue.confirmation
  confirmedPlaces.value = [...confirmedPlaces.value.filter(row => row.query !== query), { query, city_id: Number(city_id), google_place_id }]
  await makeDraft()
}

async function apply() {
  if (!canApply.value) return
  await run('apply', async () => {
    const result = await approveTripProposal(props.trip.id, proposal.value.id, props.trip.plan_version, chosen.value, edits.value)
    if (disposed) return
    proposal.value = result; earlier.value = null
    await checkSavedSchedule()
    emit('changed')
  }, (issue) => editError(issue) ?? proposalError(issue))
}

watch(chosen, () => { scheduleValidation.value = null })
watch(() => props.trip.id, load, { immediate: true })
</script>

<template>
  <section id="trip-consult" class="consult" :aria-label="replan ? 'AI 일정 조정' : 'AI 일정 상담'">
    <div class="consult-grid">
      <section class="panel consult-chat" aria-labelledby="consult-title">
        <header class="consult-head">
          <h2 id="consult-title">{{ replan ? 'AI와 일정 조정' : 'AI와 일정 상담' }}</h2>
          <div v-if="session" class="consult-tools">
            <select v-if="sessions.length > 1" class="form-select form-select-sm" aria-label="상담 선택" :value="session.id" :disabled="locked" @change="choose">
              <option v-for="(row, index) in sessions" :key="row.id" :value="row.id">{{ row.title || `상담 ${sessions.length - index}` }} · {{ new Date(row.updated_at).toLocaleDateString('ko-KR') }}</option>
            </select>
            <button type="button" class="btn btn-sm btn-guide-outline" :disabled="locked" @click="begin">새 상담</button>
          </div>
        </header>

        <ApiNotice :loading="loading" :error="loading ? '' : (session ? '' : error)" @retry="load" />
        <div v-if="!loading && !session" class="consult-empty">
          <p v-if="replan" class="mb-3">일정이 밀렸거나 계획이 달라졌다면 AI와 대화하며 남은 일정을 어떻게 바꿀지 정해 보세요. 이미 지난 일정과 고정 일정은 바뀌지 않아요.</p>
          <p v-else class="mb-3">AI와 대화하며 걷는 정도, 가고 싶은 장소, 식사 시간 같은 조건을 정해 보세요. 등록한 도시·날짜·인원은 다시 묻지 않아요.</p>
          <button type="button" class="btn btn-guide-primary" :disabled="locked" @click="begin">{{ operation === 'start' ? '준비하고 있어요…' : 'AI와 상담 시작하기' }}</button>
        </div>

        <template v-if="session">
          <AssistantConversation :key="session.id" consult :purpose="purpose" :session-id="session.id" :disabled="props.disabled || !conditions || !!operation"
            :country-code="tripCountry" :city-name="tripCityName"
            :feedback="placeFeedback"
            :greeting="replan ? '일정이 어떻게 밀렸나요? 남은 시간과 체력, 빼거나 옮기고 싶은 일정, 새로 가고 싶은 곳을 알려 주세요.' : `${trip.cities.map((city) => city.name_ko).join('·')} ${trip.duration_days}일 일정이네요. 함께 가는 사람과 걷는 정도, 꼭 가고 싶은 곳을 알려 주세요.`"
            @conditions="onConditions" @busy="onConversationBusy" @session-expired="emit('session-expired')">
            <template #between>
              <section class="consult-conditions" aria-labelledby="consult-conditions-title">
                <div class="consult-conditions-head">
                  <h3 id="consult-conditions-title">반영한 조건</h3>
                  <button type="button" class="btn btn-sm btn-guide-outline" :disabled="locked || !conditions" @click="makeDraft">
                    {{ operation === 'draft' ? '초안 만드는 중…' : proposal ? '초안 다시 만들기' : '일정 초안 만들기' }}
                  </button>
                </div>
                <ul v-if="chips.length" class="consult-chips" aria-label="반영한 조건 목록">
                  <li v-for="chip in chips" :key="chip.key" :class="{ unresolved: chip.unresolved }">
                    <span>{{ chip.label }}<small v-if="chip.unresolved" class="d-block">{{ tripCountry ? placeMapLabel(tripCountry) : '지도' }}에서 확인</small></span>
                    <button type="button" :aria-label="`${chip.label} 조건 빼기`" :disabled="locked" @click="dropChip(chip)">×</button>
                  </li>
                </ul>
                <p v-else class="small text-secondary mb-2">‘여행 테마 선택’을 눌러 원하는 테마를 골라 주세요.</p>
                <p v-if="conditions && selectedThemes" class="small text-secondary mb-2">대화에 나온 표현(예: 야경 → 사진·풍경)에 맞는 테마는 자동으로 선택돼요. 원하지 않으면 ×로 빼 주세요.</p>
                <section v-if="conditions" class="consult-themes" aria-labelledby="consult-themes-title">
                  <h4 id="consult-themes-title">
                    <button type="button" class="consult-themes-toggle" :aria-expanded="themesOpen" aria-controls="consult-themes-body" @click="themesOpen = !themesOpen">
                      <span>여행 테마 선택</span>
                      <span class="consult-themes-count">{{ selectedThemes }} / {{ maxSelectedThemes }}개</span>
                      <span class="consult-themes-arrow" aria-hidden="true">▾</span>
                    </button>
                  </h4>
                  <div v-show="themesOpen" id="consult-themes-body">
                  <p class="small text-secondary mb-2">최대 3개까지 선택할 수 있어요. 고른 테마의 장소를 먼저 담고, 남는 자리는 다른 장소로 채워요.</p>
                  <fieldset v-for="(group, index) in consultThemeGroups" :key="group.title" class="consult-theme-group">
                    <legend>{{ index + 1 }}. {{ group.title }}</legend>
                    <div class="consult-theme-options">
                      <label v-for="value in group.options" :key="value" class="consult-theme-choice" :class="{ selected: hasTheme(conditions.notes, value), unavailable: !themeAvailable(conditions, value) }">
                        <input type="checkbox" :checked="hasTheme(conditions.notes, value)" :disabled="themeDisabled(value)" @change="chooseTheme(value, $event)">
                        <span>{{ value }}<small v-if="!themeAvailable(conditions, value)" class="d-block">이 지역 후보 없음</small></span>
                      </label>
                    </div>
                  </fieldset>
                  </div>
                  <p v-if="noteError" class="small text-danger mt-2 mb-0" role="alert">{{ noteError }}</p>
                </section>
                <details v-if="conditions" class="consult-edit">
                  <summary>여행 속도·이동·방문 시간</summary>
                  <div class="consult-edit-body">
                    <label>여행 속도
                      <select class="form-select form-select-sm" :value="conditions.pace ?? ''" :disabled="locked" @change="edit({ pace: $event.target.value || null })">
                        <option value="">정하지 않음</option><option v-for="(label, code) in paceChipLabels" :key="code" :value="code">{{ label }}</option>
                      </select>
                    </label>
                    <label class="consult-check"><input type="checkbox" :checked="conditions.walk_less" :disabled="locked" @change="edit({ walk_less: $event.target.checked })"> 걷는 거리를 줄여요</label>
                    <label class="consult-check"><input type="checkbox" :checked="conditions.allow_similar_places" :disabled="locked" @change="edit({ allow_similar_places: $event.target.checked })"> 같은 유형의 장소도 여러 곳 가고 싶어요</label>
                    <fieldset v-if="trip.trip_type === 'INTERNATIONAL'" class="consult-place">
                      <legend>공항 이동·수속 여유 시간</legend>
                      <label>도착 후 여유(분)
                        <input type="number" class="form-control form-control-sm" min="0" max="720" step="1"
                          :value="conditions.arrival_buffer_minutes ?? 120" :disabled="locked"
                          @change="editAirportBuffer('arrival_buffer_minutes', $event)" />
                      </label>
                      <label>출발 전 여유(분)
                        <input type="number" class="form-control form-control-sm" min="0" max="720" step="1"
                          :value="conditions.departure_buffer_minutes ?? 180" :disabled="locked"
                          @change="editAirportBuffer('departure_buffer_minutes', $event)" />
                      </label>
                      <p class="small text-secondary mb-0">입국 수속·공항 이동, 공항 이동·출국 준비를 포함한 계획값이에요. 실제 공항과 이동 거리에 맞춰 조정해 주세요. 변경한 값은 초안을 다시 만들어 반영하면 적용돼요.</p>
                    </fieldset>
                    <fieldset v-for="(place, index) in conditions.places" :key="`${place.query}-${index}`" class="consult-place">
                      <legend>꼭 갈 장소 · {{ place.name || place.query }}</legend>
                      <label>일차
                        <select class="form-select form-select-sm" :value="place.day_index ?? ''" :disabled="locked" @change="changePlace(index, { day_index: $event.target.value ? Number($event.target.value) : null })">
                          <option value="">정하지 않음</option><option v-for="day in dayOptions" :key="day" :value="day">{{ day }}일차</option>
                        </select>
                      </label>
                      <label>식사
                        <select class="form-select form-select-sm" :value="place.meal ?? ''" :disabled="locked" @change="changePlace(index, { meal: $event.target.value || null })">
                          <option value="">없음</option><option v-for="(label, code) in mealLabels" :key="code" :value="code">{{ label }}</option>
                        </select>
                      </label>
                    </fieldset>
                  </div>
                </details>
                <p v-if="dateNotice" class="notice-panel consult-notice" role="alert">
                  <span>여행 날짜를 정하면 일정 초안을 만들 수 있어요. 상담과 조건 정리는 그대로 이어서 할 수 있어요.</span>
                  <RouterLink class="btn btn-sm btn-guide-primary" :to="{ name: 'trip-edit', params: { id: trip.id } }">날짜 설정하기</RouterLink>
                </p>
              </section>
            </template>
          </AssistantConversation>
        </template>
        <ScheduleValidationReport v-if="scheduleValidation" :report="scheduleValidation" :items="items" class="mt-3" />
        <div v-if="placeIssues.length" class="notice-panel mt-3" role="alert">
          <div>
            <p class="mb-2">다음 장소를 확인하지 못했어요. 다른 장소로 자동 변경하지 않았어요.</p>
            <ul class="ps-3 mb-2">
              <li v-for="issue in placeIssues" :key="issue.query" class="mb-2">
                {{ issue.query }}
                <template v-if="issue.confirmation && issue.preview">
                  <small class="d-block">주소상 여행 도시와 달라 확인이 필요해요: {{ issue.preview.name }} · {{ issue.preview.address }}</small>
                  <a :href="issue.preview.map_url" target="_blank" rel="noopener noreferrer" class="small">Google Maps에서 위치 확인 ↗</a>
                  <small v-for="(attribution, index) in issue.preview.attributions ?? []" :key="index" class="d-block">{{ attribution.provider }}</small>
                  <button class="btn btn-sm btn-guide-outline ms-2" :disabled="locked" @click="confirmPlace(issue)">이 장소가 맞아요 · {{ issue.confirmation.city_name }} 일정에 포함</button>
                </template>
                <div v-for="option in issue.options ?? []" :key="option.confirmation.google_place_id" class="mt-2">
                  <small class="d-block">{{ option.preview.name }} · {{ option.preview.address }}</small>
                  <a :href="option.preview.map_url" target="_blank" rel="noopener noreferrer" class="small">Google Maps에서 이름·위치 확인 ↗</a>
                  <small v-for="(attribution, index) in option.preview.attributions ?? []" :key="index" class="d-block">{{ attribution.provider }}</small>
                  <button class="btn btn-sm btn-guide-outline ms-2" :disabled="locked" @click="confirmPlace(option)">이 장소가 맞아요 · {{ option.confirmation.city_name }} 일정에 포함</button>
                </div>
                <button v-if="issue.origin === 'recommendation'" class="btn btn-sm btn-guide-outline ms-2" :disabled="locked" @click="excludeRecommendation(issue.query)">이 추천 제외하고 다시 만들기</button>
                <small v-else class="d-block">반영한 조건에서 장소명을 확인해 주세요.</small>
              </li>
            </ul>
            <button class="btn btn-sm btn-guide-outline" :disabled="locked" @click="makeDraft">다시 검색</button>
          </div>
        </div>
        <p v-if="error && session" class="alert alert-danger mt-3 mb-0" role="alert">{{ error }}
          <button v-if="!operation" type="button" class="btn btn-link btn-sm p-0 ms-2" @click="error = ''">닫기</button></p>
      </section>

      <section class="panel consult-draft" aria-labelledby="consult-draft-title" aria-live="polite">
        <header class="consult-head">
          <h2 id="consult-draft-title">일정 초안</h2>
          <span class="consult-badge" :class="preview.tone">{{ preview.label }}</span>
        </header>

        <p v-if="arranging" class="small text-secondary consult-lead">AI 없이 지금 저장된 일정을 바로 고쳐요. 저장하면 여행 일정에 바로 반영돼요.</p>
        <p v-else-if="approved" class="small text-secondary consult-lead">여행 일정에 저장했어요. 변경 내용은 <RouterLink :to="{ name: 'trip-proposals', params: { id: trip.id } }">변경 이력</RouterLink>에서 확인할 수 있어요.</p>
        <p v-else class="small text-secondary consult-lead">꼭 갈 장소를 먼저 넣고, AI 추천은 같은 유형이 하루에 반복되지 않게 골라요. 남은 장소는 다른 추천 후보로 보관해요.</p>
        <p v-if="trip.trip_type === 'INTERNATIONAL' && candidate && !approved" class="small text-secondary">초안을 반영하면 첫날 출국·마지막 날 입국 준비 일정도 추가해요. 이미 등록된 항공 일정은 유지하며 항공편과 시각은 직접 정해 주세요.</p>
        <p v-if="trip.trip_type === 'INTERNATIONAL' && conditions" class="small text-secondary">공항 여유 시간 · 도착 후 {{ conditions.arrival_buffer_minutes ?? 120 }}분 / 출발 전 {{ conditions.departure_buffer_minutes ?? 180 }}분을 확보해요. ‘여행 속도·이동·방문 시간’에서 바꿀 수 있어요.</p>
        <p v-if="earlier && !operation" class="small consult-lead" role="status">
          {{ proposal ? '직전에 만든 초안이 남아 있어요.' : '조건을 바꿔서 이전 초안을 닫았어요.' }}
          <button type="button" class="btn btn-link btn-sm p-0 align-baseline" :disabled="locked" @click="swapEarlier">{{ proposal ? '이전 초안과 바꿔 보기' : '이전 초안 다시 보기' }}</button>
        </p>
        <p v-if="candidate && items.length" class="small text-secondary">‘기존’은 저장된 일정이고, 연두색은 이번 초안에서 추가하거나 바꾸는 일정이에요.</p>

        <p v-if="stale" class="notice-panel consult-notice">여행 일정이 바뀌었거나 승인 기한이 지났어요. 조건을 확인하고 초안을 다시 만들어 주세요.</p>
        <p v-else-if="status === 'EXPIRED'" class="notice-panel consult-notice">승인 기한이 지났어요. 초안을 다시 만들어 주세요.</p>
        <p v-if="notice" class="small text-secondary" role="status">{{ notice }}</p>
        <p v-if="placeFeedback" class="notice-panel consult-notice" role="status">{{ placeFeedback }}</p>
        <ul v-if="placeNotes.length" class="small text-secondary ps-3 mb-2" role="status">
          <li v-for="note in placeNotes" :key="note">{{ note }}</li>
        </ul>
        <details v-if="proposal && alternatives.length" class="mb-3">
          <summary>다른 추천 후보 ({{ alternatives.length }}곳)</summary>
          <p class="small text-secondary mt-2">원하는 장소를 꼭 갈 장소로 고르면 우선 반영해 초안을 다시 만들어요.</p>
          <ul class="ps-3">
            <li v-for="place in alternatives" :key="place.query" class="mb-2">
              <span>{{ place.query }} <small class="text-secondary">{{ place.type_label }}</small></span>
              <button type="button" class="btn btn-sm btn-guide-outline ms-2" :disabled="locked" @click="prioritizeCandidate(place)">꼭 갈 장소로 선택</button>
            </li>
          </ul>
        </details>
        <div v-if="selectable.length > 1 && candidate" class="consult-options" role="group" aria-label="초안 후보">
          <button v-for="(row, index) in selectable" :key="row.key" type="button" :class="{ selected: chosen === row.key }" :aria-pressed="chosen === row.key" :disabled="locked" @click="chosen = row.key">안 {{ index + 1 }}</button>
        </div>

        <div v-if="days.length" class="consult-days">
          <section v-for="group in days" :key="group.day" class="consult-day">
            <h3>{{ group.day }}일차</h3>
            <ol>
              <li v-for="(row, position) in group.rows" :key="row.key" :class="{ changed: row.change && row.change !== 'REMOVE', removed: row.change === 'REMOVE', editable: editing && row.movable && !row.removed }">
                <span class="consult-dot" aria-hidden="true"></span>
                <button v-if="editing && row.movable && !row.removed" type="button" class="consult-time consult-time-btn" :aria-expanded="editingKey === row.key" :aria-label="`${row.title} 시간과 일차 바꾸기`" :disabled="locked" @click="toggleTime(row)">{{ row.time || '시간 미정' }}</button>
                <time v-else class="consult-time">{{ row.time || '시간 미정' }}</time>
                <span class="consult-title">
                  <a v-if="row.googlePlaceId || row.kakaoPlaceId" :href="draftPlaceLink(row)" target="_blank" rel="noopener noreferrer">{{ row.title }}</a>
                  <PlaceMention v-else-if="!row.notPlace && (row.destinationId || session)" :key="`${row.destinationId}-${row.title}`" :session-id="session?.id ?? null" :destination-id="row.destinationId ?? null" :name="row.title" :country-code="rowCountry(row)" :city-name="rowCityName(row)" />
                  <template v-else>{{ row.title }}</template>
                  <span v-if="row.change" class="visually-hidden"> — </span><em v-if="row.change" class="consult-change">{{ changeLabels[row.change] }}</em>
                  <small v-else-if="candidate" class="consult-existing">기존</small>
                  <small v-if="row.arrival" class="d-block text-secondary">{{ row.arrival }}</small>
                  <small v-if="row.from" class="d-block text-secondary">기존 {{ row.from }}</small>
                  <small v-if="row.unverified" class="d-block text-secondary">위치와 운영 여부 미확인</small>
                  <small v-if="row.googlePlaceId" class="d-block text-secondary">Google Maps 장소 연결 · 운영시간 미확인</small>
                  <small v-if="row.kakaoPlaceId" class="d-block text-secondary">카카오맵 장소 연결 · 운영시간 미확인</small>
                  <a v-if="row.unverified && draftPlaceLink(row)" :href="draftPlaceLink(row)" target="_blank" rel="noopener noreferrer" class="small d-block mt-1">{{ placeMapLabel(rowCountry(row)) }}에서 장소 확인 ↗</a>
                </span>
                <span v-if="editing && row.movable && !row.removed" class="consult-move">
                  <button type="button" :disabled="locked || (position === 0 && group.day === 1)" :aria-label="`${row.title} 위로`" @click="shift(row, -1)">↑</button>
                  <button type="button" :disabled="locked || (position === group.rows.length - 1 && group.day === dayOptions.length)" :aria-label="`${row.title} 아래로`" @click="shift(row, 1)">↓</button>
                  <button type="button" class="consult-remove" :disabled="locked" :aria-label="`${row.title} 일정 빼기`" title="이 일정 빼기" @click="removeRow(row)">×</button>
                </span>
                <span v-else-if="editing && row.userRemoved" class="consult-move">
                  <button type="button" class="consult-restore" :disabled="locked" :aria-label="`${row.title} 일정 되돌리기`" @click="removeRow(row)">되돌리기</button>
                </span>
                <div v-if="editingKey === row.key" class="consult-retime">
                  <label>일차
                    <select class="form-select form-select-sm" :value="row.day" :disabled="locked" @change="retime(row, { day: $event.target.value })">
                      <option v-for="day in dayOptions" :key="day" :value="day">{{ day }}일차</option>
                    </select>
                  </label>
                  <label>시작
                    <input class="form-control form-control-sm" type="time" :value="row.start ?? ''" :disabled="locked" @change="retime(row, { start: $event.target.value })" />
                  </label>
                  <label>종료
                    <input class="form-control form-control-sm" type="time" :value="row.end ?? ''" :disabled="locked || !row.start" @change="retime(row, { end: $event.target.value })" />
                  </label>
                  <p class="small text-secondary mb-0">시간을 정하지 않으면 기본 1시간으로 잡아요.</p>
                  <button v-if="row.start" type="button" class="btn btn-sm btn-outline-secondary" :disabled="locked" @click="retime(row, { start: '' })">시간 지우기</button>
                </div>
              </li>
            </ol>
          </section>
        </div>
        <p v-else class="text-secondary consult-placeholder">
          {{ proposal ? '표시할 일정이 없어요.' : '아직 여행 일정이 없어요. 상담으로 조건을 정한 뒤 일정 초안을 만들어 보세요.' }}
        </p>
        <p v-if="!proposal && days.length" class="small text-secondary">지금 저장된 일정이에요. 초안을 만들면 바뀌는 부분을 표시해 드려요.</p>

        <p v-if="editNotice" class="small text-danger" role="alert">{{ editNotice }}</p>
        <p v-if="edits.length" class="small text-secondary">
          일정을 직접 바꿨어요. 저장하거나 반영하면 이 내용대로 저장되고, 뺀 일정은 지워져요.
          <button type="button" class="btn btn-link btn-sm p-0 align-baseline" :disabled="locked" @click="resetWorking">처음 초안으로 되돌리기</button>
        </p>
        <ul v-if="messages.length" class="consult-messages small text-secondary" aria-label="확인할 내용"><li v-for="text in messages" :key="text">{{ text }}</li></ul>

        <footer class="consult-footer">
          <template v-if="arranging">
            <button type="button" class="btn btn-guide-primary w-100 consult-apply" :disabled="locked || !edits.length" @click="saveArrangement">
              {{ operation === 'arrange' ? '저장 중…' : '수정 내용 저장하기' }}
            </button>
            <button type="button" class="btn btn-outline-secondary w-100 mt-2" :disabled="locked" @click="stopArranging">수정 취소</button>
          </template>
          <template v-else>
            <button type="button" class="btn btn-guide-primary w-100 consult-apply" :disabled="locked || !canApply" @click="apply">
              {{ operation === 'apply' ? '반영 중…' : approved ? '반영 완료' : '이 일정 반영하기' }}
            </button>
            <button v-if="!candidate && days.length" type="button" class="btn btn-outline-secondary w-100 mt-2" :disabled="locked" @click="startArranging">
              {{ approved ? '일정 다시 수정하기' : '저장된 일정 수정하기' }}
            </button>
            <button v-if="!approved && !candidate && days.length && !replan" type="button" class="btn btn-guide-outline w-100 mt-2" :disabled="locked" @click="emit('transport')">교통편 등록하기</button>
            <button v-if="approved && !replan" type="button" class="btn btn-guide-outline w-100 mt-2" :disabled="locked" @click="emit('transport')">다음 단계 · 교통편 정하기</button>
            <button v-if="approved && !replan" type="button" class="btn btn-guide-outline w-100 mt-2" :disabled="locked" @click="emit('packing')">다음 단계 · 준비물 추천</button>
          </template>
        </footer>
      </section>
    </div>
  </section>
</template>

<style scoped>
.consult { margin-bottom: 1.5rem; }
.consult-grid { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: 1.25rem; align-items: start; }
.consult-grid > .panel { min-width: 0; overflow-wrap: anywhere; margin: 0; border-radius: 1.1rem; padding: 1.5rem; }
.consult-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .75rem; margin-bottom: 1rem; }
.consult-head h2 { margin: 0; font-size: 1.6rem; }
.consult-tools { display: flex; align-items: center; gap: .5rem; max-width: 100%; }
.consult-tools .btn { flex: none; white-space: nowrap; }
.consult-tools select { min-width: 0; max-width: 12rem; }
.consult-empty { padding: 1.25rem; border-radius: var(--radius); background: var(--soft); }

.consult-conditions { margin: 1rem 0; padding-top: 1rem; border-top: 1px solid var(--line); }
.consult-conditions-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .5rem; margin-bottom: .6rem; }
.consult-conditions-head h3 { margin: 0; font-size: 1rem; font-weight: 500; color: var(--muted); }
.consult-chips { display: flex; flex-wrap: wrap; gap: .5rem; list-style: none; margin: 0 0 .5rem; padding: 0; }
.consult-chips li { display: inline-flex; align-items: center; gap: .35rem; padding: .35rem .5rem .35rem .85rem; border-radius: 999px; background: var(--accent); border: 1px solid var(--accent-2); max-width: 100%; }
.consult-chips li.unresolved { background: #fbf1dc; border: 1px dashed #c9a24b; }
.consult-chips button { border: 0; background: transparent; width: 1.5rem; height: 1.5rem; border-radius: 50%; line-height: 1; color: var(--muted); }
.consult-chips button:hover:not(:disabled) { background: rgba(0, 0, 0, .08); }
.consult-edit summary { cursor: pointer; color: var(--muted); font-size: .9rem; }
.consult-edit-body { display: grid; gap: .6rem; margin-top: .6rem; }
.consult-edit-body label { display: grid; gap: .2rem; font-size: .85rem; }
.consult-check { display: flex !important; align-items: center; gap: .4rem; }
.consult-place { display: grid; grid-template-columns: 1fr 1fr; gap: .5rem; padding: .6rem; border: 1px solid var(--line); border-radius: var(--radius); min-width: 0; }
.consult-place legend { float: none; width: auto; font-size: .85rem; font-weight: 600; margin: 0; padding: 0 .3rem; }
.consult-themes { margin: 1rem 0; }
.consult-themes h4 { margin: 0; font-size: .95rem; font-weight: 600; }
.consult-themes-toggle { display: flex; align-items: center; gap: .5rem; width: 100%; padding: .65rem .9rem; border: 1px solid var(--line); border-radius: .7rem; background: var(--white); color: var(--ink); font: inherit; text-align: left; }
.consult-themes-toggle:hover, .consult-themes-toggle[aria-expanded='true'] { background: var(--soft); }
.consult-themes-count { margin-left: auto; font-size: .85rem; font-weight: 400; color: var(--muted); }
.consult-themes-arrow { color: var(--muted); }
.consult-themes-toggle[aria-expanded='true'] .consult-themes-arrow { transform: rotate(180deg); }
#consult-themes-body { margin-top: .5rem; }
.consult-theme-group { border: 1px solid var(--line); border-radius: .7rem; padding: .65rem; margin: .65rem 0; min-width: 0; }
.consult-theme-group legend { float: none; width: auto; margin: 0; padding: 0 .3rem; font-size: .85rem; font-weight: 600; }
.consult-theme-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .5rem; }
.consult-theme-choice { display: flex; align-items: center; gap: .5rem; padding: .6rem; border: 1px solid var(--line); border-radius: .5rem; font-size: .85rem; cursor: pointer; }
.consult-theme-choice input { accent-color: #6d9148; flex-shrink: 0; }
.consult-theme-choice.selected { background: var(--accent); border-color: var(--accent-2); }
.consult-theme-choice.unavailable { color: var(--muted); background: var(--soft); }
.consult-theme-choice small { font-size: .72rem; }
.consult-notice { margin: .75rem 0 0; flex-wrap: wrap; }

.consult-badge { padding: .25rem .8rem; border-radius: .5rem; font-size: .9rem; background: #dbe5f2; color: #4a6280; }
.consult-badge.done { background: var(--accent); color: #3d5a1d; }
.consult-badge.blocked { background: #f6e1de; color: #8a3b32; }
.consult-badge.idle { background: var(--soft); color: var(--muted); }
.consult-options { display: flex; gap: .5rem; margin-bottom: .75rem; }
.consult-options button { border: 1px solid var(--line); background: var(--white); border-radius: 999px; padding: .2rem .8rem; }
.consult-options button.selected { background: #dbe5f2; border-color: #4a6280; }

.consult-day h3 { font-size: 1.05rem; font-weight: 700; margin: 1rem 0 .35rem; padding-bottom: .35rem; border-bottom: 1px solid var(--line); }
.consult-day ol { list-style: none; margin: 0; padding: 0; }
.consult-day li { position: relative; display: grid; grid-template-columns: 1.5rem 4.2rem minmax(0, 1fr) auto; align-items: start; gap: .25rem; padding: .55rem .5rem; border-radius: .6rem; }
.consult-day li + li::before { content: ''; position: absolute; left: calc(.5rem + .4rem - 1px); top: -.55rem; height: 1.1rem; border-left: 2px solid #c8ced6; }
.consult-dot { width: .8rem; height: .8rem; margin-top: .4rem; border-radius: 50%; background: #aab2bc; justify-self: center; position: relative; z-index: 1; }
.consult-day li.changed { background: var(--accent); }
.consult-day li.changed .consult-dot { background: #7bb04d; }
.consult-day li.removed { opacity: .6; }
.consult-day li.removed .consult-title { text-decoration: line-through; }
.consult-time { font-variant-numeric: tabular-nums; color: var(--ink); }
.consult-time-btn { border: 0; background: transparent; padding: 0; text-align: left; cursor: pointer; border-bottom: 1px dashed var(--muted); width: fit-content; }
.consult-time-btn:hover:not(:disabled), .consult-time-btn[aria-expanded='true'] { color: #1f3f7a; border-bottom-color: #1f3f7a; }
.consult-move { display: inline-flex; gap: .2rem; }
.consult-move button { border: 1px solid var(--line); background: var(--white); border-radius: .4rem; width: 1.8rem; height: 1.8rem; line-height: 1; padding: 0; }
.consult-move button:disabled { opacity: .35; }
.consult-move .consult-remove { color: #a3453a; margin-left: .25rem; }
.consult-move .consult-restore { width: auto; padding: 0 .55rem; font-size: .8rem; white-space: nowrap; }
.consult-retime { grid-column: 2 / -1; display: flex; flex-wrap: wrap; align-items: end; gap: .5rem; margin-top: .4rem; padding: .6rem; background: var(--white); border: 1px solid var(--line); border-radius: .6rem; }
.consult-retime label { display: grid; gap: .15rem; font-size: .8rem; }
.consult-retime p { flex-basis: 100%; }
.consult-change { white-space: nowrap; font-style: normal; font-size: .75rem; margin-left: .35rem; padding: .05rem .45rem; border-radius: .4rem; background: rgba(0, 0, 0, .07); }
.consult-existing { margin-left: .35rem; color: var(--muted); font-size: .75rem; white-space: nowrap; }
.consult-placeholder { padding: 1.5rem 0; }
.consult-messages { padding-left: 1.1rem; margin: .75rem 0 0; }
.consult-footer { margin-top: 1.25rem; }
.consult-lead { margin: -.5rem 0 .75rem; }
.consult-apply { padding: .9rem; font-size: 1.15rem; font-weight: 700; border-radius: .8rem; }
.consult-next { margin-top: 1.25rem; }

@media (max-width: 767px) {
  .consult-grid { grid-template-columns: minmax(0, 1fr); }
  .consult-grid > .panel { padding: 1.1rem; }
  .consult-head h2 { font-size: 1.35rem; }
  .consult-place { grid-template-columns: minmax(0, 1fr); }
  .consult-day li { grid-template-columns: 1.5rem 3.8rem minmax(0, 1fr) auto; }
}
</style>
