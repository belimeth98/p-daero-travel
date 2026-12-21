<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, onBeforeRouteLeave } from 'vue-router'
import ApiNotice from './ApiNotice.vue'
import ProposalCandidates from './ProposalCandidates.vue'
import TripPackingGuide from './TripPackingGuide.vue'
import PlaceSearchResults from './PlaceSearchResults.vue'
import { api } from '../api/client.js'
import { paceLabels, categoryLabels, getGuide, saveGuide, getGuidePlaces, recommendGuide, searchGuidePlaces, proposeGuide } from '../api/tripGuide.js'
import { approveTripProposal, canApproveProposal, getTripProposal, proposalError } from '../api/tripProposals.js'

const props = defineProps({ trip: { type: Object, required: true }, items: { type: Array, required: true },
  purpose: { type: String, default: 'GENERATE' }, disabled: Boolean })
const emit = defineEmits(['changed', 'manual', 'flight', 'busy', 'session-expired', 'external-place', 'manual-place'])
const state = ref(null), loading = ref(true), operation = ref(''), error = ref(''), suggestionError = ref('')
const suggestions = ref([]), places = ref([]), placesError = ref(''), proposal = ref(null), placeNames = ref({}), chosen = ref('')
const acknowledged = ref(false), now = ref(Date.now()), note = ref('')
const dirty = ref(false)
const searchCityId = ref(props.trip.cities[0]?.city_id ?? null)
const searchCities = computed(() => [...new Map(props.trip.cities.map(city => [city.city_id, city])).values()])
const recommendedPlaces = ref([]), searchText = ref(''), searchResults = ref(null), searchError = ref('')
const selectedCount = computed(() => (state.value?.answers.required_destination_ids.length || 0) + (state.value?.answers.manual_places.length || 0))
const packing = computed(() => !isReplan.value && !state.value?.answers.checklist_done && (applied.value || state.value?.finished))
const question = ref(null)
const pending = computed(() => !!operation.value)
const fixedItems = computed(() => props.items.filter(item => item.is_fixed || item.status === 'VISITED'))
const itineraryMap = computed(() => Object.fromEntries(props.items.map(item => [item.id, item])))
const isReplan = computed(() => props.purpose === 'REPLAN')
const steps = computed(() => isReplan.value ? [0, 3] : [0, 1, 2, 3])
const stepNumber = computed(() => Math.max(0, steps.value.indexOf(state.value?.step)) + 1)
const mismatch = computed(() => state.value && state.value.purpose !== props.purpose)
const eligible = computed(() => props.trip.start_date && !['COMPLETED', 'CANCELLED'].includes(props.trip.status))
const applied = computed(() => proposal.value?.status === 'APPROVED')
const canApply = computed(() => acknowledged.value && canApproveProposal(proposal.value, props.trip.plan_version, chosen.value, now.value))
let disposed = false, readToken = 0, placeToken = 0
const readRequest = new AbortController()
const clock = setInterval(() => { now.value = Date.now() }, 1000)
onBeforeUnmount(() => { disposed = true; readRequest.abort(); clearInterval(clock); emit('busy', false) })

function fail(issue) {
  if (disposed) return
  if (issue.response?.status === 401) emit('session-expired')
  else error.value = issue.response?.status === 409
    ? '다른 곳에서 답변이나 여행이 변경됐어요. 최신 내용을 불러온 뒤 다시 확인해 주세요.' : proposalError(issue)
}

async function run(name, action) {
  if (pending.value || props.disabled || disposed) return
  operation.value = name
  emit('busy', true)
  error.value = ''
  try { await action() } catch (issue) { fail(issue) }
  finally { if (!disposed) { operation.value = ''; emit('busy', false) } }
}

async function loadProposal(id) {
  proposal.value = null; chosen.value = ''; acknowledged.value = false
  if (!id) return
  const row = await getTripProposal(props.trip.id, id, readRequest.signal)
  if (disposed) return
  proposal.value = row
  const ids = [...new Set(row.candidates.flatMap(candidate => candidate.changes.map(change => change.destination_id).filter(Boolean)))]
  await Promise.allSettled(ids.map(async id => {
    const { data } = await api.get(`destinations/${id}/`, { signal: readRequest.signal })
    if (!disposed) placeNames.value[id] = data.name
  }))
}

