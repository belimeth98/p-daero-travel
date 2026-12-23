<script setup>
import SceneBanner from '../components/scenes/SceneBanner.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { catalogQuery } from '../api/catalogRoute'
import { externalPlaceSearch } from '../api/catalogFallback.js'
import { clampPage, pageNumbers } from '../api/pagination.js'
import { tripPlaceEntry } from '../api/trips.js'
import AppSidebar from '../components/AppSidebar.vue'
import BetaBadge from '../components/BetaBadge.vue'
import DestinationImage from '../components/DestinationImage.vue'
import CitySearchSelect from '../components/CitySearchSelect.vue'
import { api } from '../api/client'
import { requestMessage, setFavorite } from '../api/destinations'
import { allRows } from '../api/viewHelpers'

const props = defineProps({ mode: { type: String, default: 'browse' } })
const titles = { browse: '어디로 떠나볼까요?', favorites: '다시 가고 싶은 곳', recommendations: '취향에 가까운 여행' }
const title = computed(() => titles[props.mode])
const descriptions = { browse: '지역과 관심 있는 유형으로 다음 여행지를 찾아보세요.',
  favorites: '마음에 든 장소를 모아두고 여행을 준비해 보세요.',
  recommendations: '여행 취향과 찜, 직접 방문한 장소를 바탕으로 새로운 여행지를 제안해요.' }
const countries = ref([]), cities = ref([]), places = ref([])
const cityPicker = ref(null), citiesLoading = ref(false)
const route = useRoute()
const router = useRouter()
const filters = computed(() => catalogQuery(route.path, route.query))
const loginLink = computed(() => ({ name: 'login', query: { next: route.path, ...filters.value } }))
const loginRequired = ref(false)
const country = ref(''), city = ref(''), category = ref(''), search = ref('')
const loading = ref(false), error = ref(''), filterError = ref(''), actionError = ref('')
const page = ref(1), total = ref(0), pending = ref(new Set())
let requestId = 0, cityRequestId = 0
const pageSize = 12
const lastPage = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const jumpPage = ref('')
const categoryNames = { ATTRACTION: '관광지', CULTURE: '문화시설', LEISURE: '레포츠', FOOD: '음식점' }
const externalSearch = computed(() => {
  const active = filters.value
  const activeCountry = active.country_code ?? 'KR'
  const selectedCity = country.value === activeCountry
    ? cities.value.find(item => String(item.id) === active.city_id)?.name_ko : ''
  return externalPlaceSearch({ country: activeCountry, city: selectedCity,
    search: active.search || categoryNames[active.category] || '' })
})
const manualEntry = computed(() => ({ name: 'trips', query: tripPlaceEntry({
  place_entry: 'manual', place_title: filters.value.search,
}) }))

function resetFilters() {
  country.value = 'KR'; city.value = ''; category.value = ''; search.value = ''
  // 고르지 않고 남긴 도시 검색어도 지운다.
  cityPicker.value?.reset()
  const target = { path: route.path, query: { country_code: 'KR' } }
  if (router.resolve(target).fullPath === route.fullPath) return load()
  return router.push(target)
}

async function loadCities() {
  const id = ++cityRequestId
  cities.value = []; filterError.value = ''
  citiesLoading.value = !!country.value
  if (!country.value) return
  try {
    const rows = await allRows(`countries/${country.value}/cities/`)
    if (id === cityRequestId) cities.value = rows
  } catch (failure) {
    if (id === cityRequestId) filterError.value = requestMessage(failure)
  } finally {
    if (id === cityRequestId) citiesLoading.value = false
  }
}

