<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api/client'

const props = defineProps({ id: { type: Number, required: true } })
const summary = ref(null)
onMounted(async () => {
  try {
    summary.value = (await api.get('trips/' + props.id + '/checklist-summary/')).data
  } catch {
    // Keep itinerary actions usable if the optional summary is unavailable.
    summary.value = null
  }
})
</script>
<template>
  <div v-if="summary?.source_course_id || summary?.reminder" class="notice-panel mb-3 d-grid gap-2">
    <div v-if="summary.source_course_id">
      <RouterLink :to="'/courses/' + summary.source_course_id">원본 코스 보기</RouterLink>
      · 내 여행에서 교통편과 비용, 운영 시간을 다시 확인해 주세요.
    </div>
    <RouterLink v-if="summary.reminder" :to="'/trips/' + id + '/checklist'">
      {{ summary.departure_date }} 출발 · 준비물 {{ summary.total - summary.done }}개 남음
    </RouterLink>
  </div>
</template>
