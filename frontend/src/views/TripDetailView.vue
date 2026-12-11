<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { api } from '../api/client'
import { amount, allRows, serviceMessage } from '../api/viewHelpers'
const route = useRoute(),
  trip = ref(null),
  items = ref([]),
  loading = ref(false),
  error = ref(''),
  selectedDay = ref(0),
  selected = ref(null)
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
    if (id === requestId) error.value = serviceMessage(e)
  } finally {
    if (id === requestId) loading.value = false
  }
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
      <h1>{{ trip?.title || '여행 일정' }}</h1>
      <div class="page-heading-actions">
        <button class="btn btn-outline-secondary" disabled>
          <AppIcon name="route" />공유하기</button
        ><button class="btn btn-outline-secondary" disabled>
          <AppIcon name="edit" />여행 수정</button
        ><button class="btn btn-primary" disabled>일정 저장</button>
      </div>
    </header>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <div class="trip-detail-grid">
      <aside class="trip-side">
        <div class="panel">
          <dl>
            <dd>
              <AppIcon name="calendar" />
              {{ trip?.start_date || '날짜 미정' }} ·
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
