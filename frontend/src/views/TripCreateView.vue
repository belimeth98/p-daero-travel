<script setup>
import TripBreadcrumb from '../components/TripBreadcrumb.vue'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import TripCityPicker from '../components/TripCityPicker.vue'
import { getTravelProfile } from '../api/accounts.js'
import { api } from '../api/client'
import { tripPlaceEntry, tripError, tripLoginTarget, tripStatuses, writeTrip } from '../api/trips.js'
import { allRows } from '../api/viewHelpers'
import { useAuthStore } from '../stores/auth.js'
const route = useRoute()
const auth = useAuthStore()
const router = useRouter(),
  title = ref(''),
  city = ref(null),
  visits = ref([]),
  cityPicker = ref(null),
  departurePicker = ref(null),
  departure = ref(null),
  start = ref(''),
  end = ref(''),
  party = ref(1),
  budget = ref(''),
  currency = ref('')
const countries = ref([]),
  currencies = ref([]),
  error = ref(''),
  saving = ref(false),
  loading = ref(true),
  loadError = ref(''),
  loginRequired = ref(false),
  conflict = ref(false),
  trip = ref(null),
  status = ref('PLANNED')
const editing = computed(() => route.name === 'trip-edit')
const needsDates = computed(() => !editing.value || status.value !== 'DRAFT' || !!start.value || !!end.value)
const back = computed(() => editing.value
  ? { name: 'trip-detail', params: { id: route.params.id } }
  : { name: 'trips', query: tripPlaceEntry(route.query) })
