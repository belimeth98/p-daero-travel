<script setup>
import { onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import ApiNotice from './ApiNotice.vue'
import { getMyTravelProfile } from '../api/accounts.js'
import { api, initializeCsrf } from '../api/client'
import { rows, serviceMessage } from '../api/viewHelpers'
const loading = ref(false),
  saving = ref(false),
  ready = ref(false),
  error = ref(''),
  saved = ref('')
const currencies = ref([]),
  countries = ref([]),
  currency = ref('KRW'),
  country = ref(''),
  categories = ref([]),
  priority = ref('BALANCED')
const categoryLabels = {
  ATTRACTION: '관광지',
  CULTURE: '문화·전시',
  LEISURE: '레저·활동',
}
async function load() {
  loading.value = true
  error.value = ''
  ready.value = false
  try {
    const [a, b, c] = await Promise.all([
      getMyTravelProfile(),
      api.get('currencies/', { params: { page_size: 100 } }),
      api.get('countries/', { params: { page_size: 100 } }),
    ])
    currencies.value = rows(b.data)
    countries.value = rows(c.data)
    currency.value = a.data.base_currency_code
    country.value = a.data.departure_country_code || ''
    categories.value = a.data.preferred_categories || []
    priority.value = a.data.priority || 'BALANCED'
    ready.value = true
  } catch (e) {
    error.value = serviceMessage(e)
  } finally {
    loading.value = false
  }
}
async function save() {
  saving.value = true
  error.value = ''
  saved.value = ''
  try {
    await initializeCsrf()
    await api.patch('accounts/me/travel-profile/', {
      base_currency_code: currency.value,
      departure_country_code: country.value || null,
      preferred_categories: categories.value,
      priority: priority.value,
    })
    saved.value = '여행 설정을 저장했어요.'
  } catch (e) {
    error.value = serviceMessage(e)
  } finally {
    saving.value = false
  }
}
onMounted(load)
</script>
<template>
  <div id="travel-settings" class="travel-preferences profile-grid">
    <section class="panel">
      <h2><AppIcon name="settings" />여행 설정</h2>
      <ApiNotice :loading="loading" :error="error" @retry="load" />
      <p v-if="saved" role="status" class="notice-panel">{{ saved }}</p>
      <form class="preference-fields" @submit.prevent="save">
        <label
          >기본 통화<select
            v-model="currency"
            class="form-select"
            :disabled="!ready || saving"
          >
            <option
              v-for="item in currencies"
              :key="item.code"
              :value="item.code"
            >
              {{ item.code }} ({{ item.name }})
            </option>
          </select></label
        ><label
          >출발 국가<select
            v-model="country"
            class="form-select"
            :disabled="!ready || saving"
          >
            <option value="">선택하지 않음</option>
            <option
              v-for="item in countries"
              :key="item.code"
              :value="item.code"
            >
              {{ item.name_ko }}
            </option>
          </select></label
        >
        <fieldset :disabled="!ready || saving">
          <legend class="fs-6">선호하는 관광 유형</legend>
          <div class="preference-options">
            <label v-for="(label, code) in categoryLabels" :key="code"
              ><input
                v-model="categories"
                class="form-check-input"
                type="checkbox"
                :value="code"
              />{{ label }}</label
            >
          </div>
        </fieldset>
        <label
          >여행 우선순위<select
            v-model="priority"
            class="form-select"
            :disabled="!ready || saving"
          >
            <option value="BALANCED">균형 있게</option>
            <option value="TIME">시간</option>
            <option value="COST">비용</option>
            <option value="COMFORT">편안함</option>
          </select></label
        >
        <p class="small text-secondary m-0">
          기본 통화 변경은 이미 생성된 여행의 통화를 바꾸지 않습니다.
        </p>
        <button class="btn btn-primary" :disabled="!ready || saving">
          {{ saving ? '저장 중…' : '여행 설정 저장' }}
        </button>
      </form>
    </section>
    <div class="d-grid align-content-start gap-4">
      <section class="panel">
        <h2><AppIcon name="bell" />알림 설정</h2>
        <div
          v-for="label in ['여행 일정 알림', '커뮤니티 알림', '서비스 공지']"
          :key="label"
          class="setting-line"
        >
          <div>
            <strong>{{ label }}</strong>
            <p>알림 기능을 준비하고 있어요.</p>
          </div>
          <input
            type="checkbox"
            role="switch"
            class="form-check-input"
            :aria-label="label"
            disabled
          />
        </div>
      </section>
      <section class="panel">
        <h2><AppIcon name="settings" />서비스 설정</h2>
        <div class="setting-line">
          <div>
            <strong>지역 기반 서비스</strong>
            <p>현재 위치 사용 기능을 준비하고 있어요.</p>
          </div>
          <input
            type="checkbox"
            role="switch"
            class="form-check-input"
            aria-label="지역 기반 서비스"
            disabled
          />
        </div>
      </section>
    </div>
  </div>
</template>
