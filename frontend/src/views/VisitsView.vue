<script setup>
import TripBreadcrumb from '../components/TripBreadcrumb.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import ApiNotice from '../components/ApiNotice.vue'
import { api } from '../api/client'
import { allRows } from '../api/viewHelpers'
import { tripError, writeTrip } from '../api/trips'

const route = useRoute()
const root = computed(() => 'trips/' + route.params.id + '/')
const trip = ref(null), records = ref([]), plans = ref([]), cities = ref([])
const loading = ref(false), saving = ref(false), error = ref(''), issue = ref('')
const form = reactive({}), editing = ref(null)
const optionsFound = ref([]), searchMessage = ref('')
let searchToken = 0
function clearMatches() {
  searchToken++
  optionsFound.value = []
  searchMessage.value = ''
}
function choosePlace(place) {
  clearMatches()
  form.destination_id = place?.id ?? null
  if (place) form.place_label = place.name
}
async function searchPlaces() {
  clearMatches()
  const token = searchToken
  searchMessage.value = '검색 중…'
  try {
    const { data } = await api.get('destinations/', {
      params: { city_id: form.city_id, search: form.place_label, page_size: 8 },
    })
    if (token !== searchToken) return
    optionsFound.value = data.results
    searchMessage.value = data.count ? '연결할 관광지를 선택하세요.' : '검색 결과가 없어요. 직접 입력한 이름으로 저장할 수 있어요.'
  } catch (e) {
    if (token === searchToken) searchMessage.value = tripError(e)
  }
}
const city = computed(() => cities.value.find(c => c.city_id === form.city_id))
const plan = computed(() => plans.value.find(p => p.id === form.itinerary_id))
const options = computed(() => [...new Map(cities.value.map(c => [c.city_id, c])).values()])
let serial = 0

function localTime(item) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: item.timezone, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(item.visited_at))
  const d = Object.fromEntries(parts.map(p => [p.type, p.value]))
  return d.year + '-' + d.month + '-' + d.day + 'T' + d.hour + ':' + d.minute + ':' + d.second
}
function reset(row = null) {
  clearMatches()
  editing.value = row
  issue.value = ''
  Object.assign(form, {
    city_id: row?.city_id ?? options.value[0]?.city_id ?? '',
    place_label: row?.place_label || '', visited_at: row ? localTime(row) : '',
    note: row?.note || '', itinerary_id: row?.itinerary_id || null, destination_id: row?.destination_id || null,
  })
}
function choosePlan() {
  clearMatches()
  form.destination_id = plan.value?.destination_id || null
  if (!plan.value) return
  form.city_id = plan.value.city_id
  form.place_label = plan.value.title
}
async function load() {
  const id = ++serial
  loading.value = true
  error.value = ''
  trip.value = null
  try {
    const [res, items, visits] = await Promise.all([
      api.get(root.value), allRows(root.value + 'itineraries/'), allRows(root.value + 'visits/'),
    ])
    if (id !== serial) return
    trip.value = res.data
    records.value = visits
    plans.value = items.filter(item => item.kind !== 'FLIGHT')
    cities.value = [...res.data.cities]
    for (const row of visits) {
      if (!cities.value.some(c => c.city_id === row.city_id))
        cities.value.push({ city_id: row.city_id, name_ko: row.city_name, timezone: row.timezone })
    }
    reset()
  } catch (e) {
    if (id === serial) error.value = tripError(e)
  } finally {
    if (id === serial) loading.value = false
  }
}
async function submit(remove = null) {
  if (saving.value || (remove && !window.confirm('방문 기록을 삭제할까요?'))) return
  const id = remove?.id || editing.value?.id
  const path = root.value
  const data = { ...form, timezone: city.value?.timezone }
  if (editing.value && data.visited_at === localTime(editing.value) && data.city_id === editing.value.city_id) {
    data.visited_at = editing.value.visited_at
    data.timezone = editing.value.timezone
  }
  saving.value = true
  issue.value = ''
  try {
    await writeTrip(remove ? 'delete' : id ? 'patch' : 'post', path + 'visits/' + (id ? id + '/' : ''), { data })
    if (path === root.value) await load()
  } catch (e) {
    if (path === root.value) issue.value = tripError(e)
  } finally {
    saving.value = false
  }
}
watch(root, load, { immediate: true })
</script>

