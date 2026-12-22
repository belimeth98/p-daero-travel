<script setup>
import { conflictLabels, scheduleWarningLabels, travelValidationMessage } from '../api/scheduleValidation.js'
defineProps({ report: { type: Object, required: true }, items: { type: Array, default: () => [] } })
function itemName(items, id) {
  return items.find(item => String(item.id) === String(id))?.title || '추가 일정'
}
</script>

<template>
  <div class="mb-3 p-3 border rounded" role="status" aria-label="일정 검증 결과">
    <p v-if="!report.conflicts?.length" class="small mb-2">확인 가능한 시간 겹침·이동시간 충돌이 없어요.</p>
    <ul v-if="report.conflicts?.length" class="small text-danger mb-2">
      <li v-for="(conflict, index) in report.conflicts" :key="index">
        {{ conflictLabels[conflict.code] ?? '일정 조건 확인 필요' }} · {{ conflict.itinerary_ids.map(id => itemName(items, id)).join(' / ') }}
      </li>
    </ul>
    <ul v-if="report.warnings?.length" class="small mb-2">
      <li v-for="(warning, index) in report.warnings" :key="index">
        {{ scheduleWarningLabels[warning.code] ?? '일정 정보 확인 필요' }}<template v-if="warning.itinerary_id"> · {{ itemName(items, warning.itinerary_id) }}</template>
      </li>
    </ul>
    <ul v-if="report.travel?.length" class="small mb-0">
      <li v-for="(row, index) in report.travel" :key="index" :class="{ 'text-danger': row.status === 'INFEASIBLE' }">
        {{ row.from_title || itemName(items, row.from_itinerary_id) }} → {{ row.to_title || itemName(items, row.to_itinerary_id) }}:
        {{ travelValidationMessage(row) }}
      </li>
    </ul>
  </div>
</template>
