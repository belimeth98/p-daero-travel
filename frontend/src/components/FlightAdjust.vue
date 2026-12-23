<script>
// The page reloads after moving, so what was moved is remembered outside the component.
const moved = new Map()
const tried = new Set()
</script>

<script setup>
import { computed, ref, watch } from 'vue'
import { afterArrival, beforeDeparture, planAroundFlights } from '../api/flightSchedule.js'
import { tripError, writeTrip } from '../api/trips.js'

const props = defineProps({
  trip: { type: Object, required: true },
  items: { type: Array, required: true },
  disabled: Boolean,
})
const emit = defineEmits(['busy', 'changed'])
const plan = computed(() => planAroundFlights(props.items))
const saving = ref(false)
const error = ref('')
const done = ref(moved.get(props.trip.id) ?? [])

async function apply() {
  if (saving.value) return
  const tripId = props.trip.id
  const moves = plan.value.moves
  let version = props.trip.plan_version
  saving.value = true
  error.value = ''
  emit('busy', true)
  try {
    for (const move of moves) {
      const { data } = await writeTrip('patch', `trips/${tripId}/itineraries/${move.id}/`, {
        version, data: { local_start_time: move.start, local_end_time: move.end },
      })
      version = data.plan_version
    }
    moved.set(tripId, moves)
    done.value = moves
    emit('changed')
  } catch (issue) {
    // Earlier moves stay saved; reloading shows what is still left to move.
    error.value = tripError(issue)
  } finally {
    saving.value = false
    emit('busy', false)
  }
}

// Activities during the flight are moved right away; ones only inside the spare time wait for the button.
// Each plan version is tried once, so a failure never repeats by itself.
watch([plan, () => props.disabled], () => {
  const key = `${props.trip.id}:${props.trip.plan_version}`
  if (props.disabled || tried.has(key) || !plan.value.moves.some((move) => move.clash)) return
  tried.add(key)
  apply()
}, { immediate: true })
</script>

<template>
  <div v-if="done.length && !plan.moves.length" class="alert alert-success" role="status">
    <strong class="d-block mb-1">항공편 시간에 맞춰 일정을 옮겼어요</strong>
    <ul class="small mb-1 ps-3">
      <li v-for="move in done" :key="move.id">{{ move.day }}일차 {{ move.title }}: {{ move.from }} → <strong>{{ move.start }}</strong></li>
    </ul>
    <p class="small mb-0">장소의 운영 시간은 확인하지 않았어요.</p>
  </div>
  <div v-if="plan.moves.length || plan.stuck.length || error" class="alert alert-warning" role="status">
    <strong class="d-block mb-1">항공편 시간과 맞지 않는 일정이 있어요</strong>
    <p class="small mb-2">도착 후 {{ afterArrival / 60 }}시간, 귀국편 출발 {{ beforeDeparture / 60 }}시간 전을 기준으로 봤어요.</p>
    <ul v-if="plan.moves.length" class="small mb-2 ps-3">
      <li v-for="move in plan.moves" :key="move.id">{{ move.day }}일차 {{ move.title }}: {{ move.from }} → <strong>{{ move.start }}</strong></li>
    </ul>
    <button v-if="plan.moves.length" type="button" class="btn btn-primary btn-sm mb-2" :disabled="disabled || saving || !!error" @click="apply">
      {{ saving ? '옮기는 중…' : '이 시간으로 옮기기' }}
    </button>
    <p v-if="plan.moves.length" class="small mb-2">장소의 운영 시간은 확인하지 않았어요.</p>
    <ul v-if="plan.stuck.length" class="small mb-0 ps-3">
      <li v-for="item in plan.stuck" :key="item.id">{{ item.day }}일차 {{ item.time }} {{ item.title }}: {{ item.reason }}. 직접 옮기거나 빼 주세요.</li>
    </ul>
    <p v-if="error" class="small text-danger mt-2 mb-0" role="alert">{{ error }}
      <button type="button" class="btn btn-outline-secondary btn-sm ms-2" @click="emit('changed')">다시 불러오기</button></p>
  </div>
</template>
