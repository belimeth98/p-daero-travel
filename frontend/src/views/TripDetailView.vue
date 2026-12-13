<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import TripCitiesPanel from '../components/TripCitiesPanel.vue'
import { api } from '../api/client'
import { amount, allRows, serviceMessage } from '../api/viewHelpers'
import { tripError, tripStatuses, writeTrip } from '../api/trips.js'
import { useAuthStore } from '../stores/auth.js'
const router = useRouter()
const auth = useAuthStore()
const route = useRoute(),
  trip = ref(null),
  items = ref([]),
  loading = ref(false),
  error = ref(''),
  selectedDay = ref(0),
  selected = ref(null),
  loginRequired = ref(false),
  confirmingDelete = ref(false),
  deleting = ref(false),
  writingPlan = ref(false),
  tripActionError = ref(''),
  tripConflict = ref(false)
const days = computed(() =>
  [...new Set(items.value.map((i) => i.day_index))].sort((a, b) => a - b),
)
const visibleDays = computed(() =>
  selectedDay.value ? [selectedDay.value] : days.value,
)
let requestId = 0
async function load() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  loginRequired.value = false
  confirmingDelete.value = false
  tripActionError.value = ''
  tripConflict.value = false
  trip.value = null
  items.value = []
  selected.value = null
  selectedDay.value = 0
  try {
    const [a, b] = await Promise.all([
      api.get(`trips/${route.params.id}/`),
      allRows(`trips/${route.params.id}/itineraries/`),
    ])
    if (id !== requestId) return
    trip.value = a.data
    items.value = b
    selected.value = items.value[0] || null
  } catch (e) {
    if (id === requestId) {
      error.value = serviceMessage(e)
      loginRequired.value = e.response?.status === 401
      if (loginRequired.value) auth.account = null
    }
  } finally {
    if (id === requestId) loading.value = false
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
      await router.replace({ name: 'login', query: { next: route.path } })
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
}
async function requireLogin() {
  auth.account = null
  await router.replace({ name: 'login', query: { next: route.path } })
}
watch(() => route.params.id, load, { immediate: true })
</script>
<template>
  <section class="shell py-5">
    <p class="text-secondary d-flex gap-2 align-items-center">
      <AppIcon name="home" :size="18" /><RouterLink to="/trips"
        >내 여행</RouterLink
      >
      › 여행 상세
    </p>
    <header class="page-heading">
      <div class="d-flex flex-wrap align-items-center gap-2">
        <h1>{{ trip?.title || '여행 일정' }}</h1>
        <span v-if="trip" class="status-tag" :class="trip.status">{{ tripStatuses[trip.status] }}</span>
      </div>
      <div v-if="trip" class="page-heading-actions flex-wrap">
        <button class="btn btn-outline-secondary" disabled>
          <AppIcon name="route" />공유하기</button
        ><RouterLink :to="{ name: 'trip-edit', params: { id: trip.id } }" class="btn btn-outline-secondary">
          <AppIcon name="edit" />여행 수정</RouterLink
        ><button type="button" class="btn btn-outline-danger" :disabled="deleting || writingPlan" @click="confirmingDelete = true">여행 삭제</button>
      </div>
    </header>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <RouterLink v-if="loginRequired" class="btn btn-primary" :to="{ name: 'login', query: { next: route.path } }">로그인</RouterLink>
    <div v-if="confirmingDelete" class="panel mb-3">
      <p>이 여행을 삭제하면 여행에 속한 방문 도시와 일정도 삭제돼요.</p>
      <div class="d-flex flex-wrap gap-2">
        <button type="button" class="btn btn-outline-secondary" :disabled="deleting" @click="confirmingDelete = false">취소</button>
        <button type="button" class="btn btn-danger" :disabled="deleting || writingPlan || tripConflict" @click="deleteTrip">여행과 일정 삭제</button>
      </div>
    </div>
    <p v-if="tripActionError" class="alert alert-danger" role="alert">{{ tripActionError }}</p>
    <button v-if="tripConflict" type="button" class="btn btn-outline-secondary mb-3" @click="load">최신 정보 불러오기</button>
    <div v-if="trip && !loading" class="trip-detail-grid">
      <aside class="trip-side">
        <div class="panel">
          <dl>
            <dd>
              <AppIcon name="calendar" />
              {{ trip.start_date ? `${trip.start_date} ~ ${trip.end_date}` : '날짜 미정' }} ·
              {{ trip?.duration_days || '—' }}일
            </dd>
            <dd><AppIcon name="users" /> {{ trip?.party_size || '—' }}명</dd>
            <dd>
              <AppIcon name="wallet" /> 예산
              {{ amount(trip?.budget, trip?.base_currency_code || 'KRW') }}
            </dd>
            <dd>
              <AppIcon name="coins" /> {{ trip?.base_currency_code || '—' }}
            </dd>
          </dl>
        </div>
        <TripCitiesPanel :trip="trip" v-model:busy="writingPlan" :disabled="deleting || tripConflict"
          @updated="applyCityChange" @session-expired="requireLogin" @reload="load" />
        <nav class="app-sidebar" aria-label="여행 메뉴">
          <RouterLink
            class="sidebar-link selected"
            :to="`/trips/${route.params.id}`"
            ><AppIcon name="calendar" />일정 관리</RouterLink
          ><RouterLink class="sidebar-link" to="/transport"
            ><AppIcon name="train" />교통편</RouterLink
          ><RouterLink class="sidebar-link" to="/destinations"
            ><AppIcon name="pin" />관광지</RouterLink
          ><RouterLink
            class="sidebar-link"
            :to="`/trips/${route.params.id}/expenses`"
            ><AppIcon name="wallet" />예산·지출</RouterLink
          >
        </nav>
      </aside>
      <section class="panel">
        <div class="section-heading">
          <h2>여행 일정</h2>
          <span class="status-tag">일정 보기</span>
        </div>
        <div class="tabs-row">
          <button
            :class="{ selected: selectedDay === 0 }"
            @click="selectedDay = 0"
          >
            전체</button
          ><button
            v-for="day in days"
            :key="day"
            :class="{ selected: selectedDay === day }"
            @click="selectedDay = day"
          >
            {{ day }}일차
          </button>
        </div>
        <p v-if="!items.length" class="text-secondary py-5 text-center">
          표시할 일정이 없어요.
        </p>
        <div v-for="day in visibleDays" :key="day" class="day-group">
          <div class="day-title">{{ day }}일차</div>
          <button
            v-for="item in items.filter((i) => i.day_index === day)"
            :key="item.id"
            class="itinerary-row w-100 border-0 bg-white text-start"
            @click="selected = item"
          >
            <span class="time-chip">{{
              item.local_start_time?.slice(0, 5) || '미정'
            }}</span
            ><AppIcon name="pin" :size="20" /><strong>{{ item.title }}</strong>
          </button>
        </div>
        <button class="btn btn-outline-secondary mt-4 w-100" disabled>
          <AppIcon name="plus" />일정 추가 준비 중
        </button>
      </section>
      <section class="panel">
        <h2>{{ selected ? `${selected.day_index}일차` : '일정 상세' }}</h2>
        <div class="map-placeholder">
          <AppIcon name="pin" :size="44" /><span
            >지도 미리보기를 준비하고 있어요.</span
          >
        </div>
        <hr />
        <h3><AppIcon name="pin" /> 일정 정보</h3>
        <p class="mt-3">{{ selected?.title || '일정을 선택해 주세요.' }}</p>
        <p class="text-secondary">
          {{ selected?.local_start_time?.slice(0, 5) || '—' }} ~
          {{ selected?.local_end_time?.slice(0, 5) || '—' }}
        </p>
        <hr />
        <h3>연계 정보</h3>
        <div class="d-flex gap-2 flex-wrap mt-3">
          <RouterLink to="/transport" class="btn btn-outline-secondary btn-sm"
            >교통편</RouterLink
          ><RouterLink to="/destinations" class="btn btn-accent btn-sm"
            >관광지 탐색</RouterLink
          >
        </div>
      </section>
    </div>
  </section>
</template>
