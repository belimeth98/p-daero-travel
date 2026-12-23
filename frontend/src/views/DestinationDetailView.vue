<script setup>
import { ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api } from '../api/client'
import { requestMessage, setFavorite } from '../api/destinations'
import { catalogQuery } from '../api/catalogRoute'
import DestinationImage from '../components/DestinationImage.vue'
import BetaBadge from '../components/BetaBadge.vue'
import ItineraryPlaceMap from '../components/ItineraryPlaceMap.vue'
import { kakaoPlaceSearchLink } from '../api/placeLinks'
const route = useRoute()
const loginRequired = ref(false)
const nearby = ref([]), nearbyState = ref('')
const place = ref(null), loading = ref(false), error = ref(''), actionError = ref(''), pending = ref(false)
let requestId = 0
async function load() {
  const id = ++requestId
  loginRequired.value = false
  loading.value = true; error.value = ''; place.value = null; actionError.value = ''; nearby.value = []; nearbyState.value = ''
  try {
    const { data } = await api.get(`destinations/${route.params.id}/`)
    if (id === requestId) { place.value = data; loadPhoto(id); loadNearby(id, data.id) }
  } catch (failure) { if (id === requestId) error.value = requestMessage(failure) }
  finally { if (id === requestId) loading.value = false }
}
// 주변 장소는 보조 정보라 실패해도 상세는 그대로 둔다.
async function loadNearby(id, placeId) {
  nearbyState.value = 'loading'
  try {
    const { data } = await api.get(`destinations/${placeId}/nearby/`)
    if (id !== requestId) return
    nearby.value = data.results ?? []
    nearbyState.value = nearby.value.length ? 'ready' : 'empty'
  } catch { if (id === requestId) nearbyState.value = 'error' }
}
const distanceLabel = (meters) => (meters < 1000 ? `${meters}m` : `${(meters / 1000).toFixed(1)}km`)
// 목록에서 일러스트를 쓰는 장소는 상세를 열 때만 사진을 조회한다. 없거나 실패하면 일러스트를 둔다.
async function loadPhoto(id) {
  const current = place.value
  if (current.image_url) return
  try {
    const { data } = await api.get(`destinations/${current.id}/photo/`)
    if (id === requestId && data.image_url) Object.assign(place.value, data)
  } catch { /* 일러스트 유지 */ }
}
async function toggle() {
  const current = place.value
  pending.value = true; actionError.value = ''
  try { await setFavorite(current.id, !current.is_favorite); current.is_favorite = !current.is_favorite }
  catch (failure) {
    if (place.value !== current) return
    loginRequired.value = failure.response?.status === 401
    actionError.value = requestMessage(failure)
  }
  finally { pending.value = false }
}
watch(() => route.params.id, load, { immediate: true })
</script>

