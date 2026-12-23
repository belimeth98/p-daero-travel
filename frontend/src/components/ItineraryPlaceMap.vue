<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api/client.js'
import { loadCityMap } from '../api/cityMap.js'
import { loadKakaoMaps } from '../api/kakaoSdk.js'
import AppIcon from './AppIcon.vue'
import { kakaoPinLink, kakaoPlaceIdLink, placeMapLabel, placeMapLink } from '../api/placeLinks.js'

const props = defineProps({
  destinationId: { type: [Number, String], default: null },
  tripId: { type: [Number, String], default: null },
  itineraryId: { type: [Number, String], default: null },
  planVersion: { type: Number, default: null },
  // 지도를 그릴 수 없을 때 이름으로 직접 찾아볼 수 있도록 하는 대안 링크용 값
  placeName: { type: String, default: '' },
  cityName: { type: String, default: '' },
  countryCode: { type: String, default: '' },
  kakaoPlaceId: { type: String, default: null },
})
const configured = {
  kakao: Boolean(import.meta.env.VITE_KAKAO_JS_KEY?.trim()),
  google: Boolean(import.meta.env.VITE_GOOGLE_MAPS_BROWSER_KEY?.trim()),
}
const canvas = ref(null)
const place = ref(null)
const status = ref('loading')
const mapBusy = ref(false)
const mapError = ref('')
const authFailed = ref(false)
const candidates = ref([])
const confirmationNeeded = ref(false)
const showLocationNotice = ref(false)
const selectedCandidate = ref(null)
const source = ref('DB')
const matchedById = ref(false)
const savedPlaceLink = computed(() => kakaoPlaceIdLink(props.kakaoPlaceId))
const position = computed(() => {
  const lat = place.value?.latitude
  const lng = place.value?.longitude
  if (lat == null || lng == null || String(lat).trim() === '' || String(lng).trim() === '') return null
  const point = { lat: Number(lat), lng: Number(lng) }
  return Number.isFinite(point.lat) && Math.abs(point.lat) <= 90
    && Number.isFinite(point.lng) && Math.abs(point.lng) <= 180 ? point : null
})
// 위치 조회나 지도 표시가 안 될 때도 사용자가 위치를 확인할 수 있는 외부 검색 링크.
const showFallback = computed(() => ['error', 'unconfigured', 'notfound', 'missing', 'unavailable'].includes(status.value) || !!mapError.value)
const fallbackCountry = computed(() => props.countryCode || place.value?.country_code)
// Domestic places are drawn on Kakao Map, everything else on Google Maps.
const provider = computed(() => fallbackCountry.value === 'KR' || source.value === 'KAKAO_LOCAL' ? 'kakao' : 'google')
const mapLink = computed(() => {
  if (place.value?.map_url) return place.value.map_url
  if (!position.value) return ''
  const { lat, lng } = position.value
  if (provider.value === 'kakao') return kakaoPinLink(place.value.name, lat, lng)
  return 'https://www.google.com/maps/search/?' + new URLSearchParams({ api: '1', query: `${lat},${lng}` })
})
const fallbackLink = computed(() => savedPlaceLink.value || placeMapLink(props.placeName, fallbackCountry.value, props.cityName))
const fallbackLabel = computed(() => placeMapLabel(fallbackCountry.value))
const notice = computed(() => (status.value === 'notfound' && savedPlaceLink.value
  ? '저장한 장소를 지도에 표시하지 못했어요. 아래 링크에서 확인해 주세요.' : {
  loading: '관광지 위치를 불러오고 있어요.',
  empty: '관광지가 연결된 일정을 선택하면 위치를 보여드려요.',
  unavailable: '이 관광지의 위치 정보를 확인할 수 없어요.',
  missing: '이 관광지는 등록된 좌표가 없어 지도에 표시할 수 없어요.',
  unconfigured: '지도를 표시할 수 없어요. 아래 링크에서 위치를 확인해 주세요.',
  error: '위치 정보를 불러오지 못했어요. 다시 시도해 주세요.',
  notfound: '이름으로 찾은 위치가 없어요. 장소명과 방문 도시를 확인해 주세요.',
  conflict: '일정이 변경됐어요. 최신 일정을 불러온 후 다시 확인해 주세요.',
}[status.value] || mapError.value))

let revision = 0
let controller
let map
let marker
let maps
let drawnWith

function clearMarker() {
  if (marker) {
    if (marker.setMap) marker.setMap(null)
    else marker.map = null
  }
  marker = null
}

function authFailure() {
  clearMarker()
  authFailed.value = true
  mapBusy.value = false
  mapError.value = '지도를 연결하지 못했어요. 아래 링크에서 위치를 확인해 주세요.'
}

