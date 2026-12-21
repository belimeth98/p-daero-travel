<script setup>
import TripBreadcrumb from '../components/TripBreadcrumb.vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api/client'
import { planMetrics } from '../api/analysis'
import { tripError } from '../api/trips'
import ApiNotice from '../components/ApiNotice.vue'
import AppIcon from '../components/AppIcon.vue'
import MyPageLayout from '../components/MyPageLayout.vue'

const route = useRoute()
const tripPath = computed(() => route.params.id ? '/trips/' + route.params.id : '')
const report = ref(null)
const plan = computed(() => report.value?.planned)
const start = ref(''), end = ref(''), period = ref('')
const loading = ref(false), error = ref(''), needsLogin = ref(false)
let serial = 0
async function load() {
  const token = ++serial
  report.value = null
  error.value = ''
  needsLogin.value = false
  loading.value = true
  const params = { start_date: start.value || undefined, end_date: end.value || undefined }
  if (start.value && end.value) period.value = start.value + ' ~ ' + end.value
  else if (start.value) period.value = start.value + '부터'
  else period.value = end.value ? end.value + '까지' : '전체 기간'
  try {
    const endpoint = tripPath.value ? 'trips/' + route.params.id + '/analysis/' : 'accounts/me/travel-analysis/'
    const { data } = await api.get(endpoint, { params })
    if (token === serial) report.value = data
  } catch (e) {
    if (token !== serial) return
    needsLogin.value = e.response?.status === 401
    error.value = e.response?.status === 404 ? '여행을 찾을 수 없거나 접근 권한이 없어요.' : tripError(e)
  } finally {
    if (token === serial) loading.value = false
  }
}
function reset() {
  start.value = end.value = ''
  load()
}
watch(() => route.path, () => {
  if (['trip-analysis', 'travel-analysis'].includes(route.name)) reset()
}, { immediate: true })
onBeforeUnmount(() => { serial++ })
</script>

