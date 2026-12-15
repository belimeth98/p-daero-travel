<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import ApiNotice from '../components/ApiNotice.vue'
import AppIcon from '../components/AppIcon.vue'
import AssistantConversation from '../components/AssistantConversation.vue'
import { api } from '../api/client.js'
import { assistantQuery, chatError, getChatSession, listChatSessions, newChatSession, renameChatSession } from '../api/assistant.js'
import { useAuthStore } from '../stores/auth.js'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const query = computed(() => assistantQuery(route.query))
const sessions = ref([])
const page = ref(0)
const hasMore = ref(false)
const listLoading = ref(false)
const listError = ref('')
const session = ref(null)
const loading = ref(false)
const detailError = ref('')
const formError = ref('')
const writing = ref(false)
const editing = ref(false)
const title = ref('')
const trip = ref(null)
const tripLoading = ref(false)
const tripError = ref('')
const displayTitle = (entry) => entry.title || '제목 없는 대화'
let disposed = false
let detailRequest
let tripRequest

onBeforeUnmount(() => {
  disposed = true
  detailRequest?.abort()
  tripRequest?.abort()
})

function requireLogin() {
  if (disposed || route.name !== 'assistant') return
  auth.account = null
  return router.replace({ name: 'login', query: { next: 'assistant', ...query.value } })
}

async function loadSessions({ reset = false } = {}) {
  if (listLoading.value) return
  const next = reset ? 1 : page.value + 1
  listLoading.value = true
  listError.value = ''
  try {
    const data = await listChatSessions(next)
    if (disposed) return
    const items = reset ? [] : sessions.value
    sessions.value = [...new Map([...items, ...data.results].map((entry) => [entry.id, entry])).values()]
    page.value = next
    hasMore.value = Boolean(data.next)
  } catch (error) {
    if (disposed) return
    if (error.response?.status === 401) await requireLogin()
    else listError.value = chatError(error)
  } finally {
    listLoading.value = false
  }
}