async function load() {
  const id = ++requestId
  loading.value = true; error.value = ''; actionError.value = ''; places.value = []; loginRequired.value = false
  const mode = props.mode
  const params = { page: page.value, page_size: pageSize }
  if (mode !== 'favorites') {
    const { country_code = 'KR', city_id, category, search } = filters.value
    if (country_code) params.country_code = country_code
    if (city_id) params.city_id = city_id
    if (category) params.category = category
    if (search) params.search = search
  }
  if (mode === 'recommendations') params.limit = pageSize
  const path = mode === 'favorites' ? 'accounts/me/favorites/'
    : mode === 'recommendations' ? 'destinations/recommendations/' : 'destinations/'
  try {
    const { data } = await api.get(path, { params })
    if (id !== requestId) return
    places.value = mode === 'favorites' ? data.results.map(item => item.available
      ? { ...item.destination, is_favorite: true }
      : { id: item.destination_id, name: '현재 제공되지 않는 관광지', unavailable: true, is_favorite: true }) : data.results
    total.value = data.count
  } catch (failure) {
    if (id === requestId) {
      error.value = requestMessage(failure); total.value = 0
      loginRequired.value = failure.response?.status === 401
    }
  } finally {
    if (id === requestId) loading.value = false
  }
}

function applyFilters() {
  if (cityPicker.value && !cityPicker.value.validate()) return
  const query = catalogQuery(route.path, {
    country_code: country.value, city_id: String(city.value), category: category.value, search: search.value,
  })
  if (router.resolve({ path: route.path, query }).fullPath === route.fullPath) return load()
  return router.push({ path: route.path, query })
}
function jump() {
  const target = clampPage(jumpPage.value, lastPage.value)
  jumpPage.value = ''
  if (target && target !== page.value) return goPage(target - page.value)
}
function goPage(change, replace = false) {
  const query = { ...filters.value, page: String(page.value + change) }
  return router.push({ path: route.path, query, replace })
}
async function toggle(place) {
  const id = requestId
  pending.value.add(place.id); actionError.value = ''
  try {
    await setFavorite(place.id, !place.is_favorite)
    if (id !== requestId) return
    place.is_favorite = !place.is_favorite
    if (props.mode === 'favorites') {
      if (places.value.length === 1 && page.value > 1) await goPage(-1, true)
      else await load()
    } else if (props.mode === 'recommendations') await load()
  } catch (failure) {
    if (id !== requestId) return
    loginRequired.value = failure.response?.status === 401
    actionError.value = requestMessage(failure)
  }
  finally { pending.value.delete(place.id) }
}
watch(country, loadCities)
watch([() => props.mode, filters], () => {
  const query = filters.value
  country.value = props.mode === 'favorites' ? '' : query.country_code ?? 'KR'
  city.value = query.city_id ?? ''
  category.value = query.category ?? ''
  search.value = query.search ?? ''
  page.value = Number(query.page || 1)
  load()
}, { immediate: true })
onMounted(async () => {
  try {
    countries.value = (await api.get('countries/', { params: { page_size: 100 } })).data.results
  } catch (failure) { filterError.value = requestMessage(failure) }
})
</script>

