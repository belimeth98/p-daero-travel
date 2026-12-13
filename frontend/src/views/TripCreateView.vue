<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { api } from '../api/client'
import { tripError, tripStatuses, writeTrip } from '../api/trips.js'
import { allRows } from '../api/viewHelpers'
import { useAuthStore } from '../stores/auth.js'
const route = useRoute()
const auth = useAuthStore()
const router = useRouter(),
  title = ref(''),
  country = ref('KR'),
  city = ref(''),
  start = ref(''),
  end = ref(''),
  party = ref(1),
  budget = ref(''),
  currency = ref('KRW')
const countries = ref([]),
  cities = ref([]),
  currencies = ref([]),
  error = ref(''),
  saving = ref(false),
  loading = ref(true),
  loadError = ref(''),
  loginRequired = ref(false),
  conflict = ref(false),
  trip = ref(null),
  status = ref('PLANNED'),
  citiesLoading = ref(false)
const editing = computed(() => route.name === 'trip-edit')
const needsDates = computed(() => !editing.value || status.value !== 'DRAFT' || !!start.value || !!end.value)
const back = computed(() => editing.value
  ? { name: 'trip-detail', params: { id: route.params.id } }
  : { name: 'trips' })
const days = computed(() =>
  start.value && end.value
    ? Math.round((Date.parse(end.value) - Date.parse(start.value)) / 86400000) +
      1
    : 0,
)
const cityName = computed(
  () =>
    (editing.value && trip.value?.cities.map((visit) => visit.name_ko).join(' → ')) ||
    cities.value.find((c) => String(c.id) === String(city.value))?.name_ko ||
    '-',
)
let cityRequest = 0
async function loadCities() {
  const id = ++cityRequest
  city.value = ''
  cities.value = []
  error.value = ''
  citiesLoading.value = true
  try {
    const data = await allRows(`countries/${country.value}/cities/`)
    if (id === cityRequest) cities.value = data
  } catch (e) {
    if (id === cityRequest) error.value = tripError(e)
  } finally {
    if (id === cityRequest) citiesLoading.value = false
  }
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
    const [nextCountries, nextCurrencies, result] = await Promise.all([
      editing.value ? [] : allRows('countries/'),
      allRows('currencies/'),
      editing.value ? api.get(`trips/${route.params.id}/`) : null,
    ])
    if (request !== loadRequest) return
    countries.value = nextCountries
    currencies.value = nextCurrencies
    trip.value = result?.data ?? null
    title.value = trip.value?.title ?? ''
    start.value = trip.value?.start_date ?? ''
    end.value = trip.value?.end_date ?? ''
    party.value = trip.value?.party_size ?? 1
    budget.value = trip.value?.budget ?? ''
    currency.value = trip.value?.base_currency_code ?? 'KRW'
    status.value = trip.value?.status ?? 'PLANNED'
    if (!editing.value && nextCountries.length) {
      if (!nextCountries.some(({ code }) => code === country.value)) country.value = nextCountries[0].code
      await loadCities()
    }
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
      result = await writeTrip('post', 'trips/', { data: { ...data, city_ids: [Number(city.value)] } })
    }
    await router.push({ name: 'trip-detail', params: { id: result.data.id } })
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
    <header class="page-heading">
      <div>
        <h1>{{ editing ? '여행 수정' : '여행 만들기' }}</h1>
      </div>
    </header>
    <p v-if="error" class="notice-panel" role="alert">{{ error }}</p>
    <RouterLink v-if="loginRequired" class="btn btn-primary mb-3" :to="{ name: 'login', query: { next: route.path } }">로그인</RouterLink>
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
            <label for="trip-country" class="field-title"
              ><span class="icon-tile"><AppIcon name="pin" /></span>여행 지역
              *</label
            >
            <div>
              <select
                id="trip-country"
                v-model="country"
                class="form-select mb-3"
                @change="loadCities"
              >
                <option
                  v-for="item in countries"
                  :key="item.code"
                  :value="item.code"
                >
                  {{ item.name_ko }}
                </option></select
              ><select
                v-model="city"
                required
                class="form-select"
                aria-label="여행 도시"
                :disabled="!cities.length"
              >
                <option value="">
                  {{
                    citiesLoading ? '도시를 불러오는 중이에요' : cities.length
                      ? '도시를 선택해 주세요'
                      : '선택 가능한 도시가 없어요'
                  }}
                </option>
                <option v-for="item in cities" :key="item.id" :value="item.id">
                  {{ item.name_ko }}
                </option>
              </select>
            </div>
          </div>
          <div v-else class="form-row">
            <span class="field-title"><span class="icon-tile"><AppIcon name="pin" /></span>여행 지역</span>
            <p class="mb-0">{{ cityName }}</p>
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
            <dd>{{ currency }}</dd>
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
        ><button class="btn btn-primary" :disabled="saving || conflict || loginRequired || (!editing && (!city || citiesLoading))">
          {{ saving ? '저장 중…' : editing ? '변경 사항 저장' : '여행 만들기' }}
        </button>
      </div>
    </form>
  </section>
</template>