async function draw(ticket) {
  mapBusy.value = true
  mapError.value = ''
  try {
    const wanted = provider.value
    if (drawnWith && drawnWith !== wanted) {
      clearMarker()
      map = null
      canvas.value?.replaceChildren()
    }
    drawnWith = wanted
    if (wanted === 'kakao') {
      const kakao = await loadKakaoMaps()
      if (ticket !== revision || !canvas.value || !position.value) return
      const center = new kakao.LatLng(position.value.lat, position.value.lng)
      if (!map) map = new kakao.Map(canvas.value, { center, level: 3 })
      else { map.relayout(); map.setCenter(center); map.setLevel(3) }
      clearMarker()
      marker = new kakao.Marker({ map, position: center, title: place.value.name })
      return
    }
    maps = await loadCityMap()
    const [{ Map }, { AdvancedMarkerElement }] = await Promise.all([
      maps.importLibrary('maps'), maps.importLibrary('marker'),
    ])
    if (ticket !== revision || !canvas.value || !position.value) return
    if (authFailed.value) throw new Error('Map authentication failed')
    if (!map) {
      map = new Map(canvas.value, {
        center: position.value, zoom: 15,
        mapId: import.meta.env.VITE_GOOGLE_MAP_ID || 'DEMO_MAP_ID',
        mapTypeControl: false, streetViewControl: false,
        gestureHandling: 'cooperative', clickableIcons: false,
      })
    } else {
      map.setCenter(position.value)
      map.setZoom(15)
    }
    clearMarker()
    marker = new AdvancedMarkerElement({ map, position: position.value, title: place.value.name })
  } catch {
    if (ticket === revision) {
      clearMarker()
      mapError.value = authFailed.value
        ? '지도를 연결하지 못했어요. 아래 링크에서 위치를 확인해 주세요.'
        : '지도를 불러오지 못했어요. 다시 시도하거나 아래 링크에서 위치를 확인해 주세요.'
    }
  } finally {
    if (ticket === revision) mapBusy.value = false
  }
}

async function refresh() {
  const ticket = ++revision
  controller?.abort()
  clearMarker()
  place.value = null
  candidates.value = []
  confirmationNeeded.value = false
  showLocationNotice.value = false
  selectedCandidate.value = null
  source.value = 'DB'
  matchedById.value = false
  mapError.value = ''
  mapBusy.value = false
  if (props.destinationId == null && (!props.tripId || !props.itineraryId)) {
    status.value = 'empty'
    return
  }
  status.value = 'loading'
  const request = (controller = new AbortController())
  try {
    const url = props.destinationId != null ? `destinations/${props.destinationId}/`
      : `trips/${props.tripId}/itineraries/${props.itineraryId}/map-place/`
    const { data } = await api.get(url, { signal: request.signal })
    if (ticket !== revision) return
    source.value = data.source || 'DB'
    matchedById.value = data.matched_by === 'PLACE_ID'
    if (props.destinationId != null) {
      place.value = data
    } else {
      candidates.value = data.results || []
      if (!candidates.value.length) {
        status.value = 'notfound'
        return
      }
      confirmationNeeded.value = data.auto_select == null
      showLocationNotice.value = confirmationNeeded.value
      selectedCandidate.value = data.auto_select ?? 0
      place.value = candidates.value[selectedCandidate.value]
    }
    await displayPlace(ticket)
  } catch (error) {
    if (ticket === revision) status.value = error.response?.status === 404 ? 'unavailable'
      : error.response?.status === 409 ? 'conflict' : 'error'
  }
}

async function displayPlace(ticket) {
  if (!position.value) { status.value = 'missing'; return }
  if (!configured[provider.value]) { status.value = 'unconfigured'; return }
  status.value = 'ready'
  await nextTick()
  if (ticket === revision) await draw(ticket)
}

async function choosePlace(index) {
  if (!candidates.value[index]) return
  const ticket = ++revision
  clearMarker()
  mapError.value = ''
  selectedCandidate.value = index
  showLocationNotice.value = confirmationNeeded.value
  place.value = candidates.value[index]
  await displayPlace(ticket)
}

watch(() => [props.destinationId, props.tripId, props.itineraryId, props.planVersion, props.kakaoPlaceId], refresh, { immediate: true })
window.addEventListener('pdaero-map-auth-error', authFailure)
onBeforeUnmount(() => {
  revision++
  controller?.abort()
  window.removeEventListener('pdaero-map-auth-error', authFailure)
  clearMarker()
  if (map && maps && drawnWith === 'google') maps.event.clearInstanceListeners(map)
  map = null
})
</script>

