<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import ApiNotice from './ApiNotice.vue'
import AppIcon from './AppIcon.vue'
import PlaceMention from './PlaceMention.vue'
import { splitMentions } from '../api/placeMentions.js'
import { chatError, getChatMessages, sendChatMessage } from '../api/assistant.js'
import { consultError, sendConsultMessage } from '../api/tripConsult.js'

// consult: the trip-linked scheduling consultation. It reuses the same history and bubble UI, but each turn
// goes to the consult endpoint, which also returns the conditions confirmed from the conversation.
const props = defineProps({
  sessionId: { type: Number, required: true },
  consult: Boolean,
  purpose: { type: String, default: 'GENERATE' },
  countryCode: { type: String, default: '' },
  cityName: { type: String, default: '' },
  disabled: Boolean,
  placeholder: { type: String, default: '' },
  feedback: { type: String, default: '' },
  greeting: { type: String, default: '여행에 관해 궁금한 점을 물어보세요.' },
})
const emit = defineEmits(['session-expired', 'turn-saved', 'conditions', 'busy'])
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
const blocked = computed(() => loading.value || sending.value || !loaded.value || props.disabled)
const historyRequest = new AbortController()
let disposed = false

onBeforeUnmount(() => {
  disposed = true
  historyRequest.abort()
  if (sending.value) emit('busy', false)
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
  if (blocked.value || !characterCount.value || characterCount.value > limit) return
  sending.value = true
  emit('busy', true)
  sendError.value = ''
  const content = draft.value.trim()
  try {
    const result = await (props.consult ? (id, text) => sendConsultMessage(id, text, props.purpose) : sendChatMessage)(props.sessionId, content)
    const { user_message: userMessage, assistant_message: assistantMessage } = result
    if (disposed) return
    const lastSequence = messages.value.at(-1)?.sequence ?? 0
    messages.value = [...messages.value, userMessage, assistantMessage]
    draft.value = ''
    if (props.consult) emit('conditions', result.conditions)
    emit('turn-saved')
    if (userMessage.sequence !== lastSequence + 1) await loadMessages()
    else await scrollToLatest()
  } catch (error) {
    if (disposed) return
    const status = error.response?.status
    if (status === 401) emit('session-expired')
    else {
      const describe = props.consult ? consultError : chatError
      sendError.value = status ? describe(error, 'content') : '전송 결과를 확인할 수 없어요. 대화 내역을 확인해 주세요.'
      if (!status || status === 409 || status === 404) await loadMessages()
    }
  } finally {
    sending.value = false
    if (!disposed) emit('busy', false)
  }
}

function onKeydown(event) {
  if (props.consult && event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}

onMounted(loadMessages)
watch(() => props.feedback, scrollToLatest)
</script>

<template>
  <div :class="{ 'chat-consult': consult }">
    <ApiNotice :loading="loading" :error="historyError" @retry="loadMessages" />
    <p v-if="loaded && !messages.length && !loading && !consult" class="text-secondary">{{ greeting }}</p>

    <div v-if="messages.length || (consult && loaded)" ref="log" class="chat-log" role="log" aria-label="대화 내역" tabindex="0">
      <ol class="list-unstyled mb-0">
        <li v-if="consult && !messages.length" class="chat-line">
          <span class="chat-avatar" aria-hidden="true"><AppIcon name="bot" :size="22" /></span>
          <div class="chat-bubble"><p class="chat-text mb-0">{{ greeting }}</p></div>
        </li>
        <li v-for="message in messages" :key="message.id" class="chat-line" :class="{ 'chat-line-user': message.role === 'USER' }">
          <span v-if="consult && message.role !== 'USER'" class="chat-avatar" aria-hidden="true"><AppIcon name="bot" :size="22" /></span>
          <div class="chat-bubble">
            <p v-if="!consult" class="fw-semibold small mb-1">{{ message.role === 'USER' ? '나' : '여행 AI' }}</p>
            <p v-else class="visually-hidden">{{ message.role === 'USER' ? '나' : '여행 AI' }}</p>
            <p v-if="consult && message.role !== 'USER'" class="chat-text mb-0"><template v-for="(part, index) in splitMentions(message.content)" :key="index"><PlaceMention v-if="part.place" :session-id="sessionId" :name="part.value" :country-code="countryCode" :city-name="cityName" /><template v-else>{{ part.value }}</template></template></p>
            <p v-else class="chat-text mb-0">{{ message.content }}</p>
          </div>
        </li>
        <li v-if="consult && feedback" class="chat-line">
          <span class="chat-avatar" aria-hidden="true"><AppIcon name="bot" :size="22" /></span>
          <div class="chat-bubble"><p class="chat-text mb-0" role="status">{{ feedback }}</p></div>
        </li>
      </ol>
    </div>

    <slot name="between" />

    <form class="chat-form" :class="consult ? 'mt-2' : 'mt-3'" :aria-busy="sending" @submit.prevent="submit">
      <label for="chat-message" :class="consult ? 'visually-hidden' : 'form-label'">메시지</label>
      <template v-if="consult">
        <div class="chat-compose">
          <textarea id="chat-message" v-model="draft" rows="1" maxlength="8000" :placeholder="placeholder || '일정을 어떻게 바꿀까요?'"
            :disabled="blocked" aria-describedby="chat-message-count" :aria-invalid="characterCount > limit" @keydown="onKeydown" />
          <button class="btn btn-guide-primary" type="submit" :disabled="blocked || !characterCount || characterCount > limit">
            {{ sending ? '답하는 중…' : '보내기' }}
          </button>
        </div>
        <span id="chat-message-count" class="small" :class="characterCount > limit ? 'text-danger' : 'visually-hidden'">
          {{ characterCount.toLocaleString('ko-KR') }} / 4,000자
        </span>
      </template>
      <template v-else>
        <textarea id="chat-message" v-model="draft" class="form-control mb-2" rows="3" maxlength="8000"
          :disabled="blocked" aria-describedby="chat-message-count" :aria-invalid="characterCount > limit" />
        <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
          <span id="chat-message-count" class="small" :class="characterCount > limit ? 'text-danger' : 'text-secondary'">
            {{ characterCount.toLocaleString('ko-KR') }} / 4,000자
          </span>
          <button class="btn btn-primary" type="submit" :disabled="blocked || !characterCount || characterCount > limit">
            보내기
          </button>
        </div>
      </template>
    </form>
    <p v-if="sending" class="small text-secondary mt-2 mb-0" role="status">AI 응답을 기다리고 있어요…</p>
    <p v-if="sendError" class="alert alert-danger mt-3 mb-0" role="alert">{{ sendError }}</p>
  </div>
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

/* Consultation variant: borderless bubbles, bot avatar and an inline send button. */
.chat-consult .chat-log { max-height: 20rem; min-height: 9rem; padding-right: .25rem; }
.chat-consult .chat-line { align-items: flex-start; gap: .6rem; }
.chat-consult .chat-bubble { border: 0; border-radius: 1.1rem; background: #eceff2; max-width: min(88%, 30rem); }
.chat-consult .chat-line-user .chat-bubble { background: #d3e2fa; }
.chat-avatar {
  flex: 0 0 auto; display: grid; place-items: center; width: 2.4rem; height: 2.4rem;
  border-radius: 50%; background: #dbe6f7; color: #3a5a8c;
}
.chat-compose {
  display: flex; align-items: center; gap: .5rem; padding: .35rem .4rem .35rem .9rem;
  border: 1px solid var(--line); border-radius: 1rem; background: var(--white);
}
.chat-compose:focus-within { border-color: var(--primary); }
.chat-compose textarea {
  flex: 1 1 auto; min-width: 0; border: 0; outline: 0; resize: none; background: transparent;
  font: inherit; padding: .4rem 0; max-height: 7rem;
}
.chat-compose .btn { flex: 0 0 auto; white-space: nowrap; }
</style>
