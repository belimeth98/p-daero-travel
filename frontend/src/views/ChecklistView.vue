<script setup>
import TripBreadcrumb from '../components/TripBreadcrumb.vue'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, initializeCsrf } from '../api/client'
import { confirmAction } from '../api/confirm'
import { allRows } from '../api/viewHelpers'
import { issue } from '../api/community'
import ApiNotice from '../components/ApiNotice.vue'
import AppIcon from '../components/AppIcon.vue'

const route = useRoute()
const root = computed(() => 'trips/' + route.params.id + '/')
const list = ref([])
const summary = ref(null)
const label = ref('')
const editing = ref(null)
const revised = ref('')
const activities = ref([])
const options = { WALK: '도보 여행', OUTDOOR: '야외 활동', WATER: '물놀이', WORK: '출장' }
const suggestions = ref(null)
const useAi = ref(false)
const fallback = ref(false)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const message = ref('')
const selected = computed(() => suggestions.value?.items.filter(s => s.checked) || [])
const allSelected = computed(() => !!suggestions.value?.items.length && suggestions.value.items.every(s => s.checked))
function selectAll(checked) {
  suggestions.value.items.forEach(s => { s.checked = checked })
}
let generation = 0

async function refresh(current) {
  const [items, result] = await Promise.all([allRows(root.value + 'checklist/'), api.get(root.value + 'checklist-summary/')])
  if (current !== generation) return
  list.value = items
  summary.value = result.data
}
async function load() {
  const current = ++generation
  loading.value = true
  editing.value = suggestions.value = summary.value = null
  label.value = error.value = message.value = ''
  activities.value = []
  useAi.value = false
  try {
    await refresh(current)
  } catch (e) {
    if (current === generation) error.value = e.response?.status === 404 ? '열람할 수 없는 여행이에요.' : issue(e)
  } finally {
    if (current === generation) loading.value = false
  }
}
watch(root, load, { immediate: true })

async function send(method, path, data) {
  if (busy.value) return
  const current = generation
  message.value = ''
  busy.value = true
  try {
    await initializeCsrf()
    if (current !== generation) return
    const result = await api.request({ method, url: root.value + path, data })
    if (current !== generation) return
    if (path === 'checklist-recommendations/') {
      suggestions.value = result.data
      fallback.value = data.use_ai && !result.data.ai_available
      return
    }
    if (method === 'post' && path === 'checklist/') label.value = ''
    if (path === 'checklist/bulk-add/') {
      suggestions.value = null
      message.value = result.data.items.length + '개 추가 · 중복 ' + result.data.duplicates.length + '개 제외'
    }
    editing.value = null
    await refresh(current)
  } catch (e) {
    if (current === generation) message.value = issue(e)
  } finally {
    busy.value = false
  }
}
async function remove(item) {
  if (await confirmAction(item.label + ' 항목을 삭제할까요?')) send('delete', 'checklist/' + item.id + '/')
}
function recommend() {
  send('post', 'checklist-recommendations/', { activities: activities.value, use_ai: useAi.value })
}
function addSelected() {
  send('post', 'checklist/bulk-add/', { items: selected.value.map(({ label, source }) => ({ label, source })) })
}
</script>

