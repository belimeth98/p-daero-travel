<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api/client'
import { loadCityMap } from '../api/cityMap'
import { writeTrip, tripError } from '../api/trips'
import BetaBadge from './BetaBadge.vue'

const props = defineProps({ trip: { type: Object, required: true }, day: Number })
const canvas = ref(null), data = ref(null), message = ref(''), busy = ref(false), opened = ref(false)
const configured = Boolean(import.meta.env.VITE_GOOGLE_MAPS_BROWSER_KEY?.trim())
const stops = computed(() => data.value?.stops || [])
const centers = computed(() => data.value?.markers || [])
const points = computed(() => {
  const covered = new Set(stops.value.map(p => p.city_id))
  return [...stops.value, ...centers.value.filter(c => !covered.has(c.city_id) && c.latitude != null && c.longitude != null)]
})
const connections = computed(() => (data.value?.connections || []).map(pair => ({
  start: stops.value.find(p => p.id === pair.from_id),
  end: stops.value.find(p => p.id === pair.to_id),
})))
const index = ref(0), mode = ref(''), warnings = ref([]), drawn = ref(false)
const pair = computed(() => connections.value[index.value])
const modes = computed(() => [
  ['WALK', '도보', 'walking'], ['CAR', '자동차', 'driving'], ['TRANSIT', '대중교통', 'transit'],
].filter(([code]) => (!props.trip.allowed_modes?.length || props.trip.allowed_modes.includes(code))
  && !(code === 'TRANSIT' && pair.value?.start.country_code === 'JP')))
const position = p => ({ lat: Number(p.latitude), lng: Number(p.longitude) })
const coords = p => p.latitude + ',' + p.longitude
const cityLink = p => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(
  p.google_place_id ? p.name : p.latitude == null || p.longitude == null ? p.name + ' ' + p.country_code : coords(p),
) + (p.google_place_id ? '&query_place_id=' + encodeURIComponent(p.google_place_id) : '')
const credits = computed(() => [...new Set(stops.value.flatMap(p => p.attributions || []))])
const directions = computed(() => {
  if (!pair.value || !mode.value) return ''
  const travelmode = modes.value.find(m => m[0] === mode.value)?.[2]
  if (!travelmode) return ''
  return 'https://www.google.com/maps/dir/?' + new URLSearchParams({
    api: 1, origin: coords(pair.value.start), destination: coords(pair.value.end), travelmode,
  })
})

let request = 0, routeRequest = 0
let pins = [], map, line, maps
const routing = ref(false)
function resetRoute() {
  routeRequest++
  line?.setMap(null)
  line = null
  drawn.value = routing.value = false
  warnings.value = []
}
function closeMap() {
  request++
  resetRoute()
  for (const marker of pins) marker.map = null
  pins = []
  map = null
  opened.value = busy.value = false
}
function authFailure() {
  closeMap()
  message.value = '지도 인증에 실패했어요. 아래 Google 지도 링크를 이용해 주세요.'
}
async function refresh() {
  closeMap()
  index.value = 0
  message.value = ''
  data.value = null
  const id = request
  try {
    const response = await api.get('trips/' + props.trip.id + '/map/', {
      params: props.day ? { day_index: props.day } : {},
    })
    if (id === request) data.value = response.data
  } catch {
    if (id === request) message.value = '지도 정보를 불러오지 못했어요.'
  }
}
function fit(locations) {
  const bounds = new maps.LatLngBounds()
  locations.forEach(p => bounds.extend(p))
  if (bounds.getNorthEast().equals(bounds.getSouthWest())) map.setCenter(bounds.getCenter())
  else map.fitBounds(bounds, 36)
}
async function open() {
  const id = request
  busy.value = opened.value = true
  message.value = ''
  try {
    // Saved Google places get their position only now, when the map is asked for.
    const response = await api.get('trips/' + props.trip.id + '/map/', {
      params: { places: 1, ...(props.day ? { day_index: props.day } : {}) },
    })
    if (id !== request) return
    data.value = response.data
    maps = await loadCityMap()
    const [{ Map }, { AdvancedMarkerElement }] = await Promise.all([
      maps.importLibrary('maps'), maps.importLibrary('marker'),
    ])
    if (id !== request) return
    map = new Map(canvas.value, { mapId: import.meta.env.VITE_GOOGLE_MAP_ID || 'DEMO_MAP_ID',
      zoom: stops.value.length ? 14 : 11, streetViewControl: false, mapTypeControl: false })
    for (const [i, point] of points.value.entries()) {
      const title = point.id ? (i + 1) + '. ' + point.name : point.name
      const marker = new AdvancedMarkerElement({ map, position: position(point), title })
      if (point.id) {
        const badge = document.createElement('span')
        badge.textContent = String(i + 1)
        badge.className = 'stop-marker'
        marker.append(badge)
      }
      pins.push(marker)
    }
    fit(points.value.map(position))
  } catch {
    if (id === request) {
      closeMap()
      message.value = '내장 지도를 불러오지 못했어요. 아래 링크를 이용해 주세요.'
    }
  } finally {
    if (id === request) busy.value = false
  }
}
async function showRoute() {
  resetRoute()
  const id = routeRequest
  routing.value = true
  message.value = ''
  try {
    const { data: route } = await writeTrip('post', 'trips/' + props.trip.id + '/map/route/', {
      data: { from_id: pair.value.start.id, to_id: pair.value.end.id, mode: mode.value },
    })
    if (id !== routeRequest) return
    if (!route.available) {
      message.value = route.message
      return
    }
    line = new maps.Polyline({ map, path: route.path, strokeColor: '#435c78', strokeWeight: 5 })
    fit(route.path)
    warnings.value = route.warnings
    drawn.value = true
  } catch (error) {
    if (id === routeRequest) message.value = tripError(error)
  } finally {
    if (id === routeRequest) routing.value = false
  }
}
watch([index, mode], resetRoute)
watch(modes, choices => {
  if (!choices.some(m => m[0] === mode.value)) mode.value = choices[0]?.[0] || ''
}, { immediate: true })
watch(() => [props.trip.id, props.trip.plan_version, props.day], refresh, { immediate: true })
window.addEventListener('pdaero-map-auth-error', authFailure)
onBeforeUnmount(() => {
  window.removeEventListener('pdaero-map-auth-error', authFailure)
  closeMap()
})
</script>

