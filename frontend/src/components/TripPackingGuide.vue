<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../api/client.js'
import { writeTrip, tripError } from '../api/trips.js'

const props = defineProps({ trip: { type: Object, required: true }, disabled: Boolean })
const emit = defineEmits(['complete', 'busy', 'session-expired'])
const rows = ref([]), activities = ref([]), busy = ref(false), error = ref(''), message = ref('')
const summary = ref(null), aiFallback = ref(false), loaded = ref(false)
const selected = computed(() => rows.value.filter(row => row.checked))
const allSelected = computed(() => !!rows.value.length && rows.value.every(row => row.checked))
function selectAll(checked) {
  rows.value.forEach(row => { row.checked = checked })
}
const activityLabels = { WALK: '도보 여행', OUTDOOR: '야외 활동', WATER: '물놀이', WORK: '출장' }
let disposed = false
onBeforeUnmount(() => { disposed = true; emit('busy', false) })

async function run(action) {
  if (busy.value || props.disabled || disposed) return
  busy.value = true; emit('busy', true); error.value = ''; message.value = ''
  try { await action() } catch (issue) {
    if (disposed) return
    if (issue.response?.status === 401) emit('session-expired')
    else error.value = tripError(issue)
  } finally { if (!disposed) { busy.value = false; emit('busy', false) } }
}

async function recommend(useAi = false) {
  await run(async () => {
    const { data } = await writeTrip('post', `trips/${props.trip.id}/checklist-recommendations/`, {
      data: { activities: activities.value, use_ai: useAi },
    })
    const count = await api.get(`trips/${props.trip.id}/checklist-summary/`)
    if (disposed) return
    rows.value = data.items.map(row => ({ ...row, checked: false }))
    summary.value = count.data; aiFallback.value = useAi && !data.ai_available; loaded.value = true
  })
}

async function addSelected() {
  if (!selected.value.length || selected.value.some(row => !row.label.trim())) return
  await run(async () => {
    const { data } = await writeTrip('post', `trips/${props.trip.id}/checklist/bulk-add/`, {
      data: { items: selected.value.map(({ label, source }) => ({ label, source })) },
    })
    const count = await api.get(`trips/${props.trip.id}/checklist-summary/`)
    if (disposed) return
    rows.value = rows.value.filter(row => !row.checked)
    summary.value = count.data
    message.value = `${data.items.length}개 추가 · 중복 ${data.duplicates.length}개 제외`
  })
}
watch([() => props.trip.id, () => props.disabled], () => {
  if (!props.disabled && !loaded.value) recommend()
}, { immediate: true })
</script>

<template>
  <section class="packing-guide" aria-labelledby="packing-guide-title">
    <p class="small text-secondary">일정 4단계 완료 · 마지막 준비</p>
    <h3 id="packing-guide-title">준비물까지 챙겨 볼까요?</h3>
    <p class="text-secondary">여행 기간과 방문 국가에 맞춘 추천이에요. 필요한 항목만 선택해 저장해 주세요.</p>
    <p v-if="error" class="notice-panel" role="alert">{{ error }}</p>
    <p v-if="message" class="notice-panel" role="status">{{ message }}</p>
    <fieldset :disabled="busy || disabled" class="border-0 p-0">
      <legend class="h6">예정된 활동 (선택)</legend>
      <div class="d-flex flex-wrap gap-3 mb-3">
        <label v-for="(label, code) in activityLabels" :key="code"><input v-model="activities" type="checkbox" :value="code" class="form-check-input"> {{ label }}</label>
      </div>
      <div class="d-flex flex-wrap gap-2 mb-2">
        <button type="button" class="btn btn-guide-outline" @click="recommend(false)">기본 추천 다시 받기</button>
        <button type="button" class="btn btn-guide-outline" @click="recommend(true)">AI 준비물 추천받기</button>
      </div>
      <p class="small text-secondary">AI 추천 시 여행 일수·방문 국가 코드·활동 유형을 AI에 보내요.</p>
      <p v-if="aiFallback" role="status">AI에 연결하지 못해 기본 추천을 표시해요.</p>
      <p v-if="loaded && !rows.length" class="text-secondary">새 추천 항목이 없어요. 저장한 준비물을 확인하거나 직접 추가해 주세요.</p>
      <label v-if="rows.length" class="packing-choice">
        <input type="checkbox" class="form-check-input" :checked="allSelected"
          :indeterminate="!allSelected && selected.length > 0" @change="selectAll($event.target.checked)">
        전체 선택
      </label>
      <div v-for="(row, index) in rows" :key="index" class="packing-choice">
        <input v-model="row.checked" type="checkbox" class="form-check-input" :aria-label="`${row.label} 선택`">
        <input v-model="row.label" class="form-control" maxlength="150" :aria-label="`추천 준비물 ${index + 1}`">
        <small v-if="row.source === 'AI'">AI</small>
      </div>
      <button v-if="rows.length" type="button" class="btn btn-guide-primary my-3" :disabled="!selected.length || selected.some(row => !row.label.trim())" @click="addSelected">선택한 {{ selected.length }}개 준비물 저장</button>
    </fieldset>
    <p v-if="summary" class="small text-secondary">내 준비물 {{ summary.total }}개 · 챙긴 항목 {{ summary.done }}개</p>
    <p v-if="busy" role="status">준비물을 확인하고 있어요…</p>
    <div class="d-flex gap-2 flex-wrap mt-3">
      <RouterLink class="btn btn-guide-outline" :to="{ name: 'checklist', params: { id: trip.id } }">준비물 직접 관리</RouterLink>
      <button type="button" class="btn btn-guide-primary" :disabled="busy || disabled || !loaded" @click="emit('complete')">{{ selected.length ? '선택한 준비물 저장 없이 여행 전 준비 마치기' : '여행 전 준비 마치기' }}</button>
      <button v-if="!loaded && error" type="button" class="btn btn-guide-outline" :disabled="busy || disabled" @click="emit('complete')">준비물은 나중에 챙길게요</button>
    </div>
  </section>
</template>

<style scoped>
.packing-guide { border-top: 1px solid var(--line); padding-top: 1.25rem; }
.packing-choice { display: flex; align-items: center; gap: .75rem; margin: .5rem 0; max-width: 38rem; }
.packing-choice .form-control { min-width: 0; }
.packing-choice .form-check-input { flex-shrink: 0; }
</style>