<template>
  <figure class="itinerary-place-map">
    <div v-if="showLocationNotice" class="alert alert-warning alert-dismissible map-location-notice" role="alert">
      <p>{{ selectedCandidate === 0 ? '첫 번째 검색 결과를 지도에 표시했어요.' : '선택한 검색 결과를 지도에 표시했어요.' }} 방문할 장소와 주소가 맞는지 확인해 주세요.</p>
      <button type="button" class="btn-close" aria-label="위치 안내 닫기" @click="showLocationNotice = false"></button>
    </div>
    <details v-if="confirmationNeeded && candidates.length > 1" class="map-choices">
      <summary>다른 장소로 변경 ({{ candidates.length }}개)</summary>
      <button v-for="(candidate, index) in candidates" :key="index" type="button"
        class="map-choice" :aria-pressed="selectedCandidate === index" @click="choosePlace(index)">
        <strong>{{ candidate.name }}</strong><small>{{ candidate.address || '주소 미제공' }}</small>
        <small v-if="candidate.city_matches === false">방문 도시와 같은 지역인지 확인해 주세요.</small>
      </button>
    </details>
    <div class="map-frame" :aria-busy="status === 'loading' || mapBusy">
      <div v-show="status === 'ready' && !mapError" ref="canvas" class="map-canvas"
        role="region" :aria-label="`${place?.name || '관광지'} 위치 지도`"></div>
      <div v-if="status !== 'ready' || mapError" class="map-state" :role="status === 'error' || mapError ? 'alert' : 'status'">
        <AppIcon name="pin" :size="40" />
        <p>{{ notice }}</p>
        <button v-if="status === 'error' || (mapError && !authFailed)" type="button"
          class="btn btn-outline-secondary btn-sm" @click="refresh">다시 시도</button>
        <template v-if="showFallback && fallbackLink">
          <a :href="fallbackLink" target="_blank" rel="noopener noreferrer" class="btn btn-outline-secondary btn-sm">{{ fallbackLabel }}에서 {{ savedPlaceLink ? '저장한 장소 보기' : '위치 찾기' }} ↗</a>
          <small v-if="!savedPlaceLink">장소 이름이나 주소를 {{ fallbackLabel }}에서 직접 찾아 위치를 확인해 주세요.</small>
        </template>
      </div>
      <p v-if="mapBusy" class="map-loading" role="status">지도를 불러오고 있어요…</p>
    </div>
    <figcaption v-if="mapLink" class="map-caption">
      <span>{{ place.name }}</span>
      <a :href="mapLink" target="_blank" rel="noopener noreferrer">지도에서 크게 보기 ↗</a>
    </figcaption>
    <p v-if="source === 'GOOGLE_PLACES'" class="map-source">
      <span class="google-attribution" translate="no">Google Maps</span> · 이름으로 검색한 위치예요. 방문할 장소와 주소가 맞는지 확인해 주세요.
    </p>
    <p v-if="source === 'KAKAO_LOCAL' && !matchedById" class="map-source">
      카카오맵 · 이름으로 검색한 위치예요. 방문할 장소와 주소가 맞는지 확인해 주세요.
    </p>
    <p v-if="mapLink && place.address" class="map-source">{{ place.address }}</p>
    <ul v-if="source === 'GOOGLE_PLACES' && (place?.attributions?.length || confirmationNeeded)" class="map-credits">
      <template v-for="(candidate, index) in (confirmationNeeded ? candidates : [place])" :key="index">
        <li v-for="(credit, number) in candidate.attributions || []" :key="`${index}-${number}`">
          <a v-if="credit.provider_uri" :href="credit.provider_uri" target="_blank" rel="noopener noreferrer">{{ credit.provider }}</a>
          <span v-else>{{ credit.provider }}</span>
        </li>
      </template>
    </ul>
    <p v-if="mapLink && place.attribution" class="map-source">
      장소 정보:
      <a v-if="place.source_url" :href="place.source_url" target="_blank" rel="noopener noreferrer">{{ place.attribution }}</a>
      <span v-else>{{ place.attribution }}</span>
    </p>
  </figure>
</template>

<style scoped>
.itinerary-place-map { margin: 0; min-width: 0; }
.map-frame { position: relative; overflow: hidden; border-radius: 14px; background: #f3f4f6; }
.map-canvas { width: 100%; height: 280px; }
.map-state { min-height: 240px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; padding: 24px; color: var(--muted); text-align: center; }
.map-state p { margin: 0; }
.map-loading { position: absolute; top: 12px; left: 12px; right: 12px; margin: 0; padding: 8px 12px; border-radius: 8px; background: white; color: var(--ink); text-align: center; }
.map-caption { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 6px 12px; margin-top: 8px; font-size: .85rem; overflow-wrap: anywhere; }
.map-source { margin: 4px 0 0; color: var(--muted); font-size: .75rem; overflow-wrap: anywhere; }
.map-location-notice { margin-bottom: 12px; font-size: .875rem; }
.map-location-notice p { margin: 0; }
.map-choices { margin-bottom: 12px; }
.map-choices summary { cursor: pointer; font-size: .875rem; }
.map-choice { display: block; width: 100%; text-align: left; border: 1px solid var(--line); border-radius: 10px; background: white; padding: 10px 12px; margin-top: 8px; color: var(--ink); overflow-wrap: anywhere; }
.map-choice[aria-pressed='true'] { background: #e4eefc; border-color: #5b8def; }
.map-choice small { display: block; margin-top: 4px; color: var(--muted); }
.map-credits { margin: 4px 0 0; padding-left: 16px; font-size: .75rem; }
.google-attribution { font-family: Roboto, Arial, sans-serif; font-weight: 400; font-size: 14px; letter-spacing: normal; white-space: nowrap; color: #5e5e5e; }
@media (max-width: 480px) { .map-canvas { height: 240px; } }
</style>
