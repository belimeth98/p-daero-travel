<script setup>
import { ref, watch } from 'vue'
import { allRows } from '../api/viewHelpers.js'
import { tripError } from '../api/trips.js'

const props = defineProps({
  countries: { type: Array, required: true },
  label: { type: String, required: true },
  disabled: Boolean,
})
const city = defineModel({ type: Object, default: null })
const country = ref(city.value?.country_code || (props.countries.some(({ code }) => code === 'KR') ? 'KR' : props.countries[0]?.code ?? ''))
const cities = ref([])
const loading = ref(false)
const error = ref('')
let request = 0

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

function chooseCity(event) {
  const id = Number(event.target.value)
  city.value = cities.value.find((item) => item.id === id) || null
}

watch(country, load, { immediate: true })
</script>

<template>
  <div class="d-grid gap-2">
    <select v-model="country" class="form-select" :aria-label="`${label}의 국가`" :disabled="disabled"
      @change="city = null">
      <option v-if="!countries.length" value="">선택 가능한 국가 없음</option>
      <option v-for="item in countries" :key="item.code" :value="item.code">{{ item.name_ko }}</option>
    </select>
    <select class="form-select" :aria-label="label" :value="city?.id ?? ''"
      :disabled="disabled || loading" @change="chooseCity">
      <option value="">{{ loading ? '도시를 불러오는 중…' : cities.length ? '도시 선택' : '선택 가능한 도시 없음' }}</option>
      <option v-if="city && !cities.some(({ id }) => id === city.id)" :value="city.id">{{ city.name_ko }}</option>
      <option v-for="item in cities" :key="item.id" :value="item.id">{{ item.name_ko }}</option>
    </select>
    <div v-if="error" class="small" role="alert">
      {{ error }}
      <button class="btn btn-outline-secondary btn-sm ms-1" type="button" :disabled="disabled" @click="load">다시 시도</button>
    </div>
  </div>
</template>
