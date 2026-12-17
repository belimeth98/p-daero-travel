<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import ApiNotice from '../components/ApiNotice.vue'
import ProposalCandidates from '../components/ProposalCandidates.vue'
import ProposalPlaces from '../components/ProposalPlaces.vue'
import TripReplanHistory from '../components/TripReplanHistory.vue'
import { api } from '../api/client.js'
import {
  approveTripProposal, canApproveProposal, cancelTripProposal, effectiveProposalStatus, generateTripProposal,
  getTripProposal, listTripProposals, proposalError, proposalStatuses, proposalTypes,
} from '../api/tripProposals.js'
import { allRows } from '../api/viewHelpers.js'
import { useAuthStore } from '../stores/auth.js'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const trip = ref(null)
const itineraryMap = ref({})
const placeNames = ref({})
const proposals = ref([])
const selected = ref(null)
const loading = ref(true)
const detailLoading = ref(false)
const operation = ref('')
const pending = computed(() => Boolean(operation.value))
const error = ref('')
const detailError = ref('')
const actionError = ref('')
const actionNotice = ref('')
const chosenKey = ref('')
const showingHistory = ref(false)
const blocked = reactive(new Set())
const now = ref(Date.now())
const draft = reactive({ type: 'GENERATE', reason: '', day: 1, budget: '', places: [] })
const eligible = computed(() => trip.value?.start_date && !['CANCELLED', 'COMPLETED'].includes(trip.value.status))
const cities = computed(() => [...new Map((trip.value?.cities ?? []).map((city) => [city.city_id, city])).values()])
const currentItineraries = computed(() => selected.value?.base_plan_version === trip.value?.plan_version ? itineraryMap.value : {})
const status = computed(() => selected.value ? effectiveProposalStatus(selected.value, now.value) : '')
const canCancel = computed(() => ['VALIDATED', 'REJECTED'].includes(status.value))
const decisionBlocked = computed(() => Boolean(selected.value && (blocked.has(selected.value.id)
  || selected.value.base_plan_version !== trip.value?.plan_version)))
const canApprove = computed(() => eligible.value && !decisionBlocked.value
  && canApproveProposal(selected.value, trip.value?.plan_version, chosenKey.value, now.value))
const dateFormat = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'medium', timeStyle: 'short' })
let pageRequest
let detailRequest
let expiryTimer

function clearTrip() {
  trip.value = null
  itineraryMap.value = {}
  placeNames.value = {}
  proposals.value = []
  selected.value = null
  chosenKey.value = ''
}

function requireLogin() {
  if (route.name !== 'trip-proposals') return
  pageRequest?.abort()
  detailRequest?.abort()
  clearTrip()
  auth.account = null
  return router.replace({ name: 'login', query: { next: route.path } })
}

function remember(proposal) {
  const index = proposals.value.findIndex(({ id }) => id === proposal.id)
  if (index === -1) proposals.value.unshift(proposal)
  else proposals.value[index] = proposal
}

async function loadPlaceNames(proposal, signal) {
  const ids = new Set(proposal.candidates.flatMap(({ changes }) => changes.map(({ destination_id }) => destination_id).filter(Boolean)))
  await Promise.allSettled([...ids].filter((id) => !placeNames.value[id]).map(async (id) => {
    const { data } = await api.get(`destinations/${id}/`, { signal })
    if (!signal.aborted) placeNames.value[id] = data.name
  }))
}

async function openProposal(proposalId) {
  detailRequest?.abort()
  const request = new AbortController()
  detailRequest = request
  const id = route.params.id
  selected.value = null
  chosenKey.value = ''
  detailError.value = ''
  detailLoading.value = true
  try {
    const proposal = await getTripProposal(id, proposalId, request.signal)
    if (request.signal.aborted) return
    selected.value = proposal
    remember(proposal)
    await loadPlaceNames(proposal, request.signal)
  } catch (e) {
    if (request.signal.aborted) return
    if (e.response?.status === 401) await requireLogin()
    else {
      if (e.response?.status === 404) proposals.value = proposals.value.filter(({ id }) => id !== proposalId)
      detailError.value = proposalError(e)
    }
  } finally {
    if (!request.signal.aborted) detailLoading.value = false
  }
}