<template>
  <section class="shell py-4 checklist">
    <TripBreadcrumb :trip-id="route.params.id" current="준비물" />
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <template v-if="summary">
      <header class="page-heading mt-4">
        <div>
          <h1>준비물 체크리스트</h1>
          <p>{{ summary.title }} · {{ summary.departure_date ? summary.departure_date + ' 출발' : '날짜 미정' }}</p>
        </div>
        <span v-if="summary.reminder" class="status-tag">{{ summary.days_left ? 'D-' + summary.days_left : '오늘 출발' }} · {{ summary.pending_items.length }}개 남음</span>
      </header>
      <p v-if="message" role="status" class="notice-panel">{{ message }}</p>
      <fieldset class="packing-grid" :disabled="busy">
        <section class="panel">
          <div class="d-flex justify-content-between align-items-center">
            <h2 class="h4 mb-0">내 준비물</h2>
            <strong aria-live="polite">{{ summary.done }} / {{ summary.total }}개 · {{ summary.progress }}%</strong>
          </div>
          <progress :value="summary.done" :max="summary.total || 1" aria-label="준비 진행률"></progress>
          <form class="d-flex gap-2 mb-3" @submit.prevent="send('post', 'checklist/', { label })">
            <input v-model="label" maxlength="150" class="form-control" placeholder="준비물을 입력해 주세요" aria-label="새 준비물" required>
            <button class="btn btn-primary" :disabled="!label.trim()"><AppIcon name="plus" />추가</button>
          </form>
          <p v-if="!list.length" class="text-secondary text-center py-4">준비물을 직접 입력하거나 추천 목록에서 골라 보세요.</p>
          <div v-for="item in list" :key="item.id" class="packing-row">
            <form v-if="editing === item.id" class="d-flex gap-2 w-100" @submit.prevent="send('patch','checklist/' + item.id + '/', {label: revised})">
              <input v-model="revised" class="form-control" aria-label="준비물 이름 수정" maxlength="150" required>
              <button class="btn btn-primary btn-sm" :disabled="!revised.trim()">저장</button>
              <button type="button" class="btn btn-outline-secondary btn-sm" @click="editing=null">취소</button>
            </form>
            <template v-else>
              <label class="d-flex align-items-center gap-2 me-auto">
                <input type="checkbox" class="form-check-input" :checked="item.is_done" @click.prevent="send('patch','checklist/' + item.id + '/', {is_done: !item.is_done})">
                <span :class="{'text-decoration-line-through text-secondary': item.is_done}">{{ item.label }}</span>
              </label>
              <button class="btn btn-outline-secondary btn-sm" @click="editing=item.id; revised=item.label">수정</button>
              <button class="btn btn-outline-secondary btn-sm" @click="remove(item)">삭제</button>
            </template>
          </div>
        </section>
        <aside class="panel">
          <h2 class="h4">맞춤 준비물 추천</h2>
          <p class="small text-secondary">여행 기간과 방문 국가에 맞춰 추천해요. 예정된 활동도 골라 보세요.</p>
          <div class="d-flex flex-wrap gap-2">
            <label v-for="(name, code) in options" :key="code" class="activity">
              <input v-model="activities" type="checkbox" :value="code" class="form-check-input"> {{ name }}
            </label>
          </div>
          <label class="my-3 small">
            <input type="checkbox" v-model="useAi" class="form-check-input"> AI 추천도 받기
            <span class="d-block text-secondary">선택하면 여행 일수, 방문 국가 코드, 활동 유형을 AI 서비스에 보냅니다. 기본 추천은 AI를 호출하지 않아요.</span>
          </label>
          <button class="btn btn-primary w-100" @click="recommend">준비물 추천 받기</button>
          <div v-if="suggestions" class="mt-3">
            <p v-if="fallback" class="small">AI에 연결하지 못해 기본 추천을 표시해요.</p>
            <p v-if="suggestions.season" class="small text-secondary mb-2">출발 시기({{ suggestions.season }})에 맞춰 추천했어요. 이미 있는 준비물과 뜻이 같은 항목은 빼요.</p>
            <p v-for="note in suggestions.notes || []" :key="note" class="notice-panel small" role="status">{{ note }}</p>
            <p v-if="suggestions.international" class="notice-panel small">비자와 입국 요건은 출발 전 최신 공식 안내에서 확인하세요.</p>
            <p v-if="!suggestions.items.length">새로 추천할 항목이 없어요.</p>
            <template v-else>
              <p class="small">필요한 항목을 선택하세요. 이름은 수정할 수 있어요.</p>
              <label class="d-flex gap-2 align-items-center mb-2">
                <input type="checkbox" class="form-check-input" :checked="allSelected"
                  :indeterminate="!allSelected && selected.length > 0" @change="selectAll($event.target.checked)">
                전체 선택
              </label>
              <div v-for="(s,i) in suggestions.items" :key="i" class="d-flex gap-2 align-items-center mb-2">
                <input v-model="s.checked" :aria-label="s.label + ' 선택'" type="checkbox" class="form-check-input">
                <input v-model="s.label" class="form-control" :aria-label="'추천 항목 ' + (i+1)" maxlength="150">
                <small v-if="s.source === 'AI'">AI</small>
              </div>
              <button :disabled="!selected.length || selected.some(s=>!s.label.trim())" class="btn btn-accent w-100 mt-2" @click="addSelected">선택한 {{ selected.length }}개 추가</button>
            </template>
          </div>
        </aside>
      </fieldset>
    </template>
  </section>
</template>
<style scoped>
.checklist { max-width:1120px; overflow-wrap:anywhere }
.packing-grid { display:grid; grid-template-columns:minmax(0,1fr) minmax(320px,38%); gap:24px; align-items:start }
.packing-row { display:flex; align-items:center; gap:9px; border-top:1px solid var(--line); padding:14px 0 }
.btn { white-space:nowrap }
.form-check-input { flex-shrink:0; margin:0; vertical-align:middle }
.activity { background:var(--accent); border-radius:10px; padding:7px 10px }
progress { width:100%; height:12px; margin:20px 0 24px; border-radius:10px; overflow:hidden; accent-color:#738290 }
progress::-webkit-progress-bar { background:#E4F0D0 }
progress::-webkit-progress-value { background:#738290 }
@media(max-width:820px){ .packing-grid { grid-template-columns:minmax(0,1fr) } }
</style>
