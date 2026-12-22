<script setup>
import SceneBanner from '../components/scenes/SceneBanner.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { catalogQuery } from '../api/catalogRoute'
import AppSidebar from '../components/AppSidebar.vue'
import DestinationImage from '../components/DestinationImage.vue'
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
const categoryNames = { ATTRACTION: '관광지', CULTURE: '문화시설', LEISURE: '레포츠', FOOD: '음식점' }

async function loadCities() {
  const id = ++cityRequestId
  cities.value = []; filterError.value = ''
  if (!country.value) return
  try {
    const rows = await allRows(`countries/${country.value}/cities/`)
    if (id === cityRequestId) cities.value = rows
  } catch (failure) {
    if (id === cityRequestId) filterError.value = requestMessage(failure)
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
  const query = catalogQuery(route.path, {
    country_code: country.value, city_id: String(city.value), category: category.value, search: search.value,
  })
  if (router.resolve({ path: route.path, query }).fullPath === route.fullPath) return load()
  return router.push({ path: route.path, query })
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
      <div class="col-md-3"><label for="country" class="form-label">국가</label><select id="country" v-model="country" class="form-select" @change="city = ''"><option value="">모든 국가</option><option v-for="item in countries" :key="item.code" :value="item.code">{{ item.name_ko }}</option></select></div>
      <div class="col-md-3"><label for="city" class="form-label">도시</label><select id="city" v-model="city" class="form-select" :disabled="!cities.length"><option value="">모든 도시</option><option v-for="item in cities" :key="item.id" :value="item.id">{{ item.name_ko }}</option></select></div>
      <div class="col-md-2"><label for="category" class="form-label">유형</label><select id="category" v-model="category" class="form-select"><option value="">모든 유형</option><option v-for="(name, code) in categoryNames" :key="code" :value="code">{{ name }}</option></select></div>
      <div class="col-md-4"><label for="search" class="form-label">도시·장소명·주소</label><div class="input-group"><input id="search" v-model="search" maxlength="200" class="form-control" placeholder="도쿄, 궁궐, 박물관…"><button class="btn btn-pdaero" :disabled="loading">찾기</button></div></div>
      <p v-if="filterError" class="text-danger mb-0" role="alert">지역 필터: {{ filterError }}</p>
    </form>
    <div v-if="actionError" class="alert alert-warning" role="alert">{{ actionError }} <RouterLink v-if="loginRequired" :to="loginLink">로그인</RouterLink></div>
    <div v-if="loading" class="state-panel" role="status">여행지를 불러오고 있어요…</div>
    <div v-else-if="error" class="state-panel" role="alert"><p>{{ error }}</p><RouterLink v-if="loginRequired" class="btn btn-pdaero" :to="loginLink">로그인</RouterLink><button v-else class="btn btn-outline-secondary" @click="load">다시 시도</button></div>
    <div v-else-if="!places.length" class="state-panel"><h2 class="h5">아직 보여드릴 장소가 없어요</h2><p class="text-secondary mb-0">{{ mode === 'favorites' ? '관광지를 둘러보고 마음에 드는 곳을 찜해 보세요.' : '다른 지역이나 검색 조건으로 찾아보세요.' }}</p><RouterLink v-if="mode === 'favorites'" class="btn btn-pdaero mt-3" to="/destinations">관광지 둘러보기</RouterLink></div>
    <template v-else>
      <p class="text-secondary small">{{ mode === 'recommendations' ? '추천' : '검색 결과' }} {{ total }}곳</p>
      <div class="row g-4"><div v-for="place in places" :key="place.id" class="col-md-6 col-xl-4"><article class="place-card h-100">
        <div class="d-flex justify-content-between align-items-start gap-2"><span class="badge category-badge">{{ categoryNames[place.category_code] || '관광지' }}</span><button class="btn btn-sm" :class="place.is_favorite ? 'btn-pdaero' : 'btn-outline-secondary'" :disabled="pending.has(place.id)" :aria-pressed="!!place.is_favorite" :aria-label="`${place.name} ${place.is_favorite ? '찜 해제' : '찜하기'}`" @click="toggle(place)">{{ place.is_favorite ? '찜 해제' : '찜하기' }}</button></div>
        <DestinationImage :place="place" /><h2 class="h5 mt-4"><RouterLink v-if="!place.unavailable" :to="{ path: `/destinations/${place.id}`, query: mode === 'browse' ? filters : {} }" class="place-title">{{ place.name }}</RouterLink><span v-else>{{ place.name }}</span></h2>
        <p v-if="place.description" class="destination-summary small text-secondary">{{ place.description }}</p><p v-else-if="!place.unavailable" class="small text-secondary">소개 준비 중</p>
        <p class="text-secondary small mb-2">{{ place.city_name }}</p><p class="small">{{ place.address || '주소 정보가 없어요.' }}</p>
        <p class="small mb-2" :class="place.price_info ? 'text-body' : 'text-secondary'">{{ place.price_info ? '공개 요금 · ' + place.price_info.slice(0, 90) + (place.price_info.length > 90 ? '…' : '') : '가격 미확인 · 방문 전 확인해 주세요' }}</p>
        <p v-if="place.menu_info" class="small text-secondary">메뉴 · {{ place.menu_info.slice(0, 80) }}{{ place.menu_info.length > 80 ? '…' : '' }}</p>
        <p v-for="reason in place.reasons || []" :key="reason" class="recommendation-reason">{{ reason }}</p>
        <p v-if="place.attribution" class="small text-secondary mt-auto mb-0">출처 · {{ place.attribution }}</p>
      </article></div></div>
      <nav v-if="mode !== 'recommendations'" class="d-flex justify-content-center align-items-center gap-3 mt-4" aria-label="검색 결과 페이지"><button class="btn btn-outline-secondary" :disabled="page <= 1" @click="goPage(-1)">이전</button><span>{{ page }} / {{ Math.max(1, Math.ceil(total / pageSize)) }}</span><button class="btn btn-outline-secondary" :disabled="page * pageSize >= total" @click="goPage(1)">다음</button></nav>
    </template>
  </section></div>
</template>

<style scoped>
.destination-summary { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.7; }
</style>