<template>
  <section class="container py-5">
    <RouterLink :to="{ path: '/destinations', query: catalogQuery('/destinations', route.query) }" class="text-secondary">← 관광지 둘러보기</RouterLink>
    <header v-if="loading || error" class="page-heading mt-4"><h1>관광지 상세</h1></header>
    <div v-if="loading" class="state-panel mt-4" role="status">장소를 불러오고 있어요…</div>
    <div v-else-if="error" class="state-panel mt-4" role="alert"><p>{{ error }}</p><button class="btn btn-outline-secondary" @click="load">다시 시도</button></div>
    <article v-else-if="place" class="place-card detail-card mt-4">
      <header>
        <p class="eyebrow">{{ place.city_name || '다음 여행지' }}<BetaBadge v-if="place.country_code && place.country_code !== 'KR'" /></p>
        <h1>{{ place.name }}</h1>
      </header>
      <DestinationImage :place="place" variant="detail" />
      <section class="mt-4" aria-label="관광지 소개">
        <h2 class="h5">어떤 곳인가요?</h2>
        <p class="mt-3 destination-description">{{ place.description || '소개 준비 중이에요. 자료가 확인되면 이곳에서 안내해 드릴게요.' }}</p>
        <p v-if="place.description" class="small text-secondary">
          <a :href="place.description_source_url" target="_blank" rel="noopener noreferrer">소개 자료 · {{ place.description_attribution }}</a>
          <span v-if="place.description_license"> · <a :href="place.description_license_url" target="_blank" rel="noopener noreferrer">{{ place.description_license }}</a></span>
          <span v-if="place.description_checked_at"> · 조회일 {{ new Date(place.description_checked_at).toLocaleDateString('ko-KR') }}</span>
        </p>
      </section>
      <p class="text-secondary mt-3">{{ place.address || '주소 정보가 없어요.' }}</p>
      <section class="mt-4" aria-label="위치">
        <h2 class="h5">위치</h2>
        <ItineraryPlaceMap :destination-id="place.id" :place-name="place.name || ''" :city-name="place.city_name || ''" :country-code="place.country_code || ''" />
        <a v-if="place.country_code === 'KR'" :href="kakaoPlaceSearchLink(place.name, place.city_name || '')" target="_blank" rel="noopener noreferrer" class="small d-inline-block mt-2">카카오맵에서 길찾기·주변 보기 ↗</a>
      </section>
      <section class="mt-4" aria-label="주변 장소">
        <h2 class="h5">주변 장소</h2>
        <p v-if="nearbyState === 'loading'" class="small text-secondary" role="status">주변 장소를 찾고 있어요…</p>
        <p v-else-if="nearbyState === 'error'" class="small text-secondary">주변 장소를 불러오지 못했어요.</p>
        <p v-else-if="nearbyState === 'empty'" class="small text-secondary">5km 안에 등록된 다른 장소가 없어요.</p>
        <ul v-else class="list-unstyled mb-0">
          <li v-for="other in nearby" :key="other.id" class="d-flex justify-content-between gap-3 py-1">
            <RouterLink :to="{ name: 'destination-detail', params: { id: other.id } }">{{ other.name }}</RouterLink>
            <span class="text-secondary small">{{ distanceLabel(other.distance_m) }}</span>
          </li>
        </ul>
      </section>
      <dl class="row mt-4"><dt class="col-sm-3">자료 출처</dt><dd class="col-sm-9"><a :href="place.source_url" target="_blank" rel="noopener noreferrer">{{ place.attribution }}</a></dd><dt class="col-sm-3">정보 확인일</dt><dd class="col-sm-9">{{ place.fetched_at ? new Date(place.fetched_at).toLocaleDateString('ko-KR') : '확인일 정보 없음' }}</dd></dl>
      <section v-if="place.menu_info || place.website_url" class="border rounded-3 p-3 my-4" aria-label="이용 정보">
        <h2 class="h5">{{ place.menu_info ? '메뉴' : '이용 정보' }}</h2>
        <p v-if="place.menu_info" class="mt-3">{{ place.menu_info }}</p>
        <a v-if="place.website_url" :href="place.website_url" target="_blank" rel="noopener noreferrer" class="small">공식 사이트</a>
        <p class="small text-secondary mt-3 mb-0">운영시간은 방문 전에 확인해 주세요.</p>
      </section>
      <p v-if="actionError" class="text-danger" role="alert">{{ actionError }}
        <RouterLink v-if="loginRequired" :to="{ name: 'login', query: { next: route.path } }">로그인</RouterLink>
      </p>
      <div class="d-flex flex-wrap gap-2">
        <button class="btn btn-pdaero" :disabled="pending" :aria-pressed="!!place.is_favorite" @click="toggle">{{ place.is_favorite ? '찜 해제' : '이 장소 찜하기' }}</button>
        <RouterLink v-if="place.city_id" class="btn btn-guide-outline" :to="{ name: 'trips', query: { destination: place.id } }">내 여행 일정에 추가</RouterLink>
      </div>
    </article>
  </section>
</template>

<style scoped>
.destination-description { white-space: pre-line; line-height: 1.9; overflow-wrap: anywhere; }
</style>
