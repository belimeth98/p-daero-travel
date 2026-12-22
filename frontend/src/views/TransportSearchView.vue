<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import TransportLocationFields from '../components/TransportLocationFields.vue'
import TransportResults from '../components/TransportResults.vue'
import {
  buildTransportQuery, travelModes, searchTransport, timetableModes,
} from '../api/transport.js'
import { serviceMessage } from '../api/viewHelpers.js'
import { useAuthStore } from '../stores/auth.js'

const auth = useAuthStore()
const emptyLocation = () => ({ name: '', latitude: '', longitude: '', externalId: '', searchText: '', selectedText: '' })
const draft = reactive({
  kind: 'road',
  roadModes: ['TAXI', 'WALK', 'TRANSIT'],
  timetableMode: 'RAIL',
  origin: emptyLocation(),
  destination: emptyLocation(),
  departure: '',
  departNow: false,
  party: 1,
  budget: '',
  hardLimit: false,
})
const codeLabel = computed(() => draft.kind === 'timetable' ? timetableModes[draft.timetableMode].codeLabel : '')
const sides = ['origin', 'destination']
// 입력칸을 새로 만들지 않고 자리만 옮겨, 검색 결과와 선택한 역이 바꾼 쪽을 따라가게 한다.
const fieldKeys = ref(['first', 'second'])
function swapPlaces() {
  [draft.origin, draft.destination] = [draft.destination, draft.origin]
  fieldKeys.value = [...fieldKeys.value].reverse()
}
const pending = ref(false)
const error = ref('')
const loginRequired = ref(false)
const result = ref(null)

watch(draft, () => {
  result.value = null
  error.value = ''
})

async function submit() {
  if (pending.value) return
  error.value = ''
  loginRequired.value = false
  result.value = null
  pending.value = true
  try {
    if (!auth.account) await auth.restoreSession()
    if (!auth.account) {
      loginRequired.value = true
      return
    }
    result.value = await searchTransport(buildTransportQuery(draft))
  } catch (e) {
    const status = e.response?.status
    if (status === 401) {
      auth.account = null
      loginRequired.value = true
    } else if (status === 429) {
      error.value = '조회 요청이 많아요. 잠시 후 다시 시도해 주세요.'
    } else if (status === 504 || e.response?.data?.error?.code === 'UPSTREAM_TIMEOUT') {
      error.value = '교통편 조회 응답이 지연됐어요. 잠시 후 다시 시도해 주세요.'
    } else {
      error.value = e.response || e.request ? serviceMessage(e) : e.message
    }
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <section class="shell py-5" aria-labelledby="transport-title">
    <header class="page-heading">
      <div>
        <h1 id="transport-title">국내 교통편 검색</h1>
        <p>출발지와 도착지를 입력하고 국내 이동편을 확인하세요.</p>
      </div>
    </header>

    <form class="panel d-grid gap-4" :aria-busy="pending" @submit.prevent="submit">
      <fieldset class="d-grid gap-4" :disabled="pending">
        <div class="travel-switch justify-content-start" role="group" aria-label="조회 종류">
          <button type="button" :class="{ selected: draft.kind === 'road' }" :aria-pressed="draft.kind === 'road'"
            @click="draft.kind = 'road'"><AppIcon name="route" :size="18" /> 주소로 길찾기</button>
          <button type="button" :class="{ selected: draft.kind === 'timetable' }" :aria-pressed="draft.kind === 'timetable'"
            @click="draft.kind = 'timetable'"><AppIcon name="train" :size="18" /> 시간표</button>
        </div>
        <fieldset v-if="draft.kind === 'road'">
          <legend class="h6">교통수단</legend>
          <div class="d-flex flex-wrap gap-3">
            <label v-for="(label, mode) in travelModes" :key="mode" class="d-flex align-items-center gap-2">
              <input v-model="draft.roadModes" class="form-check-input mt-0" type="checkbox" :value="mode" /> {{ label }}
            </label>
          </div>
        </fieldset>
        <label v-else class="d-grid gap-1">
          교통수단
          <select v-model="draft.timetableMode" class="form-select">
            <option v-for="(mode, code) in timetableModes" :key="code" :value="code">{{ mode.label }}</option>
          </select>
        </label>

        <p class="small text-secondary mb-0">
          {{ codeLabel ? '역 이름이나 주소를 검색해 선택하면 가까운 역·터미널·공항이 자동으로 연결돼요.' : '출발지와 도착지 주소 또는 장소명을 검색한 뒤, 정확한 주소를 선택해 주세요.' }}
        </p>
        <div class="d-grid gap-2">
          <button type="button" class="btn btn-outline-secondary btn-sm justify-self-end" @click="swapPlaces">
            ⇄ 출발지·도착지 바꾸기
          </button>
          <div class="transport-fields">
            <TransportLocationFields v-for="(side, index) in sides" :key="fieldKeys[index]" v-model="draft[side]"
              :label="side === 'origin' ? '출발지' : '도착지'" :code-label="codeLabel" :timetable-mode="draft.timetableMode" />
          </div>
        </div>

        <div class="transport-fields">
          <div class="d-grid gap-2 align-content-start">
            <label class="d-grid gap-1">출발 시각 (한국 시간)
              <input v-model="draft.departure" class="form-control" type="datetime-local"
                :required="!!codeLabel && !draft.departNow" :disabled="draft.departNow" />
            </label>
            <label class="d-flex align-items-center gap-2">
              <input v-model="draft.departNow" class="form-check-input mt-0" type="checkbox" />
              지금 출발
            </label>
          </div>
          <label class="d-grid gap-1 align-content-start">인원
            <input v-model.number="draft.party" class="form-control" type="number" min="1" required />
          </label>
          <div class="d-grid gap-2">
            <label class="d-grid gap-1">교통 예산 (선택, 원)
              <input v-model.trim="draft.budget" class="form-control" inputmode="decimal" pattern="[0-9]+([.][0-9]{1,4})?" />
            </label>
            <label class="d-flex align-items-center gap-2">
              <input v-model="draft.hardLimit" class="form-check-input mt-0" type="checkbox" :disabled="!draft.budget" />
              예산 상한 적용
            </label>
          </div>
        </div>

        <p v-if="draft.kind === 'road' && draft.roadModes.includes('TAXI')" class="small text-secondary mb-0">
          택시비는 1대 기준 예상 금액이에요. 실제 요금은 교통 상황, 할증, 통행료 등에 따라 달라질 수 있어요.
        </p>
      </fieldset>

      <div class="d-flex flex-wrap justify-content-end gap-2">
        <button type="submit" class="btn btn-primary" :disabled="pending">
          <AppIcon name="search" :size="18" /> {{ pending ? '조회 중…' : '교통편 조회' }}
        </button>
      </div>
      <p v-if="error" class="alert alert-danger mb-0" role="alert">{{ error }}</p>
      <div v-if="loginRequired" class="notice-panel mb-0 flex-wrap" role="status">
        <span>로그인 후 국내 교통편을 조회할 수 있어요.</span>
        <RouterLink :to="{ name: 'login', query: { next: 'transport' } }" class="btn btn-outline-secondary">로그인</RouterLink>
      </div>
    </form>

    <TransportResults v-if="result" :result="result" />
  </section>
</template>

<style scoped>
.justify-self-end { justify-self: end; }

.transport-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

@media (max-width: 767.98px) {
  .transport-fields { grid-template-columns: minmax(0, 1fr); }
}
</style>
