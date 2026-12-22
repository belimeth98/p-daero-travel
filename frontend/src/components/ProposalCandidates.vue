<script setup>
import { proposalMessages, scheduleSlot } from '../api/tripProposals.js'
import { amount } from '../api/viewHelpers.js'

defineProps({
  candidates: { type: Array, required: true },
  itineraries: { type: Object, required: true },
  placeNames: { type: Object, required: true },
})
const actions = { ADD: '추가', MOVE: '이동', REMOVE: '삭제' }
</script>

<template>
  <p v-if="!candidates.length" class="text-secondary mb-0">조건에 맞는 후보를 찾지 못했어요.</p>
  <div v-else class="d-grid gap-3">
    <article v-for="(candidate, index) in candidates" :key="candidate.key" class="border rounded-3 p-3">
      <h3 class="h6">후보 {{ index + 1 }} · {{ candidate.selectable ? '선택 가능' : '승인 불가' }}</h3>
      <ul v-if="candidate.changes.length" class="mb-2 ps-3">
        <li v-for="(change, order) in candidate.changes" :key="order" class="mb-2">
          <strong>{{ actions[change.action] }}</strong> ·
          {{ change.action === 'ADD' ? (change.manual_place?.name ?? placeNames[change.destination_id] ?? `관광지 ${change.destination_id}`)
            : (itineraries[change.itinerary_id]?.title ?? `일정 ${change.itinerary_id}`) }}
          <small v-if="change.manual_place" class="d-block text-secondary">AI 제안 장소 · 위치와 운영 여부 미확인</small>
          <small v-if="itineraries[change.itinerary_id]" class="d-block text-secondary">
            기존 {{ scheduleSlot(itineraries[change.itinerary_id].day_index, itineraries[change.itinerary_id].local_start_time,
              itineraries[change.itinerary_id].local_end_time, itineraries[change.itinerary_id].sort_order,
              itineraries[change.itinerary_id].end_day_index) }}
          </small>
          <small v-if="change.action !== 'REMOVE'" class="d-block">
            제안 {{ scheduleSlot(change.day_index, change.start, change.end, change.sort_order) }}
          </small>
        </li>
      </ul>
      <p class="mb-2 small">확인된 비용 부분합 · {{ candidate.known_cost == null ? '미확인' : amount(candidate.known_cost, candidate.currency_code) }}</p>
      <ul v-if="candidate.issues.length || candidate.warnings.length" class="small text-secondary ps-3 mb-0">
        <li v-for="code in [...new Set([...candidate.issues, ...candidate.warnings])]" :key="code">
          {{ proposalMessages[code] ?? '일부 일정 조건을 확인하지 못했어요.' }}
        </li>
      </ul>
      <slot name="choice" :candidate="candidate" :index="index" />
    </article>
  </div>
</template>