<template>
  <div class="workspace shell"><AppSidebar section="explore" /><section class="workspace-main">
    <header class="mb-4 d-flex flex-wrap align-items-start justify-content-between gap-3">
      <div><p class="eyebrow">P대로 · 나의 다음 여행</p><h1>{{ title }}</h1><p class="text-secondary mt-3 mb-0">{{ descriptions[mode] }}</p></div>
      <RouterLink v-if="mode === 'recommendations'" class="btn btn-outline-secondary" to="/travel-analysis">여행 취향 분석 →</RouterLink>
      <SceneBanner variant="explore" />
    </header>
    <form v-if="mode !== 'favorites'" class="filter-panel row g-3 mb-4" @submit.prevent="applyFilters">
      <div class="col-md-3"><label for="country" class="form-label">국가<BetaBadge v-if="country && country !== 'KR'" /></label><select id="country" v-model="country" class="form-select" @change="city = ''"><option value="">모든 국가</option><option v-for="item in countries" :key="item.code" :value="item.code">{{ item.name_ko }}</option></select></div>
      <div class="col-md-3"><label for="city" class="form-label">도시</label><CitySearchSelect id="city" ref="cityPicker" v-model="city" :cities="cities" :loading="citiesLoading" :disabled="!country || citiesLoading || !cities.length" /></div>
      <div class="col-md-2"><label for="category" class="form-label">유형</label><select id="category" v-model="category" class="form-select"><option value="">모든 유형</option><option v-for="(name, code) in categoryNames" :key="code" :value="code">{{ name }}</option></select></div>
      <div class="col-md-4"><label for="search" class="form-label">도시·장소명·주소</label><div class="input-group"><input id="search" v-model="search" maxlength="200" class="form-control" placeholder="도쿄, 궁궐, 박물관…"><button class="btn btn-pdaero" :disabled="loading">찾기</button></div></div>
      <div class="col-12 d-flex justify-content-end mt-2"><button type="button" class="btn btn-outline-secondary btn-sm" :disabled="loading" @click="resetFilters">검색 조건 초기화</button></div>
      <p v-if="filterError" class="text-danger mb-0" role="alert">지역 필터: {{ filterError }}</p>
    </form>
    <div v-if="actionError" class="alert alert-warning" role="alert">{{ actionError }} <RouterLink v-if="loginRequired" :to="loginLink">로그인</RouterLink></div>
    <div v-if="loading" class="state-panel" role="status">여행지를 불러오고 있어요…</div>
    <div v-else-if="error" class="state-panel" role="alert"><p>{{ error }}</p><RouterLink v-if="loginRequired" class="btn btn-pdaero" :to="loginLink">로그인</RouterLink><button v-else class="btn btn-outline-secondary" @click="load">다시 시도</button></div>
    <div v-else-if="!places.length" class="state-panel" role="status">
      <template v-if="mode === 'favorites'">
        <h2 class="h5">아직 찜한 장소가 없어요</h2>
        <p class="text-secondary">관광지를 둘러보고 마음에 드는 곳을 찜해 보세요.</p>
        <RouterLink class="btn btn-pdaero" to="/destinations">관광지 둘러보기</RouterLink>
      </template>
      <template v-else>
        <h2 class="h5">검색 조건에 맞는 장소가 없어요</h2>
        <p class="text-secondary mt-3">등록된 관광지에서 찾고 있어요. 국가·도시를 확인하거나, 다른 방법으로 장소를 찾아보세요.</p>
        <div class="d-flex flex-wrap justify-content-center gap-2 mt-4">
          <button type="button" class="btn btn-outline-secondary" @click="resetFilters">검색 조건 초기화</button>
          <a v-if="externalSearch" :href="externalSearch.url" target="_blank" rel="noopener noreferrer" class="btn btn-guide-outline">{{ externalSearch.label }} ↗</a>
          <RouterLink :to="manualEntry" class="btn btn-pdaero">내 여행에 직접 입력</RouterLink>
        </div>
        <p class="small text-secondary mt-3 mb-0">외부 지도는 새 창에서 열려요. 직접 입력한 장소는 일정 저장을 눌러야 내 여행에 추가돼요.</p>
      </template>
    </div>
    <template v-else>
      <p class="text-secondary small">{{ mode === 'recommendations' ? '추천' : '검색 결과' }} {{ total }}곳</p>
      <p v-if="mode === 'browse' && !filters.category" class="text-secondary small">사진이 있는 곳을 먼저, 그 안에서 유형을 번갈아 보여드려요. 사진이 없는 곳은 목록 뒤쪽에 있어요.</p>
      <p v-if="mode === 'browse' && filters.category" class="text-secondary small">같은 유형에서는 사진·소개가 있는 곳부터 보여드려요.</p>
      <div class="row g-4"><div v-for="place in places" :key="place.id" class="col-md-6 col-xl-4"><article class="place-card h-100">
        <div class="d-flex justify-content-between align-items-start gap-2"><span class="badge category-badge">{{ categoryNames[place.category_code] || '관광지' }}</span><button class="btn btn-sm" :class="place.is_favorite ? 'btn-pdaero' : 'btn-outline-secondary'" :disabled="pending.has(place.id)" :aria-pressed="!!place.is_favorite" :aria-label="`${place.name} ${place.is_favorite ? '찜 해제' : '찜하기'}`" @click="toggle(place)">{{ place.is_favorite ? '찜 해제' : '찜하기' }}</button></div>
        <DestinationImage v-if="!place.unavailable" :place="place" /><h2 class="h5 mt-4"><RouterLink v-if="!place.unavailable" :to="{ path: `/destinations/${place.id}`, query: mode === 'browse' ? filters : {} }" class="place-title stretched-link">{{ place.name }}</RouterLink><span v-else>{{ place.name }}</span></h2>
        <p v-if="place.description" class="destination-summary small text-secondary">{{ place.description }}</p>
        <p class="text-secondary small mb-2">{{ place.city_name }}</p><p class="small">{{ place.address || '주소 정보가 없어요.' }}</p>
        <p v-if="place.menu_info" class="small text-secondary">메뉴 · {{ place.menu_info.slice(0, 80) }}{{ place.menu_info.length > 80 ? '…' : '' }}</p>
        <div v-if="!place.unavailable && !place.description" class="place-information-status" aria-label="정보 확인 상태">
          <span>소개 준비 중</span>
        </div>
        <p v-for="reason in place.reasons || []" :key="reason" class="recommendation-reason">{{ reason }}</p>
        <p v-if="place.description_license" class="small mb-1 position-relative z-2"><a :href="place.description_source_url" target="_blank" rel="noopener noreferrer" class="text-secondary">소개 · 위키백과</a> · <a :href="place.description_license_url" target="_blank" rel="noopener noreferrer" class="text-secondary">{{ place.description_license }}</a></p>
        <p v-if="place.attribution" class="small text-secondary mt-auto mb-0">출처 · {{ place.attribution }}</p>
      </article></div></div>
      <nav v-if="mode !== 'recommendations'" class="d-flex flex-wrap justify-content-center align-items-center gap-2 mt-4" aria-label="검색 결과 페이지">
        <button class="btn btn-outline-secondary" :disabled="page <= 1" @click="goPage(-1)">이전</button>
        <template v-for="(number, index) in pageNumbers(page, lastPage)" :key="number || `gap-${index}`">
          <span v-if="!number" class="text-secondary" aria-hidden="true">…</span>
          <button v-else type="button" class="btn" :class="number === page ? 'btn-pdaero' : 'btn-outline-secondary'"
            :aria-current="number === page ? 'page' : undefined" :aria-label="`${number}페이지`" @click="number !== page && goPage(number - page)">{{ number }}</button>
        </template>
        <button class="btn btn-outline-secondary" :disabled="page >= lastPage" @click="goPage(1)">다음</button>
      </nav>
      <form v-if="mode !== 'recommendations' && lastPage > 1" class="d-flex justify-content-center align-items-center gap-2 mt-3" novalidate @submit.prevent="jump">
        <label for="jump-page" class="small text-secondary mb-0">원하는 페이지 (1~{{ lastPage }})</label>
        <input id="jump-page" v-model="jumpPage" class="form-control jump-input" inputmode="numeric" autocomplete="off">
        <button class="btn btn-outline-secondary" :disabled="!String(jumpPage).trim()">이동</button>
      </form>
    </template>
  </section></div>
</template>

<style scoped>
.jump-input { width: 6rem; }
.destination-summary { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.7; }
.place-information-status { display: flex; flex-wrap: wrap; gap: .4rem; margin: .25rem 0 .85rem; }
.place-information-status span { border: 1px solid var(--line); border-radius: .4rem; padding: .2rem .5rem; font-size: .75rem; color: var(--muted); background: var(--soft); }
</style>
