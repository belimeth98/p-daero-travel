<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import ApiNotice from './ApiNotice.vue'
import { chatError, getChatMessages, sendChatMessage } from '../api/assistant.js'

const props = defineProps({ sessionId: { type: Number, required: true } })
const emit = defineEmits(['session-expired', 'turn-saved'])
const messages = ref([])
const draft = ref('')
const loading = ref(true)
const loaded = ref(false)
const sending = ref(false)
const historyError = ref('')
const sendError = ref('')
const log = ref(null)
const characterCount = computed(() => Array.from(draft.value.trim()).length)
const limit = 4000
const historyRequest = new AbortController()
let disposed = false

onBeforeUnmount(() => {
  disposed = true
  historyRequest.abort()
})

async function scrollToLatest() {
  await nextTick()
  if (log.value) log.value.scrollTop = log.value.scrollHeight
}

async function loadMessages() {
  loading.value = true
  historyError.value = ''
  try {
    const data = await getChatMessages(props.sessionId, historyRequest.signal)
    if (disposed) return
    messages.value = data
    loaded.value = true
  } catch (error) {
    if (disposed) return
    if (error.response?.status === 401) emit('session-expired')
    else {
      if (error.response?.status === 404) messages.value = []
      loaded.value = false
      historyError.value = chatError(error)
    }
  } finally {
    loading.value = false
    if (!disposed) await scrollToLatest()
  }
}

async function submit() {
  if (sending.value || loading.value || !loaded.value || !characterCount.value || characterCount.value > limit) return
  sending.value = true
  sendError.value = ''
  const content = draft.value.trim()
  try {
    const { user_message: userMessage, assistant_message: assistantMessage } = await sendChatMessage(props.sessionId, content)
    if (disposed) return
    const lastSequence = messages.value.at(-1)?.sequence ?? 0
    messages.value = [...messages.value, userMessage, assistantMessage]
    draft.value = ''
    emit('turn-saved')
    if (userMessage.sequence !== lastSequence + 1) await loadMessages()
    else await scrollToLatest()
  } catch (error) {
    if (disposed) return
    const status = error.response?.status
    if (status === 401) emit('session-expired')
    else {
      sendError.value = status ? chatError(error, 'content') : '전송 결과를 확인할 수 없어요. 대화 내역을 확인해 주세요.'
      if (!status || status === 409 || status === 404) await loadMessages()
    }
  } finally {
    sending.value = false
  }
}

onMounted(loadMessages)
</script>

<template>
  <ApiNotice :loading="loading" :error="historyError" @retry="loadMessages" />
  <p v-if="loaded && !messages.length && !loading" class="text-secondary">여행에 관해 궁금한 점을 물어보세요.</p>

  <div v-if="messages.length" ref="log" class="chat-log" role="log" aria-label="대화 내역" tabindex="0">
    <ol class="list-unstyled mb-0">
      <li v-for="message in messages" :key="message.id" class="chat-line" :class="{ 'chat-line-user': message.role === 'USER' }">
        <div class="chat-bubble">
          <p class="fw-semibold small mb-1">{{ message.role === 'USER' ? '나' : '여행 AI' }}</p>
          <p class="chat-text mb-0">{{ message.content }}</p>
        </div>
      </li>
    </ol>
  </div>

  <form class="mt-3" :aria-busy="sending" @submit.prevent="submit">
    <label for="chat-message" class="form-label">메시지</label>
    <textarea id="chat-message" v-model="draft" class="form-control mb-2" rows="3" maxlength="8000"
      :disabled="loading || sending || !loaded" aria-describedby="chat-message-count" :aria-invalid="characterCount > limit" />
    <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
      <span id="chat-message-count" class="small" :class="characterCount > limit ? 'text-danger' : 'text-secondary'">
        {{ characterCount.toLocaleString('ko-KR') }} / 4,000자
      </span>
      <button class="btn btn-primary" type="submit" :disabled="loading || sending || !loaded || !characterCount || characterCount > limit">
        보내기
      </button>
    </div>
  </form>
  <p v-if="sending" class="small text-secondary mt-2 mb-0" role="status">AI 응답을 기다리고 있어요…</p>
  <p v-if="sendError" class="alert alert-danger mt-3 mb-0" role="alert">{{ sendError }}</p>
</template>

<style scoped>
.chat-log {
  max-height: min(54vh, 34rem);
  overflow-y: auto;
}

.chat-line { display: flex; margin-bottom: .75rem; }
.chat-line-user { justify-content: end; }

.chat-bubble {
  padding: .75rem 1rem;
  max-width: min(90%, 40rem);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--soft);
}

.chat-line-user .chat-bubble { background: var(--accent); }
.chat-text { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