<template>
  <section class="shell py-5">
    <TripBreadcrumb :trip-id="route.params.id" current="방문 기록" />
    <header class="page-heading">
      <div><h1>방문 기록</h1><p>{{ trip?.title }} · 실제로 다녀온 장소를 기록해 보세요.</p></div>
      <nav class="d-flex gap-2">
        <RouterLink class="btn btn-outline-secondary" :to="'/' + root">여행 일정</RouterLink>
        <RouterLink class="btn btn-outline-secondary" :to="'/' + root + 'expenses'">예산·지출</RouterLink>
      </nav>
    </header>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <div v-if="trip" class="row g-4">
      <div class="col-lg-5">
        <form class="panel d-grid gap-3" @submit.prevent="submit()">
          <h2 class="h4">{{ editing ? '기록 수정' : '방문 추가' }}</h2>
          <label>관련 일정 (선택)
            <select v-model="form.itinerary_id" class="form-select mt-2" @change="choosePlan">
              <option :value="null">일정 없이 기록</option>
              <option v-for="p in plans" :key="p.id" :value="p.id">{{ p.day_index }}일차 · {{ p.title }}</option>
            </select>
          </label>
          <label>방문 도시
            <select v-model="form.city_id" required class="form-select mt-2" @change="choosePlace(null)">
              <option v-for="c in options" :key="c.city_id" :value="c.city_id">{{ c.name_ko }}</option>
            </select>
          </label>
          <div>
            <label for="visit-place">장소명</label>
            <div class="input-group mt-2">
              <input id="visit-place" v-model.trim="form.place_label" maxlength="200" class="form-control" required
                @input="choosePlace(null)" @keydown.enter.prevent="searchPlaces" />
              <button type="button" class="btn btn-outline-secondary" :disabled="!city" @click="searchPlaces">관광지 찾기</button>
            </div>
            <p v-if="form.destination_id" class="small mt-2 mb-0">관광지 연결됨 · 맞춤 추천에 반영돼요.
              <button type="button" class="btn btn-sm btn-link" @click="choosePlace(null)">연결 해제</button>
            </p>
            <small v-else>관광지를 연결하면 맞춤 추천에 반영돼요.</small>
            <p v-if="searchMessage" role="status" class="small mt-2">{{ searchMessage }}</p>
            <button v-for="place in optionsFound" :key="place.id" type="button"
              class="btn btn-sm btn-outline-secondary me-2 mb-2" @click="choosePlace(place)">{{ place.name }}</button>
          </div>
          <label>현지 방문 시각 · {{ city?.timezone }}
            <input v-model="form.visited_at" type="datetime-local" step="1" required class="form-control mt-2" />
          </label>
          <label>나만의 메모<textarea v-model="form.note" maxlength="5000" class="form-control mt-2" rows="3"></textarea></label>
          <p v-if="issue" class="notice-panel" role="alert">{{ issue }}</p>
          <button class="btn btn-primary" :disabled="saving || !city">{{ saving ? '저장 중…' : '기록 저장' }}</button>
          <button v-if="editing" type="button" class="btn btn-outline-secondary" @click="reset()">취소</button>
        </form>
      </div>
      <div class="col-lg-7">
        <section class="panel">
          <h2 class="h4">다녀온 장소 {{ records.length }}곳</h2>
          <p v-if="!records.length" class="text-secondary mt-4">첫 방문 기록을 남겨 보세요. 계획한 일정은 그대로 유지됩니다.</p>
          <article v-for="row in records" :key="row.id" class="border-top py-3 text-break">
            <small>{{ row.city_name }} · {{ localTime(row).replace('T',' ') }} ({{ row.timezone }})</small>
            <h3 class="h5 mt-2">{{ row.place_label }}</h3>
            <p v-if="row.note" class="text-break">{{ row.note }}</p>
            <button class="btn btn-outline-secondary btn-sm me-2" :disabled="saving" @click="reset(row)">수정</button>
            <button class="btn btn-outline-danger btn-sm" :disabled="saving" @click="submit(row)">삭제</button>
          </article>
        </section>
      </div>
    </div>
  </section>
</template>
