<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppSidebar from '../components/AppSidebar.vue'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { allRows, serviceMessage } from '../api/viewHelpers'
const trips = ref([]),
  loading = ref(false),
  error = ref(''),
  status = ref('ALL'),
  search = ref(''),
  page = ref(1)
const labels = {
  DRAFT: '초안',
  PLANNED: '예정',
  IN_PROGRESS: '진행 중',
  COMPLETED: '완료',
  CANCELLED: '취소',
}
const tabs = [
  ['ALL', '전체'],
  ['PLANNED', '예정'],
  ['IN_PROGRESS', '진행 중'],
  ['COMPLETED', '완료'],
]
const filtered = computed(() =>
  trips.value.filter(
    (t) =>
      (status.value === 'ALL' || t.status === status.value) &&
      t.title?.includes(search.value.trim()),
  ),
)
const visible = computed(() =>
  filtered.value.slice((page.value - 1) * 6, page.value * 6),
)
async function load() {
  loading.value = true
  error.value = ''
  try {
    trips.value = await allRows('trips/')
  } catch (e) {
    error.value = serviceMessage(e)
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
            aria-label="여행 제목 검색"
            placeholder="여행 제목으로 검색"
            @input="page = 1"
          /><RouterLink to="/trips/new" class="btn btn-primary text-nowrap"
            ><AppIcon name="plus" />여행 만들기</RouterLink
          >
        </div>
      </header>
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
      <div v-if="!loading && !error && !visible.length" class="state-panel">
        <AppIcon name="calendar" :size="45" />
        <h2 class="h4 mt-3">아직 등록된 여행이 없어요</h2>
        <p class="text-secondary">가고 싶은 곳부터 가볍게 계획해 보세요.</p>
        <RouterLink to="/trips/new" class="btn btn-accent"
          >첫 여행 만들기</RouterLink
        >
      </div>
      <div v-if="!loading && !error" class="trip-grid">
        <article v-for="trip in visible" :key="trip.id" class="panel trip-card">
          <span class="status-tag" :class="trip.status">{{
            labels[trip.status] || trip.status
          }}</span>
          <div class="trip-card-body">
            <span class="icon-tile secondary-tint"
              ><AppIcon name="calendar" :size="36"
            /></span>
            <div>
              <h2>{{ trip.title }}</h2>
              <p class="trip-meta">
                <AppIcon name="calendar" :size="18" />{{
                  trip.start_date || '날짜 미정'
                }}
                · {{ trip.duration_days }}일
              </p>
              <p class="trip-meta">
                <AppIcon name="users" :size="18" />{{ trip.party_size }}명
              </p>
            </div>
          </div>
          <RouterLink
            :to="`/trips/${trip.id}`"
            class="btn btn-outline-secondary"
            >여행 상세 보기 <AppIcon name="chevron" :size="18"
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
