<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import TransportLocationFields from '../components/TransportLocationFields.vue'
import {
  buildTransportQuery, defaultFuel, fuelTypes, roadModes, searchTransport, timetableModes,
} from '../api/transport.js'
import { serviceMessage } from '../api/viewHelpers.js'
import { useAuthStore } from '../stores/auth.js'

const auth = useAuthStore()
const emptyLocation = () => ({ name: '', latitude: '', longitude: '', externalId: '' })
const draft = reactive({
  kind: 'road',
  roadModes: ['CAR', 'WALK', 'TRANSIT'],
  timetableMode: 'RAIL',
  origin: emptyLocation(),
  destination: emptyLocation(),
  departure: '',
  arrival: '',
  party: 1,
  budget: '',
  hardLimit: false,
  fuel: { ...defaultFuel },
})
const codeLabel = computed(() => draft.kind === 'timetable' ? timetableModes[draft.timetableMode].codeLabel : '')
const hasCar = computed(() => draft.kind === 'road' && draft.roadModes.includes('CAR'))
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
    } else if (status === 404) {
      error.value = '교통편 조회 서버 연결을 준비하고 있어요.'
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
            @click="draft.kind = 'road'"><AppIcon name="route" :size="18" /> 위치 기반 이동</button>
          <button type="button" :class="{ selected: draft.kind === 'timetable' }" :aria-pressed="draft.kind === 'timetable'"
            @click="draft.kind = 'timetable'"><AppIcon name="train" :size="18" /> 시간표</button>
        </div>
        <fieldset v-if="draft.kind === 'road'">
          <legend class="h6">교통수단</legend>
          <div class="d-flex flex-wrap gap-3">
            <label v-for="(label, mode) in roadModes" :key="mode" class="d-flex align-items-center gap-2">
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
          {{ codeLabel ? 'TAGO에서 사용하는 역·터미널·공항 코드를 직접 입력해 주세요.' : '위치 검색 연동 전에는 출발지와 도착지의 위도·경도를 직접 입력할 수 있어요.' }}
        </p>
        <div class="transport-fields">
          <TransportLocationFields v-model="draft.origin" label="출발지" :code-label="codeLabel" />
          <TransportLocationFields v-model="draft.destination" label="도착지" :code-label="codeLabel" />
        </div>

        <div class="transport-fields">
          <label class="d-grid gap-1">출발 시각 (한국 시간)
            <input v-model="draft.departure" class="form-control" type="datetime-local" :required="!!codeLabel" />
          </label>
          <label class="d-grid gap-1">도착 마감 (선택, 한국 시간)
            <input v-model="draft.arrival" class="form-control" type="datetime-local" :min="draft.departure || undefined" />
          </label>
          <label class="d-grid gap-1">인원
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

        <fieldset v-if="hasCar" class="border-top pt-3" aria-describedby="transport-fuel-note">
          <legend class="h6">자동차 비용 조건</legend>
          <p id="transport-fuel-note" class="small text-secondary mb-3">
            자동차 비용은 1대 기준이에요. 유가를 비워두면 조회 시 오피넷 평균 유가를 사용해요.
          </p>
          <div class="transport-fields">
            <label class="d-grid gap-1">유종
              <select v-model="draft.fuel.type" class="form-select">
                <option v-for="(label, type) in fuelTypes" :key="type" :value="type">{{ label }}</option>
              </select>
            </label>
            <label class="d-grid gap-1">연비 (km/L)
              <input v-model.trim="draft.fuel.efficiency" class="form-control" inputmode="decimal"
                pattern="[0-9]+([.][0-9]+)?" required />
            </label>
            <label class="d-grid gap-1">유가 직접 입력 (선택, 원/L)
              <input v-model.trim="draft.fuel.unitPrice" class="form-control" inputmode="decimal"
                pattern="[0-9]+([.][0-9]+)?" />
            </label>
          </div>
        </fieldset>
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

    <section v-if="result" class="panel mt-4" aria-labelledby="transport-results">
      <h2 id="transport-results">교통편 조회 결과</h2>
      <p v-if="!result.options.length" class="mb-0" role="status">조건에 맞는 교통편이 없어요.</p>
      <ul v-else class="mb-0">
        <li v-for="option in result.options" :key="option.option_id">
          {{ option.origin?.name }} → {{ option.destination?.name }} ·
          {{ roadModes[option.mode] ?? timetableModes[option.mode]?.label ?? option.mode }}
        </li>
      </ul>
    </section>
  </section>
</template>

<style scoped>
.transport-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

@media (max-width: 767.98px) {
  .transport-fields { grid-template-columns: minmax(0, 1fr); }
}
</style>
