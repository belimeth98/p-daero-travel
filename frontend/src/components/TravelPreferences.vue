<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import ApiNotice from './ApiNotice.vue'
import { getTravelProfile, updateTravelProfile } from '../api/accounts.js'
import { allRows, decimalUnits, serviceMessage } from '../api/viewHelpers.js'

const emit = defineEmits(['session-expired'])
const loading = ref(true)
const saving = ref(false)
const loadError = ref('')
const saveError = ref('')
const saved = ref('')
const fieldErrors = ref({})
const currencies = ref([])
const countries = ref([])
const profile = ref(null)
const draft = reactive({})

const fields = [
  { name: 'base_currency_code', label: '기본 통화' },
  { name: 'departure_country_code', label: '출발 국가' },
  { name: 'priority', label: '여행 우선순위' },
  { name: 'default_budget', label: '기본 예산', decimal: true, optional: true },
  { name: 'fuel_efficiency_km_per_l', label: '연비 (km/L)', decimal: true },
  { name: 'fuel_type', label: '유종' },
]
const groups = [
  {
    name: 'preferred_categories',
    label: '선호하는 관광 유형',
    options: { ATTRACTION: '관광지', CULTURE: '문화·전시', LEISURE: '레저·활동', FOOD: '음식점·먹거리' },
  },
  {
    name: 'preferred_modes',
    label: '선호하는 교통수단',
    options: {
      WALK: '도보', CAR: '자동차', RAIL: '철도', BUS: '버스', SUBWAY: '지하철',
      TRAM: '트램', TRANSIT: '대중교통', TAXI: '택시', FLIGHT: '항공', OTHER: '기타',
    },
  },
]
const editable = [...fields, ...groups]
const selectOptions = computed(() => ({
  base_currency_code: Object.fromEntries(currencies.value.map(({ code, name }) => [code, `${code} (${name})`])),
  departure_country_code: Object.fromEntries(countries.value.map(({ code, name_ko }) => [code, name_ko])),
  priority: { BALANCED: '균형 있게', TIME: '시간', COST: '비용', COMFORT: '편안함' },
  fuel_type: { GASOLINE: '휘발유', PREMIUM_GASOLINE: '고급 휘발유', DIESEL: '경유', LPG: 'LPG' },
}))

const changes = computed(() => {
  if (!profile.value) return {}

  const patch = {}
  for (const { name, decimal } of editable) {
    const current = draft[name]
    const previous = profile.value[name]
    if (Array.isArray(current)) {
      if (current.length !== previous.length || current.some((code) => !previous.includes(code))) {
        patch[name] = current
      }
      continue
    }

    const value = !current && (name === 'departure_country_code' || name === 'default_budget') ? null : current
    if (value === previous) continue
    const units = decimal ? decimalUnits(value) : null
    if (units !== null && units === decimalUnits(previous)) continue
    patch[name] = value
  }
  return patch
})
const hasChanges = computed(() => Object.keys(changes.value).length > 0)

function resetDraft() {
  for (const { name } of editable) {
    const value = profile.value[name]
    draft[name] = Array.isArray(value) ? [...value] : value ?? ''
  }
  fieldErrors.value = {}
  saveError.value = ''
  saved.value = ''
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const [{ data }, currencyList, countryList] = await Promise.all([
      getTravelProfile(),
      allRows('currencies/'),
      allRows('countries/'),
    ])
    currencies.value = currencyList
    countries.value = countryList
    profile.value = data
    resetDraft()
  } catch (error) {
    if (error.response?.status === 401) emit('session-expired')
    else loadError.value = serviceMessage(error)
  } finally {
    loading.value = false
  }
}

