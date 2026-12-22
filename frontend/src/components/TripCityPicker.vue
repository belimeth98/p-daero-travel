<script setup>
import { computed, ref, useId, watch } from 'vue'
import CitySearchSelect from './CitySearchSelect.vue'
import BetaBadge from './BetaBadge.vue'
import { allRows } from '../api/viewHelpers.js'
import { tripError } from '../api/trips.js'

const props = defineProps({
  countries: { type: Array, required: true },
  label: { type: String, required: true },
  disabled: Boolean,
})
const city = defineModel({ type: Object, default: null })
const countryCode = defineModel('countryCode', { type: String, default: '' })
const country = ref(city.value?.country_code || (props.countries.some(({ code }) => code === 'KR') ? 'KR' : props.countries[0]?.code ?? ''))
const cities = ref([])
const loading = ref(false)
const error = ref('')
let request = 0
const inputId = useId()
const picker = ref(null)
// 저장돼 있던 도시가 현재 목록에 없어도 이름이 계속 보이게 한다.
const initial = city.value
const choices = computed(() => !initial || initial.country_code !== country.value
  || cities.value.some(({ id }) => id === initial.id) ? cities.value : [initial, ...cities.value])

async function load() {
  const id = ++request
  cities.value = []
  error.value = ''
  if (!country.value) return
  loading.value = true
  try {
    const data = await allRows(`countries/${country.value}/cities/`)
    if (id === request) cities.value = data
  } catch (e) {
    if (id === request) error.value = tripError(e)
  } finally {
    if (id === request) loading.value = false
  }
}

function chooseCity(value) {
  city.value = choices.value.find((item) => String(item.id) === value) || null
}

defineExpose({ validate: () => picker.value?.validate() ?? true })

watch(country, load, { immediate: true })
watch(country, (code) => { countryCode.value = code }, { immediate: true })
</script>

<template>
  <div class="d-grid gap-2">
    <p v-if="country && country !== 'KR'" class="small text-secondary mb-0">해외 도시<BetaBadge /> 일부 기능이 제한될 수 있어요.</p>
    <select v-model="country" class="form-select" :aria-label="`${label}의 국가`" :disabled="disabled"
      @change="city = null">
      <option v-if="!countries.length" value="">선택 가능한 국가 없음</option>
      <option v-for="item in countries" :key="item.code" :value="item.code">{{ item.name_ko }}</option>
    </select>
    <CitySearchSelect :id="inputId" ref="picker" :model-value="city?.id ?? ''" :cities="choices" :label="label"
      :loading="loading" :disabled="disabled || loading || !choices.length" all-label="" clear-on-type
      :placeholder="choices.length ? '도시명 검색' : '선택 가능한 도시 없음'" @update:model-value="chooseCity" />
    <div v-if="error" class="small" role="alert">
      {{ error }}
      <button class="btn btn-outline-secondary btn-sm ms-1" type="button" :disabled="disabled" @click="load">다시 시도</button>
    </div>
  </div>
</template>
