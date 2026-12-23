<script setup>
import SceneBanner from '../components/scenes/SceneBanner.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppSidebar from '../components/AppSidebar.vue'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { api } from '../api/client.js'
import { allRows, serviceMessage } from '../api/viewHelpers'
import { tripError, tripPlaceEntry, tripLoginTarget, tripStatuses, writeTrip } from '../api/trips.js'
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
const confirmingId = ref(null),
  deletingId = ref(null),
  deleteError = ref('')
const tabs = [
  ['ALL', '전체'],
  ...Object.entries(tripStatuses),
]
const query = computed(() => search.value.trim().toLocaleLowerCase('ko-KR'))
const destinationQuery = computed(() => tripPlaceEntry(route.query))
const placeCountry = ref('')
watch(() => destinationQuery.value.destination, async (destination) => {
  placeCountry.value = ''
  if (!destination) return
  try {
    const { data } = await api.get(`destinations/${destination}/`)
    if (destinationQuery.value.destination === destination) placeCountry.value = data.country_code ?? ''
  } catch {
    // Every trip stays selectable; the trip page reports an unavailable place.
  }
}, { immediate: true })
const selectable = computed(() => placeCountry.value
  ? trips.value.filter((t) => t.cities.some((visit) => visit.country_code === placeCountry.value))
  : trips.value)
const filtered = computed(() =>
  selectable.value.filter(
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
  confirmingId.value = null
}
function askDelete(trip) {
  confirmingId.value = trip.id
  deleteError.value = ''
}
async function remove(trip) {
  if (deletingId.value !== null) return
  deletingId.value = trip.id
  deleteError.value = ''
  try {
    await writeTrip('delete', `trips/${trip.id}/`, { version: trip.plan_version })
    trips.value = trips.value.filter((row) => row.id !== trip.id)
    // 마지막 페이지의 마지막 카드를 지우면 빈 페이지가 남지 않게 한다.
    page.value = Math.min(page.value, Math.max(1, Math.ceil(filtered.value.length / 6)))
    confirmingId.value = null
  } catch (e) {
    if (e.response?.status === 401) {
      auth.account = null
      await load()
    } else if ([404, 409].includes(e.response?.status)) {
      confirmingId.value = null
      await load()
      deleteError.value = '여행이 다른 곳에서 변경돼 최신 목록을 불러왔어요. 확인한 뒤 다시 삭제해 주세요.'
    } else {
      deleteError.value = tripError(e)
    }
  } finally {
    deletingId.value = null
  }
}
onMounted(load)
// 카드의 자동차 위치: 완료는 도착, 진행 중은 가운데, 나머지는 출발점.
const routeProgress = (trip) => ({ COMPLETED: '100%', IN_PROGRESS: '50%' })[trip.status] || '0%'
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
        <SceneBanner variant="trips" />
      </header>
      <p v-if="destinationQuery.destination" class="notice-panel">이 관광지를 추가할 여행을 선택해 주세요.<template v-if="selectable.length < trips.length"> 다른 나라 여행은 목록에서 뺐어요.</template></p>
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
            selectable.filter((t) => value === 'ALL' || t.status === value).length
          }}
        </button>
      </div>
      <ApiNotice :loading="loading" :error="error" @retry="load" />
      <RouterLink v-if="loginRequired" class="btn btn-primary" :to="tripLoginTarget(route)">로그인</RouterLink>
      <p v-if="deleteError" class="alert alert-danger" role="alert">{{ deleteError }}</p>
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
                <!-- 좁은 카드에서는 날짜 단위로 줄을 바꿔 테두리 밖으로 넘치지 않게 한다. -->
                <span class="trip-date"><template v-if="trip.start_date"><span class="text-nowrap">{{ trip.start_date }} ~</span> <span class="text-nowrap">{{ trip.end_date }}</span></template><template v-else>날짜 미정</template> <span class="text-nowrap">· {{ trip.duration_days }}일</span></span>
              </p>
              <p class="trip-meta">
                <AppIcon name="users" :size="18" />{{ trip.party_size }}명
              </p>
            </div>
          </div>
          <ol v-if="trip.cities.length > 1" class="trip-route" aria-hidden="true">
            <svg class="trip-route-car" viewBox="0 0 98 40" :style="{ left: routeProgress(trip) }">
              <path d="M0 28V16L14 12L28 0H66L80 14L98 18V28Z" fill="#E4F0D0" stroke="#2F3B47" stroke-width="3" />
              <path d="M30 4H44V13H21ZM50 4H64L73 13H50Z" fill="#A1B5D8" />
              <circle cx="22" cy="30" r="9" fill="#2F3B47" /><circle cx="76" cy="30" r="9" fill="#2F3B47" />
            </svg>
            <li v-for="(visit, index) in trip.cities" :key="index">{{ visit.name_ko }}</li>
          </ol>
          <RouterLink
            :to="{ name: destinationQuery.place_entry === 'manual' ? 'trip-manual' : 'trip-detail', params: { id: trip.id }, query: destinationQuery }"
            class="btn btn-outline-secondary"
            >{{ destinationQuery.place_entry === 'manual' ? '이 여행에 직접 입력' : destinationQuery.destination ? '이 여행에 추가' : '여행 상세 보기' }} <AppIcon name="chevron" :size="18"
          /></RouterLink>
          <!-- 장소를 담을 여행을 고르는 중에는 삭제를 보여 주지 않는다. -->
          <template v-if="!destinationQuery.destination && !destinationQuery.place_entry">
            <div v-if="confirmingId === trip.id" class="trip-delete-confirm" role="group" :aria-label="`${trip.title} 삭제 확인`">
              <p>이 여행을 삭제할까요? 일정·방문 기록·지출·준비물도 함께 삭제되며 되돌릴 수 없어요.</p>
              <div>
                <button type="button" class="btn btn-sm btn-outline-secondary" :disabled="deletingId !== null" @click="confirmingId = null">취소</button>
                <button type="button" class="btn btn-sm btn-danger" :disabled="deletingId !== null" @click="remove(trip)">
                  {{ deletingId === trip.id ? '삭제 중…' : '삭제하기' }}
                </button>
              </div>
            </div>
            <div v-else class="trip-card-actions">
              <RouterLink class="btn btn-link btn-sm trip-edit" :to="{ name: 'trip-edit', params: { id: trip.id } }" :aria-label="`${trip.title} 일정 수정`">일정 수정</RouterLink>
              <button type="button" class="btn btn-link btn-sm trip-delete" :aria-label="`${trip.title} 여행 삭제`" :disabled="deletingId !== null" @click="askDelete(trip)">여행 삭제</button>
            </div>
          </template>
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
<style scoped>
.trip-card-body > div, .trip-date { min-width: 0; }
.trip-card-actions { display: flex; justify-content: center; gap: 1.25rem; margin-top: -10px; }
.trip-card .trip-card-actions .btn { margin-top: 0; }
.trip-card .trip-edit { color: var(--ink); }
.trip-card .trip-delete { color: #a3453a; }
.trip-card .trip-delete-confirm .btn { margin-top: 0; }
.trip-delete-confirm { margin-top: .75rem; padding: .75rem; border: 1px solid #e3bcb6; border-radius: .7rem; background: #fbf0ee; }
.trip-delete-confirm p { margin: 0 0 .6rem; font-size: .85rem; }
.trip-delete-confirm div { display: flex; justify-content: flex-end; gap: .5rem; }
</style>