async function save() {
  if (saving.value || !hasChanges.value) return

  saving.value = true
  fieldErrors.value = {}
  saveError.value = ''
  saved.value = ''
  try {
    const { data } = await updateTravelProfile(changes.value)
    profile.value = data
    resetDraft()
    saved.value = '여행 설정을 저장했어요.'
  } catch (error) {
    if (error.response?.status === 401) {
      emit('session-expired')
      return
    }
    const fields = error.response?.data?.error?.fields ?? {}
    fieldErrors.value = Object.fromEntries(Object.entries(fields).map(([name, messages]) => [
      name, Array.isArray(messages) ? messages[0] : Object.values(messages).flat()[0],
    ]))
    saveError.value = serviceMessage(error)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
<template>
  <div class="travel-preferences profile-grid">
    <section id="travel-settings" class="panel travel-settings" aria-labelledby="travel-settings-title">
      <h2 id="travel-settings-title"><AppIcon name="settings" />여행 설정</h2>
      <ApiNotice :loading="loading" :error="loadError" @retry="load" />
      <form v-if="profile" :aria-busy="saving" @submit.prevent="save">
        <fieldset class="preference-fields" :disabled="saving">
          <div v-for="field in fields" :key="field.name" class="preference-row">
            <label :for="`travel-${field.name}`">{{ field.label }}</label>
            <div>
              <input
                v-if="field.decimal"
                :id="`travel-${field.name}`"
                v-model.trim="draft[field.name]"
                class="form-control"
                :class="{ 'is-invalid': fieldErrors[field.name] }"
                type="text"
                inputmode="decimal"
                :required="!field.optional"
                :placeholder="field.optional ? '선택 입력' : undefined"
                :aria-invalid="fieldErrors[field.name] ? 'true' : undefined"
                :aria-describedby="fieldErrors[field.name] ? `travel-${field.name}-error` : undefined"
              />
              <select
                v-else
                :id="`travel-${field.name}`"
                v-model="draft[field.name]"
                class="form-select"
                :class="{ 'is-invalid': fieldErrors[field.name] }"
                :aria-invalid="fieldErrors[field.name] ? 'true' : undefined"
                :aria-describedby="fieldErrors[field.name] ? `travel-${field.name}-error` : undefined"
              >
                <option v-if="field.name === 'departure_country_code'" value="">선택하지 않음</option>
                <option
                  v-if="draft[field.name] && !Object.hasOwn(selectOptions[field.name], draft[field.name])"
                  :value="draft[field.name]"
                  disabled
                >{{ draft[field.name] }} (선택 불가)</option>
                <option v-for="(label, code) in selectOptions[field.name]" :key="code" :value="code">
                  {{ label }}
                </option>
              </select>
              <p v-if="fieldErrors[field.name]" :id="`travel-${field.name}-error`" class="invalid-feedback mb-0">
                {{ fieldErrors[field.name] }}
              </p>
            </div>
          </div>
          <fieldset v-for="group in groups" :key="group.name">
            <legend class="fs-6 fw-semibold">{{ group.label }}</legend>
            <div class="preference-options">
              <label v-for="(label, code) in group.options" :key="code">
                <input v-model="draft[group.name]" class="form-check-input" type="checkbox" :value="code" />
                {{ label }}
              </label>
            </div>
            <p v-if="fieldErrors[group.name]" class="text-danger small mt-1 mb-0">{{ fieldErrors[group.name] }}</p>
          </fieldset>
        </fieldset>

        <p v-if="saveError" class="alert alert-danger mt-3 mb-0" role="alert">{{ saveError }}</p>
        <p v-if="saved" class="travel-feedback" role="status">{{ saved }}</p>
        <div class="travel-actions">
          <button class="btn btn-guide-outline" type="button" :disabled="!hasChanges || saving" @click="resetDraft">취소</button>
          <button class="btn btn-guide-primary" type="submit" :disabled="!hasChanges || saving">
            {{ saving ? '저장 중…' : '여행 설정 저장' }}
          </button>
        </div>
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

<style scoped>
.travel-settings {
  min-width: 0;
  scroll-margin-block-start: 1rem;
}

.preference-row {
  display: grid;
  grid-template-columns: 7rem minmax(0, 1fr);
  align-items: baseline;
  gap: .75rem;
}

.preference-row > label { font-weight: 600; }

.travel-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: .875rem;
  margin-top: 1.25rem;
}

.travel-feedback {
  margin: 1rem 0 0;
  padding: .75rem 1rem;
  border-radius: .5rem;
  background: var(--pdaero-accent);
}

@media (max-width: 479.98px) {
  .preference-row { grid-template-columns: minmax(0, 1fr); gap: .375rem; }
}
</style>