<template>
  <div class="d-grid gap-2">
    <h3 class="h6">{{ stops.length ? '해외 관광지 방문 순서' : '해외 도시 방문 순서' }}<BetaBadge /></h3>
    <div v-if="opened" ref="canvas" class="city-map" aria-label="해외 일정 지도"></div>
    <button v-if="configured && points.length && !opened" class="btn btn-outline-secondary" @click="open">Google 지도 표시</button>
    <p v-if="busy || routing" role="status">불러오는 중…</p>
    <p v-if="message" class="small" role="alert">{{ message }}</p>
    <p v-if="data?.unresolved" class="small" role="status">저장한 장소 {{ data.unresolved }}곳은 위치를 불러오지 못해 지도에서 뺐어요.</p>
    <p v-if="credits.length" class="small text-secondary mb-0">장소 정보: {{ credits.join(', ') }}</p>
    <ol v-if="stops.length" class="mb-1">
      <li v-for="place in stops" :key="place.id">
        <a :href="cityLink(place)" rel="noopener noreferrer" target="_blank">{{ place.name }} ↗</a>
        <small> · {{ place.day_index }}일차</small>
      </li>
    </ol>
    <div v-if="pair && mode" class="d-grid gap-2">
      <label>이동 구간
        <select v-model="index" class="form-select">
          <option v-for="(item, i) in connections" :key="item.start.id" :value="i">
            {{ item.start.day_index }}일차 · {{ item.start.name }} → {{ item.end.name }}
          </option>
        </select>
      </label>
      <label>이동 수단
        <select v-model="mode" class="form-select">
          <option v-for="m in modes" :key="m[0]" :value="m[0]">{{ m[1] }}</option>
        </select>
      </label>
      <button v-if="opened && data.route_enabled && !drawn" :disabled="busy || routing" class="btn btn-primary" @click="showRoute">선택 구간 경로 표시</button>
      <p v-if="drawn" class="small mb-0">Google 지도에서 조회한 현재 구간의 예상 경로입니다.</p>
      <p v-for="(warning, i) in warnings" :key="i" class="small mb-0">{{ warning }}</p>
      <a :href="directions" target="_blank" rel="noopener noreferrer">Google 지도에서 길찾기 ↗</a>
    </div>
    <p v-else-if="data && !stops.length" class="small mb-0">관광지가 연결된 일정이 없어요. 해외 도시 중심만 표시합니다.</p>
    <ol v-if="centers.length" class="mb-0">
      <li v-for="(city, i) in centers" :key="i">
        <a :href="cityLink(city)" rel="noopener noreferrer" target="_blank">{{ city.name }} · 도시 지도 ↗</a>
      </li>
    </ol>
    <p v-if="data && !centers.length && !stops.length" class="small">표시할 해외 위치가 없어요.</p>
  </div>
</template>

<style scoped>
.city-map { width: 100%; min-width: 0; height: 300px; }
:deep(.stop-marker) {
  display: grid; place-items: center; width: 30px; height: 30px;
  background: #435c78; color: white; border: 2px solid white; border-radius: 50%; font-weight: 700;
}
</style>