async function load() {
  const token = ++readToken
  loading.value = true; error.value = ''; suggestions.value = []
  try {
    const data = await getGuide(props.trip.id, readRequest.signal)
    if (disposed || token !== readToken) return
    state.value = data; note.value = data.answers.note; dirty.value = false
    await Promise.all([loadPlaces(), loadProposal(data.last_proposal_id)])
  } catch (issue) { fail(issue) }
  finally { if (!disposed && token === readToken) loading.value = false }
}

async function persist(changes = {}) {
  const next = { ...state.value, ...changes, answers: { ...state.value.answers, ...changes.answers, note: note.value } }
  const data = await saveGuide(props.trip.id, next)
  if (disposed) return
  state.value = data; dirty.value = false
  if (data.last_proposal_id == null) { proposal.value = null; chosen.value = ''; acknowledged.value = false }
}

async function move(direction, skip = false) {
  await run('save', async () => {
    const current = state.value.step
    const skipped = state.value.skipped_steps.filter(step => step !== current)
    if (skip) {
      skipped.push(current)
      if (current === 0) { state.value.answers.pace = null; state.value.answers.category = null }
      if (current === 1) { state.value.answers.required_destination_ids = []; state.value.answers.manual_places = [] }
    }
    const index = steps.value.indexOf(current)
    await persist({ step: steps.value[Math.max(0, Math.min(steps.value.length - 1, index + direction))],
      skipped_steps: skipped, paused: false, finished: false })
    await nextTick()
    question.value?.focus({ preventScroll: true })
  })
}

async function start() {
  await run('save', async () => {
    await persist({ purpose: props.purpose, step: 0, paused: false, finished: false, answers: { checklist_done: false } })
  })
}

async function loadPlaces() {
  const token = ++placeToken
  placesError.value = ''
  try {
    const rows = await getGuidePlaces(props.trip.id, state.value?.answers.category, readRequest.signal)
    if (disposed || token !== placeToken) return
    places.value = rows
    for (const row of rows) placeNames.value[row.id] = row.name
  } catch (issue) {
    if (!disposed && token === placeToken) {
      if (issue.response?.status === 401) emit('session-expired')
      else placesError.value = '장소 후보를 불러오지 못했어요. 다시 시도하거나 건너뛸 수 있어요.'
    }
  }
}

async function recommend() {
  suggestionError.value = ''
  await run('recommend', async () => {
    await persist()
    try {
      const result = await recommendGuide(props.trip.id, state.value.revision, note.value)
      if (!disposed) {
        suggestions.value = result.kind === 'style' ? result.options : []
        recommendedPlaces.value = result.kind === 'places' ? result.places : []
        if (result.kind === 'places' && !result.places.length) suggestionError.value = '조건에 맞는 DB 장소가 없어요. 장소 이름 검색으로 실시간 검색 결과를 확인해 보세요.'
      }
    }
    catch (issue) {
      if ([401, 409].includes(issue.response?.status)) throw issue
      suggestionError.value = 'AI 추천을 받지 못했어요. 아래에서 직접 고르거나 건너뛰어도 괜찮아요.'
    }
  })
}

function chooseSuggestion(option) {
  state.value.answers.pace = option.pace; state.value.answers.category = option.category; dirty.value = true
  loadPlaces()
}

async function searchPlaces() {
  const query = searchText.value.trim()
  if (query.length < 2) return
  searchError.value = ''; searchResults.value = null
  await run('search', async () => {
    await persist()
    try {
      const result = await searchGuidePlaces(props.trip.id, state.value.revision, query, searchCityId.value)
      if (!disposed) {
        searchResults.value = result
        for (const row of result.results) if (row.id) placeNames.value[row.id] = row.name
      }
    } catch (issue) {
      if ([401, 409].includes(issue.response?.status)) throw issue
      searchError.value = issue.response?.data?.error?.message || '장소를 검색하지 못했어요. 다시 시도하거나 검색어를 바꿔 주세요.'
    }
  })
}

