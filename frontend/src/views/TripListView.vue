<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppSidebar from '../components/AppSidebar.vue'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { allRows, serviceMessage } from '../api/viewHelpers'
import { tripPlaceEntry, tripLoginTarget, tripStatuses } from '../api/trips.js'
import { useAuthStore } from '../stores/auth.js'
const route = useRoute()
const auth = useAuthStore()
const trips = ref([]),
  loading = ref(false),
  error = ref(''),
  status = ref('ALL'),
  search = ref(''),
  page = ref(1),
  loginRequired = ref(false)
const tabs = [
  ['ALL', '전체'],
  ...Object.entries(tripStatuses),
]
const query = computed(() => search.value.trim().toLocaleLowerCase('ko-KR'))
const destinationQuery = computed(() => tripPlaceEntry(route.query))
const filtered = computed(() =>
  trips.value.filter(
    (t) =>
      (status.value === 'ALL' || t.status === status.value) &&
      [t.title, ...t.cities.map((visit) => visit.name_ko)].some((name) =>
        name.toLocaleLowerCase('ko-KR').includes(query.value)),
  ),
)
const visible = computed(() =>
  filtered.value.slice((page.value - 1) * 6, page.value * 6),
)
async function load() {
  loading.value = true
  error.value = ''
  loginRequired.value = false
  try {
    trips.value = await allRows('trips/')
  } catch (e) {
    error.value = serviceMessage(e)
    loginRequired.value = e.response?.status === 401
    if (loginRequired.value) auth.account = null
  } finally {
    loading.value = false
  }
}
function select(value) {
  status.value = value
  page.value = 1
}
onMounted(load)
</script>
<template>
  <div class="workspace shell">
    <AppSidebar />
    <section class="workspace-main">
      <header class="page-heading">
        <div>
          <h1>내 여행</h1>
          <p>계획 중인 여행부터 다녀온 여행까지 한눈에 관리하세요.</p>
        </div>
        <div class="page-heading-actions">
          <input
            v-model="search"
            class="form-control"
            aria-label="여행 제목 또는 목적지 검색"
            placeholder="여행 제목, 목적지로 검색"
            @input="page = 1"
          /><RouterLink :to="{ name: 'trip-create', query: destinationQuery }" class="btn btn-primary text-nowrap"
            ><AppIcon name="plus" />여행 만들기</RouterLink
          >
        </div>
      </header>
      <p v-if="destinationQuery.destination" class="notice-panel">이 관광지를 추가할 여행을 선택해 주세요.</p>
      <p v-if="destinationQuery.place_entry === 'manual'" class="notice-panel" role="status">
        <span><strong v-if="destinationQuery.place_title">{{ destinationQuery.place_title }}</strong>{{ destinationQuery.place_title ? ' 장소를' : '장소를' }} 직접 입력할 여행을 선택해 주세요. 저장 전에는 일정이 바뀌지 않아요.</span>
      </p>
      <p v-if="route.query.notice === 'assistant'" class="notice-panel" role="status">
        AI 일정 상담은 여행별로 진행해요. 상담할 여행을 선택하고 여행 전 화면에서 AI와 일정을 정해 보세요. 이전 대화 기록은 그대로 보관돼 있어요.
      </p>
      <div class="tabs-row" role="group" aria-label="여행 상태">
        <button
          v-for="[value, label] in tabs"
          :key="value"
          :class="{ selected: status === value }"
          :aria-pressed="status === value"
          @click="select(value)"
        >
          {{ label }}
          {{
            trips.filter((t) => value === 'ALL' || t.status === value).length
          }}
        </button>
      </div>
      <ApiNotice :loading="loading" :error="error" @retry="load" />
      <RouterLink v-if="loginRequired" class="btn btn-primary" :to="tripLoginTarget(route)">로그인</RouterLink>
      <div v-if="!loading && !error && !visible.length" class="state-panel">
        <AppIcon name="calendar" :size="45" />
        <h2 class="h4 mt-3">{{ trips.length ? '조건에 맞는 여행이 없어요' : '아직 등록된 여행이 없어요' }}</h2>
        <RouterLink v-if="!trips.length" :to="{ name: 'trip-create', query: destinationQuery }" class="btn btn-accent"
          >첫 여행 만들기</RouterLink
        >
      </div>
      <div v-if="!loading && !error" class="trip-grid">
        <article v-for="trip in visible" :key="trip.id" class="panel trip-card">
          <span class="status-tag" :class="trip.status">{{
            tripStatuses[trip.status] || trip.status
          }}</span>
          <div class="trip-card-body">
            <span class="icon-tile secondary-tint"
              ><AppIcon :name="trip.trip_type === 'INTERNATIONAL' ? 'plane' : 'pin'" :size="36"
            /></span>
            <div>
              <h2>{{ trip.title }}</h2>
              <p class="trip-meta">{{ trip.cities.map((visit) => visit.name_ko).join(' → ') }}</p>
              <p class="trip-meta">
                <AppIcon name="calendar" :size="18" />
                <span><span class="text-nowrap">{{
                  trip.start_date ? `${trip.start_date} ~ ${trip.end_date}` : '날짜 미정'
                }}</span> <span class="text-nowrap">· {{ trip.duration_days }}일</span></span>
              </p>
              <p class="trip-meta">
                <AppIcon name="users" :size="18" />{{ trip.party_size }}명
              </p>
            </div>
          </div>
          <RouterLink
            :to="{ name: destinationQuery.place_entry === 'manual' ? 'trip-manual' : 'trip-detail', params: { id: trip.id }, query: destinationQuery }"
            class="btn btn-outline-secondary"
            >{{ destinationQuery.place_entry === 'manual' ? '이 여행에 직접 입력' : destinationQuery.destination ? '이 여행에 추가' : '여행 상세 보기' }} <AppIcon name="chevron" :size="18"
          /></RouterLink>
        </article>
      </div>
      <nav
        v-if="filtered.length > 6"
        class="d-flex justify-content-center gap-3 mt-4"
        aria-label="여행 목록 페이지"
      >
        <button
          class="btn btn-outline-secondary"
          :disabled="page === 1"
          @click="page--"
        >
          이전</button
        ><span class="align-self-center">{{ page }}</span
        ><button
          class="btn btn-outline-secondary"
          :disabled="page * 6 >= filtered.length"
          @click="page++"
        >
          다음
        </button>
      </nav>
    </section>
  </div>
</template>
