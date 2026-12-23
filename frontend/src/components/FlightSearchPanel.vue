<script setup>
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { airportOptions, flightSearchUrl, koreanAirports, overseasCities } from '../api/flightSearch.js'

const props = defineProps({
  trip: { type: Object, required: true },
  disabled: Boolean,
})
const emit = defineEmits(['add'])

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
    <button v-if="trip.departure_city_id" type="button" class="btn btn-primary btn-sm justify-self-start" :disabled="disabled" @click="emit('add')">확인한 항공편 입력하기</button>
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
.justify-self-start { justify-self: start; }
</style>