function togglePlace(place) {
  const ids = state.value.answers.required_destination_ids
  if (ids.includes(place.id)) state.value.answers.required_destination_ids = ids.filter(id => id !== place.id)
  else if (selectedCount.value < 12) state.value.answers.required_destination_ids = [...ids, place.id]
  placeNames.value[place.id] = place.name; dirty.value = true
}

function hasManual(place) {
  return state.value.answers.manual_places.some(row => row.city_id === place.city_id && row.name === place.name)
}

function toggleManual(place) {
  if (hasManual(place)) state.value.answers.manual_places = state.value.answers.manual_places.filter(row => !(row.city_id === place.city_id && row.name === place.name))
  else if (selectedCount.value < 12) state.value.answers.manual_places.push({ name: place.name, city_id: place.city_id, source: 'LLM_UNVERIFIED' })
  dirty.value = true
}

async function generate() {
  await run('generate', async () => {
    await persist({ paused: false, finished: false })
    const data = await proposeGuide(props.trip.id, state.value.revision, props.trip.plan_version, isReplan.value ? state.value.answers.delay_minutes : 0)
    if (disposed) return
    state.value = data.guide
    await loadProposal(data.proposal.id)
  })
}

async function apply() {
  if (!canApply.value) return
  await run('apply', async () => {
    const result = await approveTripProposal(props.trip.id, proposal.value.id, props.trip.plan_version, chosen.value)
    if (!disposed) { proposal.value = result; emit('changed') }
  })
}

async function pause(finished = false) {
  await run('save', () => persist({ paused: !finished, finished }))
}

onBeforeRouteLeave(async to => {
  if (to.name === 'login') return true
  if (pending.value) return false
  if (!dirty.value || !state.value) return true
  try { await persist(); return true } catch (issue) { fail(issue); return false }
})

watch([() => state.value?.step, () => props.purpose, searchCityId], () => {
  suggestions.value = []; recommendedPlaces.value = []; suggestionError.value = ''
  searchResults.value = null; searchError.value = ''; searchText.value = ''
})
watch(() => props.trip.id, load, { immediate: true })
</script>

