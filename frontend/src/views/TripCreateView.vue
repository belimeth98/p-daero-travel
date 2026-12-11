<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import { api, initializeCsrf } from '../api/client'
import { rows, serviceMessage } from '../api/viewHelpers'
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
  saving = ref(false)
const days = computed(() =>
  start.value && end.value
    ? Math.round((Date.parse(end.value) - Date.parse(start.value)) / 86400000) +
      1
    : 0,
)
const cityName = computed(
  () =>
    cities.value.find((c) => String(c.id) === String(city.value))?.name_ko ||
    '-',
)
let cityRequest = 0
async function loadCities() {
  const id = ++cityRequest
  city.value = ''
  cities.value = []
  try {
    const data = rows(
      (
        await api.get(`countries/${country.value}/cities/`, {
          params: { page_size: 100 },
        })
      ).data,
    )
    if (id === cityRequest) cities.value = data
  } catch (e) {
    if (id === cityRequest) error.value = serviceMessage(e)
  }
}
watch(country, loadCities)
onMounted(async () => {
  try {
    const [a, b] = await Promise.all([
      api.get('countries/', { params: { page_size: 100 } }),
      api.get('currencies/', { params: { page_size: 100 } }),
    ])
    countries.value = rows(a.data)
    currencies.value = rows(b.data)
    await loadCities()
  } catch (e) {
    error.value = serviceMessage(e)
  }
})
async function submit() {
  error.value = ''
  if (days.value < 1) {
    error.value = '도착일은 출발일보다 빠를 수 없어요.'
    return
  }
  saving.value = true
  try {
    await initializeCsrf()
    const { data } = await api.post('trips/', {
      title: title.value.trim(),
      start_date: start.value,
      duration_days: days.value,
      party_size: Number(party.value),
      base_currency_code: currency.value,
      budget: budget.value || null,
      city_ids: [Number(city.value)],
    })
    router.push(`/trips/${data.id}`)
  } catch (e) {
    error.value = serviceMessage(e)
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <section class="shell py-5">
    <header class="page-heading">
      <div>
        <h1>여행 만들기</h1>
        <p>새로운 여행을 계획해보세요!</p>
      </div>
    </header>
    <p v-if="error" class="notice-panel" role="alert">{{ error }}</p>
    <form @submit.prevent="submit">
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
          <div class="form-row">
            <label for="trip-country" class="field-title"
              ><span class="icon-tile"><AppIcon name="pin" /></span>여행 지역
              *</label
            >
            <div>
              <select
                id="trip-country"
                v-model="country"
                class="form-select mb-3"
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
                    cities.length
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
                required
                class="form-control"
              /><span>~</span
              ><input
                v-model="end"
                type="date"
                :min="start"
                required
                class="form-control"
                aria-label="도착일"
              />
            </div>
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
                max="100"
                required
                class="form-control"
              /><span>명</span
              ><button
                type="button"
                class="btn btn-outline-secondary"
                :disabled="party >= 100"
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
              <select id="trip-currency" v-model="currency" class="form-select">
                <option
                  v-for="item in currencies"
                  :key="item.code"
                  :value="item.code"
                >
                  {{ item.code }} ({{ item.name }})
                </option></select
              ><small class="d-flex gap-2 mt-3"
                ><AppIcon name="info" :size="18" />실제 지출 발생 후에는 기준
                통화 변경이 제한됩니다.</small
              >
            </div>
          </div>
          <div class="form-row">
            <label class="field-title" for="trip-memo"
              ><span class="icon-tile"><AppIcon name="note" /></span>여행
              메모</label
            ><textarea
              id="trip-memo"
              class="form-control"
              rows="3"
              disabled
              placeholder="메모 기능을 준비하고 있어요."
            ></textarea>
          </div>
        </div>
        <aside class="panel">
          <div class="summary-heading">
            <AppIcon name="calendar" :size="45" />
            <div>
              <h2>여행 정보 요약</h2>
              <p>입력한 정보로 여행이 생성됩니다.</p>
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
        <RouterLink to="/trips" class="btn btn-outline-secondary"
          >취소</RouterLink
        ><button class="btn btn-primary" :disabled="saving || !city">
          {{ saving ? '만드는 중…' : '여행 만들기' }}
        </button>
      </div>
    </form>
  </section>
</template>