<template>
  <component :is="tripPath ? 'div' : MyPageLayout">
  <section :class="tripPath ? 'shell py-5 analysis' : 'profile-content analysis'">
    <TripBreadcrumb v-if="tripPath" :trip-id="route.params.id" current="시간·동선 분석" />
    <header class="page-heading" :class="{ 'profile-heading': !tripPath }">
      <div>
        <h1>{{ tripPath ? '시간·동선 분석' : '여행 취향 분석' }}</h1>
        <p v-if="tripPath">{{ report?.title || '여행 일정과 실제 방문을 비교해 보세요.' }}</p>
        <p v-else>다녀온 곳과 찜한 곳을 유형별로 모았어요.</p>
      </div>
      <nav class="d-flex flex-wrap gap-2" aria-label="분석 관련 메뉴">
        <RouterLink v-if="tripPath" class="btn btn-outline-secondary" :to="tripPath">여행 일정</RouterLink>
        <RouterLink class="btn btn-pdaero" :to="tripPath ? tripPath + '/visits' : '/recommendations'">
          {{ tripPath ? '방문 기록' : '맞춤 추천' }}
        </RouterLink>
      </nav>
    </header>
    <form v-if="!tripPath" class="period panel mb-4" @submit.prevent="load">
      <label>시작일<input type="date" class="form-control mt-1" v-model="start" :max="end || '9999-12-31'"></label>
      <label>종료일<input type="date" class="form-control mt-1" v-model="end" :min="start" max="9999-12-31"></label>
      <button class="btn btn-pdaero" :disabled="loading">조회</button>
      <button type="button" class="btn btn-outline-secondary" @click="reset">전체 기간</button>
    </form>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <RouterLink v-if="needsLogin" class="btn btn-pdaero mt-3" :to="{ name: 'login', query: { next: route.path } }">
      로그인 후 분석 보기
    </RouterLink>
    <div v-if="report" aria-live="polite">
      <p v-if="!tripPath" class="small text-secondary"><AppIcon name="calendar" :size="18" /> {{ period }}</p>
      <template v-if="plan">
        <article class="panel mb-4">
          <h2>여행 계획</h2>
          <p v-if="plan.undated_excluded">출발일이 정해지지 않은 일정은 전체 기간으로 조회해 주세요.</p>
          <p v-else>방문 {{ plan.visit_count }}건 · 활동 {{ plan.activity_count }}건 · 이동 {{ plan.segment_count }}구간</p>
          <div class="metrics">
            <div v-for="item in planMetrics(plan)" :key="item.label">
              {{ item.label }}<strong>{{ item.value }}</strong>
              <small>{{ item.detail }}<b v-if="item.partial"> · 부분 합계</b></small>
            </div>
            <div>이동 비중<strong>{{ plan.movement_percent == null ? '미확인' : plan.movement_percent + '%' }}</strong>
              <small>이동 시간 ÷ (이동 + 방문·활동 시간)</small>
            </div>
          </div>
          <p v-if="plan.missing_count || plan.stale_count" class="mt-3 mb-0">
            경로 미선택 {{ plan.missing_count }}구간 · 재확인 필요 {{ plan.stale_count }}구간은 합계에서 제외했어요.
          </p>
          <p class="hint">방문·활동은 시작일, 일정 사이의 경로는 출발일 기준이에요. 양쪽 시간이 모두 확인되면 이동 비중을 표시해요.</p>
        </article>
        <article class="panel">
          <h2>실제 방문</h2>
          <p v-if="report.actual.visit_count" class="fs-5">
            <b>{{ report.actual.place_count }}곳</b>에 총 <b>{{ report.actual.visit_count }}번</b> 방문했어요.
          </p>
          <p v-else>이 기간에 기록한 방문이 없어요.</p>
          <p class="hint">방문 장소의 현지 날짜로 집계해요. 직접 입력한 장소는 같은 도시에서 이름이 같으면 한 곳으로 세요.
            실제 이동 거리·시간과 이동 비중은 측정 기록이 없어 표시하지 않아요.</p>
          <RouterLink class="text-link" to="/travel-analysis">내 여행 취향 분석 보기 →</RouterLink>
        </article>
      </template>
      <article v-else class="panel">
        <template v-if="report.categories.length">
          <h2 v-if="report.top_categories.length === 1">가장 많이 찾은 유형 <mark>{{ report.top_categories[0] }}</mark></h2>
          <h2 v-else>{{ report.top_categories.join(' · ') }} 유형이 공동 1위예요.</h2>
          <p class="mt-3">방문 {{ report.visited_count }}곳 · 찜 {{ report.favorite_count }}곳</p>
          <div v-for="row in report.categories" :key="row.category" class="distribution">
            <div class="d-flex justify-content-between flex-wrap gap-2">
              <b>{{ row.label }}</b>
              <span>방문 {{ row.visited_count }}곳 · 찜 {{ row.favorite_count }}곳</span>
              <b>{{ (100 * row.total / (report.visited_count + report.favorite_count)).toFixed(1) }}%</b>
            </div>
            <div class="bar" aria-hidden="true">
              <span :style="{ width: (100 * row.total / (report.visited_count + report.favorite_count)) + '%' }"></span>
            </div>
          </div>
          <p v-if="report.visited_count + report.favorite_count < 2">기록이 한 건뿐이에요. 장소를 더 기록하면 여러 유형을 비교할 수 있어요.</p>
        </template>
        <template v-else>
          <h2>아직 분석할 기록이 없어요</h2>
          <p>관광지를 찜하거나 방문 기록에 관광지를 연결해 보세요.</p>
          <RouterLink to="/destinations" class="btn btn-pdaero">관광지 탐색</RouterLink>
        </template>
        <p class="hint">현재 이용 가능한 유형별 관광지만 집계해요. 같은 곳은 방문과 찜에서 각각 한 번씩 세요.
          방문은 현지 날짜, 찜은 저장한 날짜(한국 시간)를 기준으로 해요.</p>
      </article>
    </div>
  </section>
  </component>
</template>

<style scoped>
.analysis { max-width: 1080px; overflow-wrap: anywhere; word-break: keep-all; }
.period, .metrics { display: grid; gap: 1rem; }
.period { grid-template-columns: 1fr 1fr auto auto; align-items: end; }
.period label, .period input { min-width: 0; }
.metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.metrics > div { border-radius: var(--radius); padding: 1rem; background: var(--secondary-tint); }
.metrics > div:last-child, mark { background: var(--accent); }
.metrics strong { display: block; font-size: 1.4rem; margin: .5rem 0; }
.hint { color: var(--muted); margin: 1rem 0 0; font-size: .95rem; }
.distribution { margin: 1.6rem 0; }
.bar { margin-top: .5rem; height: 14px; background: var(--soft); border-radius: 7px; }
.bar span { display: block; height: 100%; background: var(--secondary); border-radius: inherit; }
.distribution:first-of-type .bar span { background: var(--primary); }
@media (max-width: 880px) {
  .metrics, .period { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .65rem; }
}
@media (max-width: 480px) {
  .period label { grid-column: 1 / -1; }
  .metrics > div { padding: .75rem; }
  .metrics strong { font-size: 1.15rem; }
}
</style>
