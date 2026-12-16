<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { RouterLink } from 'vue-router'
import ApiNotice from './ApiNotice.vue'
import { getReplanHistory, proposalError, proposalTypes, scheduleSlot } from '../api/tripProposals.js'

const props = defineProps({
  tripId: { type: Number, required: true },
  cities: { type: Array, required: true },
})
const emit = defineEmits(['session-expired'])
const entries = ref([])
const page = ref(0)
const more = ref(false)
const loading = ref(false)
const error = ref('')
const request = new AbortController()
const formatter = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'medium', timeStyle: 'short' })

async function loadMore() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await getReplanHistory(props.tripId, page.value + 1, request.signal)
    if (request.signal.aborted) return
    entries.value = [...new Map([...entries.value, ...data.results].map((entry) => [entry.id, entry])).values()]
    page.value += 1
    more.value = Boolean(data.next)
  } catch (e) {
    if (request.signal.aborted) return
    if (e.response?.status === 401) emit('session-expired')
    else error.value = proposalError(e)
  } finally {
    loading.value = false
  }
}

function snapshots(entry) {
  return [
    { label: '변경 전', items: entry.before_snapshot.items },
    { label: '변경 후', items: entry.after_snapshot.items },
  ]
}

function cityLabel(item) {
  return props.cities.find((city) => city.city_id === item.city_id)?.name_ko ?? `도시 ${item.city_id}`
}

onMounted(loadMore)
onBeforeUnmount(() => request.abort())
</script>

<template>
  <section class="panel" aria-labelledby="replan-history-title">
    <h2 id="replan-history-title" class="h5 mb-3">승인한 일정 변경</h2>
    <p v-if="!entries.length && !loading && !error" class="mb-0 text-secondary">승인한 일정 변경이 없어요.</p>
    <details v-for="entry in entries" :key="entry.id" class="border rounded-3 p-3 mb-2">
      <summary>
        {{ proposalTypes[entry.request_type] }} · {{ formatter.format(new Date(entry.approved_at)) }} (한국 시간)
      </summary>
      <p v-if="entry.request_reason" class="history-reason small my-2">{{ entry.request_reason }}</p>
      <p class="small text-secondary my-2">반영한 후보 {{ entry.selected_key }} · 계획 버전 {{ entry.base_plan_version }} → {{ entry.applied_plan_version }}</p>
      <div class="history-snapshots">
        <section v-for="snapshot in snapshots(entry)" :key="snapshot.label" class="border rounded-3 p-3">
          <h3 class="h6">{{ snapshot.label }}</h3>
          <p v-if="!snapshot.items.length" class="text-secondary small mb-0">해당하는 일정이 없어요.</p>
          <ul v-else class="list-unstyled mb-0 small">
            <li v-for="item in snapshot.items" :key="item.id" class="mb-2">
              <strong>{{ cityLabel(item) }} · 일정 {{ item.id }}</strong>
              <RouterLink v-if="item.destination_id" class="ms-2" :to="{ name: 'destination-detail', params: { id: item.destination_id } }">관광지 보기</RouterLink>
              <span class="d-block">
                {{ scheduleSlot(item.day_index, item.local_start_time, item.local_end_time, item.sort_order, item.end_day_index) }}
                · {{ item.start_timezone }}{{ item.end_timezone === item.start_timezone ? '' : ` → ${item.end_timezone}` }}
              </span>
            </li>
          </ul>
        </section>
      </div>
    </details>
    <ApiNotice :loading="loading" :error="error" @retry="loadMore" />
    <button v-if="more && !error" type="button" class="btn btn-outline-secondary btn-sm mt-2" :disabled="loading"
      @click="loadMore">이전 변경 더 보기</button>
  </section>
</template>

<style scoped>
summary { cursor: pointer; }
.history-reason { white-space: pre-wrap; overflow-wrap: anywhere; }
.history-snapshots { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
@media (max-width: 575.98px) {
  .history-snapshots { grid-template-columns: minmax(0, 1fr); }
}
</style>