async function loadSession(id = query.value.session) {
  detailRequest?.abort()
  session.value = null
  editing.value = false
  formError.value = ''
  detailError.value = ''
  loading.value = Boolean(id)
  if (!id) return
  const request = new AbortController()
  detailRequest = request
  try {
    const data = await getChatSession(id, request.signal)
    if (!request.signal.aborted) session.value = data
  } catch (error) {
    if (request.signal.aborted) return
    if (error.response?.status === 401) await requireLogin()
    else detailError.value = chatError(error)
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}

async function loadTrip(id) {
  tripRequest?.abort()
  trip.value = null
  tripError.value = ''
  tripLoading.value = Boolean(id)
  if (!id) return
  const request = new AbortController()
  tripRequest = request
  try {
    const { data } = await api.get(`trips/${id}/`, { signal: request.signal })
    if (!request.signal.aborted) trip.value = data
  } catch (error) {
    if (request.signal.aborted) return
    if (error.response?.status === 401) await requireLogin()
    else tripError.value = '연결할 여행을 확인할 수 없어요.'
  } finally {
    if (!request.signal.aborted) tripLoading.value = false
  }
}

function upsertSession(entry) {
  if (page.value === 0) {
    loadSessions({ reset: true })
    return
  }
  // A changed session moves to page one. Keep the loaded window the same size.
  const updated = [entry, ...sessions.value.filter(({ id }) => id !== entry.id)]
  if (hasMore.value) updated.length = Math.min(updated.length, sessions.value.length)
  sessions.value = updated
}

async function createSession() {
  if (writing.value || (query.value.trip && !trip.value)) return
  const tripId = query.value.trip
  writing.value = true
  formError.value = ''
  try {
    const entry = await newChatSession(tripId)
    if (disposed) return
    upsertSession(entry)
    await router.push({ name: 'assistant', query: { trip: tripId, session: entry.id } })
  } catch (error) {
    if (disposed) return
    if (error.response?.status === 401) await requireLogin()
    else formError.value = chatError(error, 'trip_id')
  } finally {
    writing.value = false
  }
}

async function saveTitle() {
  if (!session.value || writing.value) return
  const id = session.value.id
  const value = title.value.trim()
  if (Array.from(value).length > 150) {
    formError.value = '대화 제목은 150자까지 입력해 주세요.'
    return
  }
  writing.value = true
  formError.value = ''
  try {
    const entry = await renameChatSession(id, value || null)
    if (disposed) return
    upsertSession(entry)
    if (session.value?.id === id) {
      session.value = entry
      editing.value = false
    }
  } catch (error) {
    if (disposed || session.value?.id !== id) return
    if (error.response?.status === 401) await requireLogin()
    else formError.value = chatError(error, 'title')
  } finally {
    writing.value = false
  }
}

onMounted(() => loadSessions())
watch(() => query.value.session, (id) => loadSession(id), { immediate: true })
watch(() => query.value.trip, loadTrip, { immediate: true })
</script>

<template>
  <section class="shell py-5" aria-labelledby="assistant-title">
    <header class="page-heading">
      <h1 id="assistant-title">여행 AI 대화</h1>
    </header>

    <div class="assistant-layout">
      <aside class="panel assistant-sidebar" aria-labelledby="chat-sessions">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
          <h2 id="chat-sessions" class="h5 mb-0">내 대화</h2>
          <button class="btn btn-primary btn-sm" type="button" :disabled="writing || (!page && listLoading) || tripLoading || !!tripError"
            @click="createSession"><AppIcon name="plus" :size="18" /> 새 대화</button>
        </div>
        <p v-if="tripLoading" class="small text-secondary" role="status">연결할 여행을 불러오고 있어요…</p>
        <p v-else-if="trip" class="small text-secondary">새 대화 연결 여행 · {{ trip.title }}</p>
        <div v-else-if="tripError" class="small mb-3" role="alert">
          <p class="mb-2">{{ tripError }}</p>
          <RouterLink :to="{ name: 'assistant', query: { session: query.session } }">여행 연결 없이 계속하기</RouterLink>
        </div>

        <nav v-if="sessions.length" class="app-sidebar" aria-label="저장된 대화">
          <RouterLink v-for="entry in sessions" :key="entry.id" custom v-slot="{ href, navigate }"
            :to="{ name: 'assistant', query: { trip: query.trip, session: entry.id } }">
            <a :href="href" class="sidebar-link py-2" :class="{ selected: query.session === String(entry.id) }"
              :aria-current="query.session === String(entry.id) ? 'page' : undefined" @click="navigate">
              {{ displayTitle(entry) }}
            </a>
          </RouterLink>
        </nav>
        <ApiNotice :loading="listLoading" :error="listError" @retry="loadSessions()" />
        <p v-if="page && !sessions.length" class="small text-secondary mb-0">저장된 대화가 없어요.</p>
        <button v-if="hasMore && !listError" class="btn btn-outline-secondary btn-sm mt-2" type="button"
          :disabled="listLoading" @click="loadSessions()">이전 대화 더 보기</button>
      </aside>

      <section class="panel assistant-detail" aria-labelledby="chat-detail">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
          <h2 id="chat-detail" class="h5 mb-0">{{ session ? displayTitle(session) : '대화 내용' }}</h2>
          <button v-if="session && !editing" class="btn btn-outline-secondary btn-sm" type="button" :disabled="writing"
            @click="title = session.title || ''; formError = ''; editing = true"><AppIcon name="edit" :size="18" /> 제목 수정</button>
        </div>
        <form v-if="session && editing" class="d-grid gap-2 mb-3" @submit.prevent="saveTitle">
          <label class="d-grid gap-1">대화 제목
            <input v-model="title" class="form-control" maxlength="300" :disabled="writing" />
          </label>
          <div class="d-flex gap-2">
            <button class="btn btn-primary btn-sm" type="submit" :disabled="writing">제목 저장</button>
            <button class="btn btn-outline-secondary btn-sm" type="button" :disabled="writing"
              @click="editing = false; formError = ''">취소</button>
          </div>
        </form>
        <p v-if="formError" class="alert alert-danger" role="alert">{{ formError }}</p>
        <ApiNotice :loading="loading" :error="detailError" @retry="loadSession()" />
        <template v-if="session">
          <p v-if="session.trip_id" class="small mb-3">연결된 여행 ·
            <RouterLink :to="{ name: 'trip-detail', params: { id: session.trip_id } }">
              {{ trip?.id === session.trip_id ? trip.title : '여행 상세 보기' }}
            </RouterLink>
          </p>
          <AssistantConversation :key="session.id" :session-id="session.id"
            @session-expired="requireLogin" @turn-saved="upsertSession(session)" />
        </template>
        <p v-else-if="!loading && !detailError" class="text-secondary mb-0">새 대화를 시작하거나 목록에서 대화를 선택해 주세요.</p>
      </section>
    </div>
  </section>
</template>

<style scoped>
.assistant-layout {
  display: grid;
  grid-template-columns: minmax(13rem, 1fr) minmax(0, 3fr);
  gap: 1.25rem;
  align-items: start;
}

.assistant-sidebar,
.assistant-detail { min-width: 0; overflow-wrap: anywhere; }
.assistant-detail { min-height: 13rem; }

@media (max-width: 767.98px) {
  .assistant-layout { grid-template-columns: minmax(0, 1fr); }
}
</style>
