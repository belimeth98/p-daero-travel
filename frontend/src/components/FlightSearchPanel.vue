<script setup>
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { airportOptions, flightSearchUrl, koreanAirports, overseasCities } from '../api/flightSearch.js'
import { parseBooking, tripDay } from '../api/flightBooking.js'

const props = defineProps({
  trip: { type: Object, required: true },
  disabled: Boolean,
  booking: { type: String, default: '' },
})
const emit = defineEmits(['add', 'update:booking'])

const cities = computed(() => overseasCities(props.trip))
// The way out lands in the first city and the way back leaves from the last one.
const arrivals = computed(() => airportOptions(cities.value.slice(0, 1)))
const departures = computed(() => airportOptions(cities.value.slice(-1)))
const home = ref('ICN')
const arrival = ref(arrivals.value[0]?.[0] ?? '')
const departure = ref((departures.value.find(([code]) => code === arrival.value) ?? departures.value[0])?.[0] ?? '')

const legs = computed(() => [
  { label: '가는 편', date: props.trip.start_date, url: flightSearchUrl(home.value, arrival.value, props.trip.start_date) },
  { label: '오는 편', date: props.trip.end_date, url: flightSearchUrl(departure.value, home.value, props.trip.end_date) },
])
const roundTrip = computed(() => props.trip.start_date && arrival.value === departure.value
  ? flightSearchUrl(home.value, arrival.value, props.trip.start_date, props.trip.end_date) : '')
const manual = computed(() => [
  { label: '가는 편 입력', from: home.value, to: arrival.value, date: props.trip.start_date },
  { label: '오는 편 입력', from: departure.value, to: home.value, date: props.trip.end_date },
])
function add(leg) {
  emit('add', { ...leg, endDate: leg.endDate ?? leg.date })
}
const found = computed(() => parseBooking(props.booking, props.trip))
const outsideTrip = (leg) => props.trip.start_date && leg.date && !tripDay(props.trip, leg.date)
</script>

<template>
  <div class="d-grid gap-3">
    <div class="flight-fields">
      <label class="d-grid gap-1">한국 공항
        <select v-model="home" class="form-select">
          <option v-for="[code, name] in koreanAirports" :key="code" :value="code">{{ name }} ({{ code }})</option>
        </select>
      </label>
      <label class="d-grid gap-1">도착 공항
        <select v-model="arrival" class="form-select">
          <option v-for="[code, name] in arrivals" :key="code" :value="code">{{ name }}</option>
        </select>
      </label>
      <label class="d-grid gap-1">돌아올 때 출발 공항
        <select v-model="departure" class="form-select">
          <option v-for="[code, name] in departures" :key="code" :value="code">{{ name }}</option>
        </select>
      </label>
    </div>
    <div class="d-flex flex-wrap gap-2">
      <a v-for="leg in legs" :key="leg.label" :href="leg.url" target="_blank" rel="noopener noreferrer" class="btn btn-outline-secondary btn-sm">
        {{ leg.label }} 검색<template v-if="leg.date"> · {{ leg.date }}</template> ↗</a>
      <a v-if="roundTrip" :href="roundTrip" target="_blank" rel="noopener noreferrer" class="btn btn-outline-secondary btn-sm">왕복 검색 ↗</a>
    </div>
    <p class="small text-secondary mb-0">
      Google Flights가 새 탭에서 열려요. 시간표와 요금은 그곳에서 확인하고, 정한 항공편은 직접 입력해 주세요.
      <template v-if="!trip.start_date">여행 날짜가 없어 날짜는 검색 화면에서 골라야 해요.</template>
    </p>
    <template v-if="trip.departure_city_id">
      <div class="d-flex flex-wrap gap-2">
        <button v-for="leg in manual" :key="leg.label" type="button" class="btn btn-primary btn-sm" :disabled="disabled" @click="add(leg)">{{ leg.label }}</button>
      </div>
      <p class="small text-secondary mb-0">공항과 날짜를 채운 입력창이 열려요. 시각과 편명을 확인해 저장해 주세요.</p>

      <div class="booking d-grid gap-2">
        <label class="d-grid gap-1"><strong>이미 예매했다면 예약 내용 붙여넣기</strong>
          <textarea :value="booking" class="form-control" rows="5" placeholder="예) KE723 2027-01-05 ICN 09:00 → KIX 10:50"
            @input="emit('update:booking', $event.target.value)"></textarea>
        </label>
        <p class="small text-secondary mb-0">붙여넣은 내용은 이 브라우저에서만 읽고 전송하거나 저장하지 않아요. 예약번호·여권번호 같은 정보는 지우고 넣어도 돼요.</p>
        <ul v-if="found.length" class="list-unstyled d-grid gap-2 mb-0">
          <li v-for="(leg, index) in found" :key="index" class="d-flex flex-wrap align-items-center justify-content-between gap-2">
            <span>{{ leg.flightNumber || '편명 미확인' }} · {{ leg.from }} → {{ leg.to }} · {{ leg.date || '날짜 미확인' }}
              {{ leg.startTime || '시각 미확인' }}<template v-if="leg.endTime"> ~ {{ leg.endTime }}</template><template v-if="leg.endDate !== leg.date"> (도착 {{ leg.endDate }})</template>
              <small v-if="outsideTrip(leg)" class="d-block text-danger">여행 기간 밖의 날짜예요. 일차를 확인해 주세요.</small>
            </span>
            <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="disabled" @click="add(leg)">입력창에 채우기</button>
          </li>
        </ul>
        <p v-else-if="booking.trim()" class="small mb-0" role="status">한국과 해외를 잇는 항공편을 찾지 못했어요. 공항 코드(예: ICN, KIX)가 있는지 확인하거나 위 버튼으로 직접 입력해 주세요.</p>
      </div>
    </template>
    <!-- A flight entry needs a Korean city on one end, which is the trip's departure city. -->
    <p v-else class="small mb-0">
      항공편을 일정에 저장하려면 여행의 출발 도시가 필요해요.
      <RouterLink :to="{ name: 'trip-edit', params: { id: trip.id } }">여행 수정에서 출발 도시 정하기</RouterLink>
    </p>
  </div>
</template>

<style scoped>
.flight-fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));
  gap: 1rem;
}
.booking { border-top: 1px solid var(--line); padding-top: 1rem; }
</style>