<template>
  <section class="panel trip-guide" aria-labelledby="trip-guide-title">
    <div class="section-heading mb-2">
      <div><p class="guide-eyebrow">{{ isReplan ? '여행 중 · 남은 일정 조정' : '여행 전 · 준비하기' }}</p>
        <h2 id="trip-guide-title">AI와 한 단계씩 {{ isReplan ? '조정해요' : '준비해요' }}</h2></div>
      <span v-if="state && !mismatch && !state.paused && !state.finished && !applied && !packing" class="guide-progress-label small text-secondary" role="status">
        {{ stepNumber }} / {{ steps.length }}단계 · 이후 {{ steps.length - stepNumber }}단계
      </span>
    </div>
    <p class="small text-secondary">{{ trip.cities.map(city => city.name_ko).join(' · ') }} · {{ trip.duration_days }}일 · {{ trip.party_size }}명. 등록된 여행 정보는 다시 묻지 않아요.</p>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <template v-if="state && !loading">
      <div v-if="mismatch" class="guide-message">
        <p>다른 목적의 안내 답변이 저장되어 있어요. 기존 여행 일정은 유지하면서 {{ isReplan ? '남은 일정 조정' : '여행 준비' }} 안내를 시작할까요?</p>
        <button type="button" class="btn btn-guide-primary mt-3" :disabled="pending || disabled" @click="start">안내 시작하기</button>
      </div>
      <TripPackingGuide v-else-if="packing" :trip="trip" :disabled="pending || disabled"
        @busy="emit('busy', $event)" @session-expired="emit('session-expired')"
        @complete="run('save', () => persist({ finished: true, paused: false, answers: { checklist_done: true } }))" />
      <template v-else-if="state.paused || state.finished || applied">
        <p class="guide-message" role="status">{{ !isReplan && state.answers.checklist_done ? '준비물 추천까지 여행 전 준비를 마쳤어요. 저장한 일정과 준비물을 확인해 보세요.' : applied ? '확인한 일정을 반영했어요.' : state.finished ? '일정 조정 안내를 마쳤어요. 정한 답변은 보관했어요.' : '답변을 보관했어요. 준비가 되면 이어서 진행해요.' }}</p>
        <button type="button" class="btn btn-guide-primary" :disabled="pending || disabled" @click="applied || state.finished ? start() : run('save', () => persist({ paused: false }))">{{ applied || state.finished ? 'AI 안내 다시 시작' : '안내 이어서 보기' }}</button>
      </template>
      <template v-else>
        <div class="guide-track" role="progressbar" aria-label="안내 진행률" :aria-valuenow="stepNumber" :aria-valuemax="steps.length" aria-valuemin="0"><span :style="{ width: `${stepNumber / steps.length * 100}%` }"></span></div>
        <div class="guide-columns">
          <div ref="question" class="guide-question" tabindex="-1">
            <template v-if="state.step === 0">
              <h3>{{ isReplan ? '지금부터 어떻게 움직이고 싶으세요?' : '어떤 여행이 편하세요?' }}</h3>
              <p class="text-secondary">마음이 가는 답변을 골라 주세요. 결정하기 어렵다면 AI에게 추천받을 수 있어요.</p>
              <div class="d-flex gap-2 flex-wrap my-3" role="group" aria-label="여행 속도">
                <button v-for="(label, code) in paceLabels" :key="code" type="button" class="btn btn-guide-outline" :class="{ 'guide-selected': state.answers.pace === code }" :aria-pressed="state.answers.pace === code" :disabled="pending || disabled" @click="state.answers.pace = code; dirty = true">{{ label }}</button>
              </div>
              <label class="form-label" for="guide-category">관심사 (선택)</label>
              <select id="guide-category" v-model="state.answers.category" class="form-select mb-3" :disabled="pending || disabled" @change="dirty = true; loadPlaces()">
                <option :value="null">아직 모르겠어요</option><option v-for="(label, code) in categoryLabels" :key="code" :value="code">{{ label }}</option>
              </select>
              <label v-if="isReplan" class="d-grid gap-1">지금부터 여유를 둘 시간
                <select v-model.number="state.answers.delay_minutes" class="form-select" :disabled="pending || disabled" @change="dirty = true"><option :value="0">지금 이후 일정부터</option><option :value="30">30분 뒤부터</option><option :value="60">1시간 뒤부터</option></select>
              </label>
            </template>
            <template v-else-if="state.step === 2">
              <h3>꼭 지켜야 할 일정이 있나요?</h3>
              <p class="text-secondary">확정된 항공편이나 약속은 직접 등록해 주세요. AI가 고정·방문 완료 일정을 바꾸지 않도록 보호해요.</p>
              <ul v-if="fixedItems.length"><li v-for="item in fixedItems" :key="item.id">{{ item.day_index }}일차 · {{ item.title }}</li></ul>
              <p v-else class="small text-secondary">아직 고정된 일정이 없어요. 없다면 건너뛰어도 괜찮아요.</p>
              <div class="d-flex gap-2 flex-wrap my-3"><button type="button" class="btn btn-guide-outline" :disabled="pending || disabled" @click="emit('flight')">확정 항공편 등록</button><button type="button" class="btn btn-guide-outline" :disabled="pending || disabled" @click="emit('manual')">약속 직접 등록</button></div>
              <p class="small text-secondary">등록 버튼을 눌러 저장한 확정 일정은 즉시 반영돼요. 추천 일정은 마지막 확인 후 반영해요.</p>
            </template>
            <template v-else-if="state.step === 1">
              <h3>가고 싶은 곳을 골라 볼까요?</h3>
              <p class="text-secondary">DB 장소를 먼저 찾고, 없으면 국내는 카카오·해외는 Google Maps에서 조회해요. Google 장소는 ID만 연결해 일정에 등록할 수 있어요. 카카오는 지도 확인 또는 장소 연결 없는 일정 작성을 지원해요.</p>
              <p v-if="placesError" class="text-danger" role="alert">{{ placesError }} <button type="button" class="btn btn-sm btn-guide-outline" @click="loadPlaces">다시 시도</button></p>
              <p v-else-if="!places.length" class="text-secondary">등록된 장소가 없어요. 아래 검색에서 원하는 장소를 찾아보세요.</p>
              <div v-if="searchCities.length > 1" class="d-grid gap-1 mt-3"><label for="guide-search-city">검색할 도시</label>
                <select id="guide-search-city" v-model="searchCityId" class="form-select" :disabled="pending || disabled"><option v-for="city in searchCities" :key="city.city_id" :value="city.city_id">{{ city.name_ko }} · {{ city.country_code }}</option></select>
              </div>
              <p v-else class="small text-secondary mt-3">{{ searchCities[0]?.name_ko }}에서 찾기 · {{ searchCities[0]?.country_code === 'KR' ? '카카오' : 'Google Maps' }}</p>
              <form class="guide-search d-flex gap-2 my-3" @submit.prevent="searchPlaces">
                <input v-model="searchText" class="form-control" aria-label="가고 싶은 장소 검색" placeholder="장소 이름 검색" minlength="2" maxlength="120" :disabled="pending || disabled" required>
                <button class="btn btn-guide-outline" :disabled="pending || disabled || searchText.trim().length < 2">{{ operation === 'search' ? '검색 중…' : '검색' }}</button>
              </form>
              <p v-if="searchError" role="alert" class="text-danger">{{ searchError }}</p>
              <PlaceSearchResults v-if="searchResults" :result="searchResults" :selected-ids="state.answers.required_destination_ids"
                :full="selectedCount >= 12" :disabled="pending || disabled" @choose="togglePlace"
                @register="place => emit('external-place', { place, city_id: searchCityId, preview: { ...searchResults, results: [place] } })"
                @manual="emit('manual-place', searchCityId)" />
              <details class="guide-catalog my-3" :open="!searchResults && !recommendedPlaces.length">
                <summary>등록된 장소 {{ places.length }}곳에서 직접 고르기</summary>
              <fieldset :disabled="pending || disabled" class="guide-places mt-3">
                <label v-for="place in places" :key="place.id" class="form-check"><input v-model="state.answers.required_destination_ids" :value="place.id" :disabled="!state.answers.required_destination_ids.includes(place.id) && selectedCount >= 12" type="checkbox" class="form-check-input" @change="dirty = true"><span class="form-check-label">{{ place.name }} <small class="d-block text-secondary">{{ place.city_name }} · {{ place.attribution }}</small></span></label>
              </fieldset>
              </details>
              <p v-if="state.answers.required_destination_ids.some(id => !places.some(place => place.id === id))" class="small text-secondary">현재 목록 밖에 선택한 장소가 있어요. 선택 초기화로 다시 고를 수 있어요.</p>
              <ul v-if="state.answers.manual_places.length" class="small"><li v-for="place in state.answers.manual_places" :key="`${place.city_id}-${place.name}`">{{ place.name }} · AI 미확인 후보 <button type="button" class="btn btn-link btn-sm" :disabled="pending || disabled" @click="toggleManual(place)">선택 취소</button></li></ul>
              <button v-if="selectedCount" type="button" class="btn btn-sm btn-guide-outline" :disabled="pending || disabled" @click="state.answers.required_destination_ids = []; state.answers.manual_places = []; dirty = true">장소 선택 초기화</button>
            </template>
            <template v-else>
              <h3>초안을 확인하고 결정해요</h3>
              <p class="text-secondary">{{ isReplan ? '이미 지난 시각과 고정·완료 일정은 보호해요.' : '추천할 일정과 미확인 정보를 먼저 보여드릴게요.' }} 반영 버튼을 누르기 전에는 추천으로 여행을 변경하지 않아요.</p>
              <p v-if="!eligible" class="notice-panel">날짜가 있는 활성 여행에서 초안을 만들 수 있어요. <RouterLink :to="{ name: 'trip-edit', params: { id: trip.id } }">여행 정보 수정</RouterLink></p>
              <p v-if="trip.budget_is_hard_limit" class="small text-secondary">이 여행의 필수 예산 상한은 유지돼요. 비용을 확인하지 못하면 승인이 제한될 수 있어요.</p>
              <button type="button" class="btn btn-guide-primary my-2" :disabled="pending || disabled || !eligible" @click="generate">{{ operation === 'generate' ? '초안을 만들고 있어요…' : proposal ? '새 초안 받기' : 'AI 일정 초안 받기' }}</button>
            </template>
            <template v-if="state.step === 0 || state.step === 1">
              <label class="d-grid gap-1 mt-3" for="guide-note">{{ isReplan ? '어떤 점을 바꾸고 싶나요? (선택)' : '여행에서 바라는 점 (선택)' }}
                <textarea id="guide-note" v-model="note" class="form-control" maxlength="500" rows="2" :disabled="pending || disabled" placeholder="예: 걷는 시간을 줄이고 여유롭게 쉬고 싶어요" @input="dirty = true"></textarea>
              </label>
            </template>
            <button v-if="state.step === 0 || state.step === 1" type="button" class="btn btn-guide-outline mt-3" :disabled="pending || disabled" @click="recommend">{{ operation === 'recommend' ? '추천을 생각하고 있어요…' : '잘 모르겠어요 · AI 추천받기' }}</button>
            <p v-if="suggestionError && (state.step === 0 || state.step === 1)" class="small text-secondary mt-2" role="status">{{ suggestionError }}</p>
            <div v-if="state.step === 0 && suggestions.length" class="d-grid gap-2 mt-3" aria-label="AI가 추천한 여행 방식">
              <button v-for="(option, index) in suggestions" :key="index" type="button" class="btn btn-guide-outline text-start" :disabled="pending || disabled" @click="chooseSuggestion(option)"><strong>{{ paceLabels[option.pace] }} · {{ categoryLabels[option.category] }}</strong><span class="d-block small">{{ option.reason }}</span><span class="d-block small mt-1">이 방식 선택하기</span></button>
            </div>
            <section v-if="state.step === 1 && recommendedPlaces.length" class="guide-place-recommendations mt-3" aria-label="AI가 추천한 장소">
              <h4 class="h6">이런 장소는 어떠세요?</h4>
              <article v-for="place in recommendedPlaces" :key="place.id" class="border rounded-3 p-3">
                <strong>{{ place.name }}</strong><p class="small mb-1">{{ place.reason }}</p><small class="d-block text-secondary">{{ place.city_name }} · {{ place.attribution }}</small>
                <button type="button" class="btn btn-guide-outline btn-sm mt-2" :disabled="pending || disabled || (!state.answers.required_destination_ids.includes(place.id) && selectedCount >= 12)" :aria-pressed="state.answers.required_destination_ids.includes(place.id)" @click="togglePlace(place)">{{ state.answers.required_destination_ids.includes(place.id) ? '선택 취소' : '이 장소 선택' }}</button>
              </article>
            </section>
            <p v-else-if="state.step === 1 && operation === '' && !recommendedPlaces.length && !places.length" class="small text-secondary">검색으로 원하는 장소를 찾아보세요.</p>
          </div>
          <aside class="guide-answer-summary" aria-label="정한 내용">
            <h3 class="h6">지금까지 정한 내용</h3><dl><dt>여행 속도</dt><dd>{{ paceLabels[state.answers.pace] || '미정 · 기본은 균형 있게' }}</dd><dt>관심사</dt><dd>{{ categoryLabels[state.answers.category] || '미정' }}</dd><dt>꼭 갈 장소</dt><dd>{{ selectedCount }}곳</dd><dt>보호되는 일정</dt><dd>{{ fixedItems.length }}개</dd></dl>
            <p class="small text-secondary mb-0">{{ dirty ? '다음·나중에 하기 버튼을 누르면 답변을 보관해요.' : '저장된 답변으로 이어서 준비할 수 있어요.' }}</p>
          </aside>
        </div>
        <section v-if="state.step === 3 && proposal" class="mt-4" aria-label="AI 일정 초안">
          <p class="small text-secondary">승인 기한 · {{ new Date(proposal.expires_at).toLocaleString('ko-KR') }} · 생성 후 30분</p>
          <p v-if="proposal.base_plan_version !== trip.plan_version || Date.parse(proposal.expires_at) <= now" class="notice-panel">여행이 바뀌었거나 승인 기한이 지났어요. 새 초안을 받아 주세요.</p>
          <ProposalCandidates :candidates="proposal.candidates" :itineraries="itineraryMap" :place-names="placeNames">
            <template #choice="{ candidate, index }"><label v-if="candidate.selectable" class="form-check mt-3"><input v-model="chosen" type="radio" name="guide-candidate" class="form-check-input" :value="candidate.key" :disabled="pending || disabled" @change="acknowledged = false"><span class="form-check-label">{{ index + 1 }}번 후보 선택</span></label></template>
          </ProposalCandidates>
          <label v-if="chosen" class="form-check mt-3"><input v-model="acknowledged" type="checkbox" class="form-check-input" :disabled="pending || disabled"><span class="form-check-label">변경 내용과 미확인 정보를 확인했어요.</span></label>
          <button type="button" class="btn btn-guide-primary mt-3" :disabled="pending || disabled || !canApply" @click="apply">{{ operation === 'apply' ? '반영 중…' : '확인하고 일정에 반영' }}</button>
        </section>
        <div class="guide-actions">
          <button v-if="stepNumber > 1" type="button" class="btn btn-guide-outline" :disabled="pending || disabled" @click="move(-1)">이전</button>
          <button v-if="state.step < 3" type="button" class="btn btn-link text-secondary" :disabled="pending || disabled" @click="move(1, true)">건너뛰기</button>
          <button type="button" class="btn btn-link text-secondary" :disabled="pending || disabled" @click="pause()">나중에 하기</button>
          <button v-if="state.step < 3" type="button" class="btn btn-guide-primary ms-auto" :disabled="pending || disabled" @click="move(1)">다음</button>
          <button v-else type="button" class="btn btn-guide-outline ms-auto" :disabled="pending || disabled" @click="pause(true)">{{ isReplan ? '반영 없이 안내 마치기' : '일정 반영 없이 준비물로' }}</button>
        </div>
      </template>
      <p v-if="pending" class="small text-secondary mt-3 mb-0" role="status">{{ ['recommend', 'generate'].includes(operation) ? 'AI 응답을 기다리고 있어요. 답변은 그대로 유지돼요.' : '요청을 처리하고 있어요…' }}</p>
    </template>
  </section>