async function load(proposalId = selected.value?.id) {
  pageRequest?.abort()
  detailRequest?.abort()
  const request = new AbortController()
  pageRequest = request
  const path = `trips/${route.params.id}/`
  loading.value = true
  detailLoading.value = false
  selected.value = null
  error.value = ''
  detailError.value = ''
  try {
    const { data } = await api.get(path, { signal: request.signal })
    const [items, list] = await Promise.all([
      allRows(`${path}itineraries/`, { signal: request.signal }),
      listTripProposals(data.id, request.signal),
    ])
    if (request.signal.aborted) return
    trip.value = data
    itineraryMap.value = Object.fromEntries(items.map((item) => [item.id, item]))
    proposals.value = list
    if (list.length) await openProposal(list.find(({ id }) => id === proposalId)?.id ?? list[0].id)
  } catch (e) {
    if (request.signal.aborted) return
    if (e.response?.status === 401) await requireLogin()
    else {
      if ([403, 404].includes(e.response?.status)) clearTrip()
      error.value = proposalError(e)
    }
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

async function generate() {
  if (!eligible.value || pending.value || loading.value || error.value) return
  const current = pageRequest
  const constraints = { from_day_index: draft.day, required_destination_ids: draft.places.map(({ id }) => id) }
  if (draft.budget.trim()) constraints.budget = draft.budget.trim()
  operation.value = 'generate'
  actionError.value = ''
  actionNotice.value = ''
  try {
    const proposal = await generateTripProposal(trip.value.id, trip.value.plan_version, {
      request_type: draft.type, request_reason: draft.reason.trim(), constraints,
    })
    if (current.signal.aborted) return
    remember(proposal)
    await openProposal(proposal.id)
  } catch (e) {
    if (current.signal.aborted) return
    if (e.response?.status === 401) await requireLogin()
    else {
      actionError.value = proposalError(e)
      if ([404, 409].includes(e.response?.status)) await load()
    }
  } finally {
    operation.value = ''
  }
}

async function decide(action) {
  if (!selected.value || pending.value || loading.value) return
  const proposal = selected.value
  const tripId = trip.value.id
  const version = trip.value.plan_version
  const key = chosenKey.value
  const approved = action === 'approve'
  if (approved) {
    if (!canApprove.value || !canApproveProposal(proposal, version, key)) return
  } else if (!['VALIDATED', 'REJECTED'].includes(effectiveProposalStatus(proposal))) return

  const current = pageRequest
  operation.value = action
  actionError.value = ''
  actionNotice.value = ''
  try {
    const result = approved
      ? await approveTripProposal(tripId, proposal.id, version, key)
      : await cancelTripProposal(tripId, proposal.id)
    if (current.signal.aborted) return
    remember(result)
    selected.value = result
    chosenKey.value = ''
    actionNotice.value = approved ? '선택한 제안을 여행 일정에 반영했어요.' : '제안을 취소했어요.'
    if (approved) await load(proposal.id)
  } catch (e) {
    if (current.signal.aborted) return
    const status = e.response?.status
    if (status === 401) await requireLogin()
    else if (!status && e.request) {
      actionError.value = '요청 결과를 확인할 수 없어 최신 제안 상태를 다시 불러와요.'
      const refreshing = load(proposal.id)
      const refresh = pageRequest
      await refreshing
      if (refresh.signal.aborted || trip.value?.id !== tripId || selected.value?.id !== proposal.id) return
      const completed = approved
        ? selected.value.status === 'APPROVED' && selected.value.selected_key === key
        : selected.value.status === 'CANCELLED'
      if (completed) {
        actionError.value = ''
        actionNotice.value = approved ? '선택한 제안이 여행 일정에 반영됐어요.' : '제안이 취소됐어요.'
      } else if (!error.value) actionError.value = '최신 제안 상태를 불러왔어요. 확인한 뒤 다시 시도해 주세요.'
    } else {
      actionError.value = proposalError(e)
      if ([404, 409].includes(status)) {
        if (approved && status === 409) blocked.add(proposal.id)
        await load(proposal.id)
      }
    }
  } finally {
    operation.value = ''
  }
}

watch(() => route.params.id, () => {
  clearTrip()
  actionError.value = ''
  actionNotice.value = ''
  blocked.clear()
  showingHistory.value = false
  Object.assign(draft, { type: 'GENERATE', reason: '', day: 1, budget: '', places: [] })
  load(null)
}, { immediate: true })

onMounted(() => { expiryTimer = setInterval(() => { now.value = Date.now() }, 1000) })
onBeforeUnmount(() => {
  clearInterval(expiryTimer)
  pageRequest?.abort()
  detailRequest?.abort()
})
</script>

<template>
  <section class="shell py-5" aria-labelledby="proposal-title">
    <RouterLink class="d-inline-block mb-3" :to="{ name: 'trip-detail', params: { id: route.params.id } }">‹ 여행 일정</RouterLink>
    <header class="page-heading">
      <div><h1 id="proposal-title">AI 일정 제안</h1><p v-if="trip">{{ trip.title }}</p></div>
    </header>
    <ApiNotice v-if="!trip || error" :loading="loading" :error="error" @retry="load()" />
    <p v-if="actionError" class="alert alert-danger" role="alert">{{ actionError }}</p>
    <p v-if="actionNotice" class="notice-panel" role="status">{{ actionNotice }}</p>

    <div v-if="trip && !error" class="tabs-row mb-3" role="group" aria-label="일정 제안 메뉴">
      <button type="button" :disabled="pending" :class="{ selected: !showingHistory }"
        :aria-pressed="!showingHistory" @click="showingHistory = false">일정 제안</button>
      <button type="button" :disabled="pending" :class="{ selected: showingHistory }"
        :aria-pressed="showingHistory" @click="showingHistory = true">변경 이력</button>
    </div>

    <TripReplanHistory v-if="trip && !error && showingHistory" :key="trip.id" :trip-id="trip.id" :cities="cities" @session-expired="requireLogin" />
    <div v-if="trip && !error" v-show="!showingHistory" class="proposal-layout">
      <section class="panel proposal-options" aria-labelledby="proposal-request">
        <h2 id="proposal-request" class="h5">새 제안</h2>
        <p v-if="!eligible" class="small text-secondary">시작일이 있는 진행 가능한 여행에서 제안을 요청할 수 있어요.</p>
        <form v-else class="mb-4" :aria-busy="pending" @submit.prevent="generate">
          <fieldset class="d-grid gap-3" :disabled="pending || loading">
            <label class="d-grid gap-1">요청 유형
              <select v-model="draft.type" class="form-select">
                <option v-for="(label, value) in proposalTypes" :key="value" :value="value">{{ label }}</option>
              </select>
            </label>
            <p v-if="draft.type === 'PERSONALIZE'" class="small text-secondary mb-0">공유 코스를 가져와 만든 여행에서 사용할 수 있어요.</p>
            <label class="d-grid gap-1">요청 사유 (선택)
              <textarea v-model="draft.reason" class="form-control" rows="3" maxlength="500" />
            </label>
            <label class="d-grid gap-1">변경을 시작할 일차
              <input v-model.number="draft.day" class="form-control" type="number" min="1" :max="trip.duration_days" required />
            </label>
            <label class="d-grid gap-1">필수 예산 상한 (선택, {{ trip.base_currency_code }})
              <input v-model="draft.budget" class="form-control" inputmode="decimal" pattern="[0-9]{1,14}([.][0-9]{1,4})?" />
            </label>
            <ProposalPlaces :key="trip.id" v-model="draft.places" :cities="cities" />
            <button type="submit" class="btn btn-primary">{{ operation === 'generate' ? '제안 생성 중…' : '일정 제안 받기' }}</button>
          </fieldset>
        </form>
        <h2 class="h5">지난 제안</h2>
        <p v-if="!proposals.length" class="text-secondary small mb-0">저장된 제안이 없어요.</p>
        <ul v-else class="list-unstyled mb-0">
          <li v-for="proposal in proposals" :key="proposal.id">
            <button type="button" class="sidebar-link proposal-link w-100" :class="{ selected: selected?.id === proposal.id }"
              :aria-pressed="selected?.id === proposal.id" :disabled="pending || loading"
              @click="openProposal(proposal.id)">
              <span>{{ proposalTypes[proposal.request_type] }}</span>
              <small class="text-secondary">{{ dateFormat.format(new Date(proposal.created_at)) }} · {{ proposalStatuses[effectiveProposalStatus(proposal, now)] }}</small>
            </button>
          </li>
        </ul>
      </section>

      <section class="panel" aria-labelledby="proposal-detail">
        <h2 id="proposal-detail" class="h5">{{ selected ? proposalTypes[selected.request_type] : '제안 내용' }}</h2>
        <ApiNotice v-if="!selected" :loading="loading || detailLoading" :error="detailError" @retry="load()" />
        <template v-if="selected">
          <p class="small text-secondary">{{ proposalStatuses[status] }} · 승인 기한 {{ dateFormat.format(new Date(selected.expires_at)) }} (한국 시간)</p>
          <p v-if="selected.request_reason" class="proposal-reason">{{ selected.request_reason }}</p>
          <p v-if="decisionBlocked && status === 'VALIDATED'" class="small text-secondary">여행 조건이 변경됐어요. 최신 일정으로 새 제안을 받아 주세요.</p>
          <ProposalCandidates :candidates="selected.candidates" :itineraries="currentItineraries" :place-names="placeNames">
            <template #choice="{ candidate, index }">
              <p v-if="status === 'APPROVED' && selected.selected_key === candidate.key" class="mb-0 mt-2 fw-semibold">반영한 후보</p>
              <label v-else-if="status === 'VALIDATED' && !decisionBlocked && eligible && candidate.selectable" class="d-flex align-items-center gap-2 mt-2">
                <input v-model="chosenKey" class="form-check-input mt-0" type="radio" name="proposal-choice" :value="candidate.key" :disabled="pending || loading" />
                후보 {{ index + 1 }} 선택
              </label>
            </template>
          </ProposalCandidates>
          <div v-if="canCancel" class="d-flex gap-2 flex-wrap mt-3 align-items-center">
            <button v-if="status === 'VALIDATED' && !decisionBlocked && eligible" type="button" class="btn btn-primary"
              :disabled="!canApprove || pending || loading" @click="decide('approve')">
              {{ operation === 'approve' ? '반영 중…' : '선택한 제안 승인·반영' }}
            </button>
            <button type="button" class="btn btn-outline-secondary" :disabled="pending || loading" @click="decide('cancel')">
              {{ operation === 'cancel' ? '취소 중…' : '제안 취소' }}
            </button>
          </div>
        </template>
        <p v-else-if="!loading && !detailLoading && !detailError" class="mb-0 text-secondary">제안을 요청하거나 지난 제안을 선택해 주세요.</p>
      </section>
    </div>
  </section>
</template>

<style scoped>
.proposal-layout { display: grid; grid-template-columns: minmax(16rem, 1fr) minmax(0, 2fr); gap: 1.25rem; align-items: start; }
.proposal-layout .panel { min-width: 0; overflow-wrap: anywhere; }
.proposal-link { background: transparent; border: 0; display: grid; gap: .15rem; text-align: start; }
.proposal-options summary { cursor: pointer; }
.proposal-reason { white-space: pre-wrap; }
@media (max-width: 767.98px) {
  .proposal-layout { grid-template-columns: minmax(0, 1fr); }
}
</style>