const days = computed(() =>
  start.value && end.value
    ? Math.round((Date.parse(end.value) - Date.parse(start.value)) / 86400000) +
      1
    : 0,
)
const cityName = computed(
  () =>
    (editing.value && trip.value?.cities.map((visit) => visit.name_ko).join(' → ')) ||
    [...visits.value, city.value].filter(Boolean).map((visit) => visit.name_ko).join(' → ') ||
    '-',
)
function addVisit() {
  if (!city.value) return
  visits.value.push(city.value)
  city.value = null
}
function moveVisit(index, offset) {
  const [visit] = visits.value.splice(index, 1)
  visits.value.splice(index + offset, 0, visit)
}
let loadRequest = 0
async function load() {
  const request = ++loadRequest
  loading.value = true
  loadError.value = ''
  error.value = ''
  loginRequired.value = false
  conflict.value = false
  trip.value = null
  try {
    const [nextCountries, nextCurrencies, tripResult, profileResult] = await Promise.all([
      allRows('countries/'),
      allRows('currencies/'),
      editing.value ? api.get(`trips/${route.params.id}/`) : null,
      editing.value ? null : getTravelProfile(),
    ])
    if (request !== loadRequest) return
    countries.value = nextCountries
    currencies.value = nextCurrencies
    trip.value = tripResult?.data ?? null
    title.value = trip.value?.title ?? ''
    start.value = trip.value?.start_date ?? ''
    end.value = trip.value?.end_date ?? ''
    party.value = trip.value?.party_size ?? 1
    budget.value = trip.value?.budget ?? ''
    const profileCurrency = profileResult?.data.base_currency_code
    currency.value = trip.value?.base_currency_code
      ?? nextCurrencies.find(({ code }) => code === profileCurrency)?.code
      ?? nextCurrencies.find(({ code }) => code === 'KRW')?.code
      ?? ''
    status.value = trip.value?.status ?? 'PLANNED'
    const departureId = trip.value?.departure_city_id
    const existingCity = trip.value?.cities.find(({ city_id }) => city_id === departureId)
    departure.value = departureId ? { ...existingCity, id: departureId, name_ko: existingCity?.name_ko ?? '현재 출발 도시' } : null
    visits.value = []
    city.value = null
  } catch (e) {
    if (request === loadRequest) {
      loadError.value = tripError(e)
      if (e.response?.status === 401) {
        auth.account = null
        loginRequired.value = true
      }
    }
  } finally {
    if (request === loadRequest) loading.value = false
  }
}
watch(() => route.fullPath, load, { immediate: true })
async function submit() {
  if (saving.value || conflict.value || loginRequired.value) return
  if ([cityPicker.value, departurePicker.value].some(picker => picker?.validate() === false)) return
  if (!editing.value && !city.value && !visits.value.length) return
  error.value = ''
  if (needsDates.value && days.value < 1) {
    error.value = '도착일은 출발일보다 빠를 수 없어요.'
    return
  }
  saving.value = true
  try {
    const data = {
      title: title.value.trim(),
      start_date: start.value || null,
      duration_days: days.value || trip.value?.duration_days,
      party_size: Number(party.value),
      departure_city_id: departure.value?.id ?? null,
      base_currency_code: currency.value,
      budget: budget.value || null,
      status: status.value,
    }
    const previous = trip.value
    let result
    if (previous) {
      const changes = Object.fromEntries(Object.entries(data).filter(([key, value]) => value !== previous[key]))
      if (!Object.keys(changes).length) {
        await router.push(back.value)
        return
      }
      result = await writeTrip('patch', `trips/${previous.id}/`, { version: previous.plan_version, data: changes })
    } else {
      const cityIds = [...visits.value, city.value].filter(Boolean).map(({ id }) => id)
      result = await writeTrip('post', 'trips/', { data: { ...data, city_ids: cityIds } })
    }
    const entry = tripPlaceEntry(route.query)
    await router.push({ name: entry.place_entry === 'manual' ? 'trip-manual' : 'trip-detail', params: { id: result.data.id }, query: entry })
  } catch (e) {
    error.value = tripError(e)
    conflict.value = e.response?.status === 409
    if (e.response?.status === 401) {
      auth.account = null
      loginRequired.value = true
    }
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <section class="shell py-5">
    <TripBreadcrumb :trip-id="editing ? route.params.id : null" :current="editing ? '여행 수정' : '여행 만들기'" />
    <header class="page-heading">
      <div>
        <h1>{{ editing ? '여행 수정' : '여행 만들기' }}</h1>
      </div>
    </header>
    <p v-if="error" class="notice-panel" role="alert">{{ error }}</p>
    <RouterLink v-if="loginRequired" class="btn btn-primary mb-3" :to="tripLoginTarget(route)">로그인</RouterLink>
    <button v-if="conflict" type="button" class="btn btn-outline-secondary mb-3" @click="load">최신 정보 불러오기</button>
    <ApiNotice :loading="loading" :error="loadError" @retry="load" />
    <form v-if="!loading && !loadError" :aria-busy="saving" @submit.prevent="submit">
      <div class="form-summary-grid">
        <div class="panel">
          <div class="form-row">
            <label for="trip-title" class="field-title"
              ><span class="icon-tile"><AppIcon name="note" /></span>여행 제목
              *</label
            ><input
              id="trip-title"
              v-model="title"
              required
              maxlength="150"
              class="form-control"
              placeholder="나만의 여행 이름을 지어주세요"
            />
          </div>
          <div v-if="!editing" class="form-row">
            <span class="field-title"><span class="icon-tile"><AppIcon name="pin" /></span>여행 지역 *</span>
            <div>
              <TripCityPicker ref="cityPicker" v-model="city" :countries="countries" label="여행 도시" :disabled="saving" />
              <button type="button" class="btn btn-outline-secondary mt-2" :disabled="!city || saving" @click="addVisit">
                <AppIcon name="plus" :size="18" /> 방문 도시 추가
              </button>
              <ol v-if="visits.length" class="d-grid gap-2 mt-3 mb-0">
                <li v-for="(visit, index) in visits" :key="index">
                  {{ visit.name_ko }}
                  <button type="button" class="btn btn-outline-secondary btn-sm ms-2" :disabled="!index || saving"
                    :aria-label="`${index + 1}번 방문 도시를 앞으로`" @click="moveVisit(index, -1)">앞으로</button>
                  <button type="button" class="btn btn-outline-secondary btn-sm ms-1" :disabled="index === visits.length - 1 || saving"
                    :aria-label="`${index + 1}번 방문 도시를 뒤로`" @click="moveVisit(index, 1)">뒤로</button>
                  <button type="button" class="btn btn-outline-secondary btn-sm ms-1" :disabled="saving"
                    :aria-label="`${index + 1}번 방문 도시 제거`" @click="visits.splice(index, 1)">제거</button>
                </li>
              </ol>
            </div>
          </div>
          <div v-else class="form-row">
            <span class="field-title"><span class="icon-tile"><AppIcon name="pin" /></span>여행 지역</span>
            <p class="mb-0">{{ cityName }}</p>
          </div>
          <div class="form-row">
            <span class="field-title"><span class="icon-tile"><AppIcon name="plane" /></span>출발 도시 (선택)</span>
            <TripCityPicker ref="departurePicker" v-model="departure" :countries="countries" label="출발 도시" :disabled="saving" />
          </div>
          <div class="form-row">
            <label for="start-date" class="field-title"
              ><span class="icon-tile"><AppIcon name="calendar" /></span>여행
              기간 *</label
            >
            <div class="date-range">
              <input
                id="start-date"
                v-model="start"
                type="date"
                :required="needsDates"
                class="form-control"
                aria-label="출발일"
              /><span>~</span
              ><input
                v-model="end"
                type="date"
                :min="start"
                :required="needsDates"
                class="form-control"
                aria-label="도착일"
              />
            </div>
          </div>
          <div v-if="editing" class="form-row">
            <label for="trip-status" class="field-title"><span class="icon-tile"><AppIcon name="calendar" /></span>여행 상태</label>
            <select id="trip-status" v-model="status" class="form-select">
              <option v-for="(label, code) in tripStatuses" :key="code" :value="code">{{ label }}</option>
            </select>
          </div>
          <div class="form-row">
            <label for="party-size" class="field-title"
              ><span class="icon-tile"><AppIcon name="users" /></span>여행 인원
              *</label
            >
            <div class="number-stepper">
              <button
                type="button"
                class="btn btn-outline-secondary"
                :disabled="party <= 1"
                @click="party--"
              >
                −</button
              ><input
                id="party-size"
                v-model="party"
                type="number"
                min="1"
                max="2147483647"
                required
                class="form-control"
              /><span>명</span
              ><button
                type="button"
                class="btn btn-outline-secondary"
                :disabled="party >= 2147483647"
                @click="party++"
              >
                +
              </button>
            </div>
          </div>
          <div class="form-row">
            <label for="trip-budget" class="field-title"
              ><span class="icon-tile"><AppIcon name="wallet" /></span>예산
              (선택)</label
            >
            <div>
              <input
                id="trip-budget"
                v-model="budget"
                type="text"
                inputmode="decimal"
                pattern="[0-9]+([.][0-9]{1,4})?"
                maxlength="23"
                class="form-control"
                placeholder="예산을 입력해주세요"
              />
              <div v-if="currency === 'KRW'" class="budget-options">
                <button
                  v-for="value in ['500000', '1000000', '2000000']"
                  :key="value"
                  type="button"
                  @click="budget = value"
                >
                  {{ Number(value) / 10000 }}만원
                </button>
              </div>
            </div>
          </div>
          <div class="form-row">
            <label for="trip-currency" class="field-title"
              ><span class="icon-tile"><AppIcon name="coins" /></span>여행 통화
              *</label
            >
            <div>
              <select id="trip-currency" v-model="currency" class="form-select" required>
                <option disabled value="">통화를 선택해 주세요</option>
                <option v-if="trip && !currencies.some(({ code }) => code === trip.base_currency_code)" :value="trip.base_currency_code">{{ trip.base_currency_code }}</option>
                <option
                  v-for="item in currencies"
                  :key="item.code"
                  :value="item.code"
                >
                  {{ item.code }} ({{ item.name }})
                </option>
              </select>
            </div>
          </div>
        </div>
        <aside class="panel">
          <div class="summary-heading">
            <AppIcon name="calendar" :size="45" />
            <div>
              <h2>여행 정보 요약</h2>
              <p>{{ editing ? '입력한 정보로 여행을 수정해요.' : '입력한 정보로 여행을 만들어요.' }}</p>
            </div>
          </div>
          <dl class="summary-rows">
            <dt><AppIcon name="pin" />여행 지역</dt>
            <dd>{{ cityName }}</dd>
            <dt><AppIcon name="calendar" />여행 기간</dt>
            <dd>{{ days > 0 ? `${days}일` : '-' }}</dd>
            <dt><AppIcon name="users" />여행 인원</dt>
            <dd>{{ party }}명</dd>
            <dt><AppIcon name="wallet" />예산</dt>
            <dd>{{ budget ? `${budget} ${currency}` : '미설정' }}</dd>
            <dt><AppIcon name="coins" />통화</dt>
            <dd>{{ currency || '—' }}</dd>
          </dl>
          <div class="summary-note">
            <AppIcon name="info" />
            <p class="m-0">
              여행 생성 후에는 내 여행에서 일정, 교통, 관광지 등을 추가로 계획할
              수 있어요.
            </p>
          </div>
        </aside>
      </div>
      <div class="form-footer">
        <RouterLink :to="back" class="btn btn-outline-secondary"
          >취소</RouterLink
        ><button class="btn btn-primary" :disabled="saving || conflict || loginRequired || (!editing && !city && !visits.length)">
          {{ saving ? '저장 중…' : editing ? '변경 사항 저장' : '여행 만들기' }}
        </button>
      </div>
    </form>
  </section>
</template>