</template>

<style scoped>
.trip-guide { margin-bottom: 1.5rem; }
.guide-eyebrow { color: var(--muted); font-size: .8rem; margin: 0 0 .4rem; }
.guide-track { height: .35rem; background: var(--soft); border-radius: 1rem; overflow: hidden; margin: 1.25rem 0; }
.guide-track span { display: block; height: 100%; background: var(--primary); }
.guide-columns { display: grid; grid-template-columns: minmax(0, 2fr) minmax(12rem, 1fr); gap: 1.5rem; align-items: start; }
.guide-question, .guide-answer-summary { min-width: 0; overflow-wrap: anywhere; }
.guide-question form .form-control { min-width: 0; }
.guide-search button { flex: 0 0 auto; white-space: nowrap; }
.guide-search-results { display: block; background: var(--soft); }
.guide-search-results article { border-top: 1px solid var(--line); padding-top: .75rem; }
.guide-catalog summary { color: var(--muted); cursor: pointer; }
.guide-place-recommendations { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
.guide-place-recommendations > h4 { grid-column: 1 / -1; }
.guide-place-recommendations article { min-width: 0; }
.guide-question h3 { font-size: 1.3rem; }
.guide-answer-summary { padding: 1.25rem; border-radius: var(--radius); background: var(--soft); }
.guide-answer-summary dt { font-size: .8rem; color: var(--muted); margin-bottom: .3rem; }
.guide-answer-summary dd { margin-bottom: 1rem; }
.guide-selected { background: var(--accent); border-color: var(--primary); }
.guide-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; border-top: 1px solid var(--line); margin-top: 1.5rem; padding-top: 1rem; }
.guide-message { padding: 1rem; border-radius: var(--radius); background: var(--accent); }
.guide-places { display: grid; gap: 1rem; margin: 1rem 0; }
@media (max-width: 767px) {
  .guide-place-recommendations { grid-template-columns: minmax(0, 1fr); }
  .guide-columns { grid-template-columns: minmax(0, 1fr); }
  .trip-guide .section-heading { display: block; }
  .guide-progress-label { display: block; margin-top: .5rem; }
  .guide-answer-summary { order: 2; }
  .guide-answer-summary dl { display: grid; grid-template-columns: minmax(5rem, 1fr) minmax(0, 1fr); gap: .6rem; }
  .guide-answer-summary dt, .guide-answer-summary dd { margin: 0; }
}
</style>
