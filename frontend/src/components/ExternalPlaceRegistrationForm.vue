<script setup>
import { computed, ref } from 'vue'
import PlaceSearchResults from './PlaceSearchResults.vue'

const props = defineProps({ trip: { type: Object, required: true }, selection: { type: Object, required: true },
  initialDay: { type: Number, default: 1 }, saving: Boolean, error: String, conflict: Boolean })
const emit = defineEmits(['save', 'close', 'reload'])
const day = ref(props.initialDay), start = ref(''), end = ref(''), confirmed = ref(false)
const city = computed(() => props.trip.cities.find(row => row.city_id === props.selection.city_id))
function submit() {
  if (!confirmed.value || props.saving || props.conflict) return
  emit('save', { google_place_id: props.selection.place.google_place_id, city_id: props.selection.city_id,
    day_index: day.value, local_start_time: start.value || null, local_end_time: end.value || null, confirm_location: true })
}
</script>

<template>
  <form @submit.prevent="submit">
    <h2 id="external-place-register-title">검색한 장소를 일정에 등록</h2>
    <PlaceSearchResults :result="selection.preview" :selected-ids="[]" :registration-actions="false" />
    <p class="small text-secondary">Place ID와 정한 일차·시각만 저장해요. 장소명·주소는 다시 조회하며, 조회 전 일정 이름은 ‘Google 장소 방문’으로 표시해요. 등록한 일정은 고정 상태로 보호해요.</p>
    <p v-if="error" class="text-danger" role="alert">{{ error }}</p>
    <fieldset :disabled="saving || conflict" class="border-0 p-0">
      <label class="d-grid gap-1 mb-3">방문 일차<input v-model.number="day" class="form-control" type="number" min="1" :max="trip.duration_days" required></label>
      <div class="external-time-fields">
        <label class="d-grid gap-1">현지 시작 시각 (선택)<input v-model="start" class="form-control" type="time"></label>
        <label class="d-grid gap-1">현지 종료 시각 (선택)<input v-model="end" class="form-control" type="time"></label>
      </div>
      <p class="small text-secondary mt-2">{{ city?.name_ko }} · {{ city?.timezone }} 기준. 시각은 비워 두고 나중에 정해도 괜찮고, 시작 시각만 넣으면 1시간으로 등록돼요.</p>
      <label class="d-flex gap-2 align-items-start my-3"><input v-model="confirmed" type="checkbox" class="form-check-input flex-shrink-0">지도에서 위치를 확인했고 {{ city?.name_ko }} 일정으로 등록할게요.</label>
    </fieldset>
    <div class="d-flex gap-2 flex-wrap justify-content-end">
      <button type="button" class="btn btn-guide-outline" :disabled="saving" @click="emit('close')">취소</button>
      <button v-if="conflict" type="button" class="btn btn-guide-outline" :disabled="saving" @click="emit('reload')">최신 정보 불러오기</button>
      <button class="btn btn-guide-primary" :disabled="saving || conflict || !confirmed">{{ saving ? '등록 중…' : '장소 일정 등록' }}</button>
    </div>
  </form>
</template>

<style scoped>
.external-time-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
.external-time-fields input { min-width: 0; }
@media (max-width: 380px) { .external-time-fields { grid-template-columns: minmax(0, 1fr); } }
</style>
