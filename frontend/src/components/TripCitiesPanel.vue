<script setup>
import { computed, ref } from 'vue'
import { tripError, writeTrip } from '../api/trips.js'
import { allRows } from '../api/viewHelpers.js'
import ApiNotice from './ApiNotice.vue'
import TripCityPicker from './TripCityPicker.vue'

const props = defineProps({
  trip: { type: Object, required: true },
  disabled: Boolean,
})
const emit = defineEmits(['updated', 'session-expired', 'reload'])
const busy = defineModel('busy', { type: Boolean, default: false })
const countries = ref([])
const editing = ref(null)
const city = ref(null)
const order = ref(1)
const removing = ref(null)
const loading = ref(false)
const loadError = ref('')
const error = ref('')
const conflict = ref(false)
const repeatedOrder = computed(() => props.trip.cities.some(
  (visit) => visit.id !== editing.value?.id && visit.visit_order === Number(order.value),
))

async function loadCountries() {
  if (countries.value.length || loading.value) return
  loading.value = true
  loadError.value = ''
  try {
    countries.value = await allRows('countries/')
  } catch (e) {
    loadError.value = tripError(e)
  } finally {
    loading.value = false
  }
}

function edit(visit = {}) {
  removing.value = null
  error.value = ''
  editing.value = visit
  city.value = visit.id ? { ...visit, id: visit.city_id } : null
  order.value = visit.visit_order ?? (props.trip.cities.at(-1)?.visit_order ?? 0) + 1
  loadCountries()
}

function startRemoval(visit) {
  editing.value = null
  error.value = ''
  removing.value = visit
}

async function save(method, visitId, data) {
  if (busy.value || conflict.value || props.disabled) return
  const version = props.trip.plan_version
  const url = `trips/${props.trip.id}/cities/${visitId ? `${visitId}/` : ''}`
  busy.value = true
  error.value = ''
  try {
    const response = await writeTrip(method, url, { version, data })
    emit('updated', method === 'delete'
      ? { removed: visitId, version: version + 1 }
      : { visit: response.data, version: response.data.plan_version })
    editing.value = null
    removing.value = null
  } catch (e) {
    error.value = tripError(e)
    conflict.value = e.response?.status === 409
    if (e.response?.status === 401) emit('session-expired')
  } finally {
    busy.value = false
  }
}

function submit() {
  if (!city.value || repeatedOrder.value || !editing.value) return
  const data = {}
  if (city.value.id !== editing.value.city_id) data.city_id = city.value.id
  if (Number(order.value) !== editing.value.visit_order) data.visit_order = Number(order.value)
  if (!Object.keys(data).length) {
    editing.value = null
    return
  }
  save(editing.value.id ? 'patch' : 'post', editing.value.id, data)
}
</script>

<template>
  <details class="panel mb-4">
    <summary class="fw-semibold">방문 도시 관리 · {{ trip.cities.length }}곳</summary>
    <ol class="list-unstyled d-grid gap-2 mt-3 mb-3">
      <li v-for="visit in trip.cities" :key="visit.id" class="d-flex align-items-center flex-wrap gap-2">
        <span class="me-auto">
          {{ visit.visit_order }}. {{ visit.name_ko }} <small class="text-secondary">({{ visit.timezone }})</small>
        </span>
        <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="busy || disabled || conflict"
          :aria-label="`${visit.visit_order}번 ${visit.name_ko} 수정`" @click="edit(visit)">수정</button>
        <button type="button" class="btn btn-outline-danger btn-sm" :disabled="busy || disabled || conflict || trip.cities.length < 2"
          :aria-label="`${visit.visit_order}번 ${visit.name_ko} 삭제`" @click="startRemoval(visit)">삭제</button>
      </li>
    </ol>
    <button v-if="!editing && !removing" type="button" class="btn btn-outline-secondary btn-sm"
      :disabled="busy || disabled || conflict" @click="edit()">방문 도시 추가</button>
    <form v-if="editing" class="d-grid gap-2" :aria-busy="busy" @submit.prevent="submit">
      <ApiNotice v-if="loading || loadError" :loading="loading" :error="loadError" @retry="loadCountries" />
      <TripCityPicker v-if="!loading && !loadError" :key="editing.id || 'new'" v-model="city" :countries="countries"
        label="방문 도시" :disabled="busy || disabled || conflict" />
      <label class="form-label mb-0" for="visit-order">방문 순서</label>
      <input id="visit-order" v-model="order" class="form-control" type="number" min="1" max="2147483647"
        required :disabled="busy || disabled || conflict" />
      <p v-if="repeatedOrder" class="small text-danger mb-0">이미 사용 중인 순서예요.</p>
      <div class="d-flex gap-2 flex-wrap">
        <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="busy" @click="editing = null">취소</button>
        <button class="btn btn-primary btn-sm" :disabled="!city || busy || disabled || conflict || repeatedOrder || loading || !!loadError">도시 저장</button>
      </div>
    </form>
    <div v-if="removing" class="mt-2">
      <p>{{ removing.name_ko }}을(를) 방문 도시에서 삭제할까요? 연결된 일정이 있으면 먼저 변경해야 해요.</p>
      <div class="d-flex gap-2 flex-wrap">
        <button type="button" class="btn btn-outline-secondary btn-sm" :disabled="busy" @click="removing = null">취소</button>
        <button type="button" class="btn btn-danger btn-sm" :disabled="busy || disabled || conflict"
          @click="save('delete', removing.id)">방문 도시 삭제</button>
      </div>
    </div>
    <p v-if="error" class="text-danger mt-3 mb-0" role="alert">{{ error }}</p>
    <button v-if="conflict" type="button" class="btn btn-outline-secondary btn-sm mt-2" @click="emit('reload')">최신 정보 불러오기</button>
  </details>
</template>
