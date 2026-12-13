<script setup>
import { nextTick, ref } from 'vue'

import { useAuthStore } from '../stores/auth.js'

const emit = defineEmits(['deactivated', 'session-expired'])
const auth = useAuthStore()
const dialog = ref(null)
const passwordInput = ref(null)
const password = ref('')
const confirmed = ref(false)
const pending = ref(false)
const passwordError = ref('')
const requestError = ref('')

function reset() {
  password.value = ''
  confirmed.value = false
  passwordError.value = ''
  requestError.value = ''
}

function open() {
  if (pending.value || !dialog.value || dialog.value.open) return
  reset()
  dialog.value.showModal()
}

function guardCancel(event) {
  if (pending.value) event.preventDefault()
}

async function submit() {
  if (pending.value || !password.value || !confirmed.value) return

  pending.value = true
  passwordError.value = ''
  requestError.value = ''

  try {
    await auth.deactivateAccount(password.value)
    reset()
    dialog.value?.close()
    emit('deactivated')
  } catch (error) {
    const status = error.response?.status
    const issue = error.response?.data?.error

    if (status === 401) {
      reset()
      dialog.value?.close()
      emit('session-expired')
    } else if (issue?.fields?.password?.length) {
      password.value = ''
      passwordError.value = issue.fields.password[0]
    } else if (status === 409) {
      requestError.value = '계정 상태가 변경됐어요. 다시 시도해 주세요.'
    } else if (issue?.code === 'CSRF_FAILED') {
      requestError.value = '탈퇴 요청을 확인하지 못했어요. 다시 시도해 주세요.'
    } else {
      requestError.value = '탈퇴 요청을 처리하지 못했어요. 다시 시도해 주세요.'
    }
  } finally {
    pending.value = false
  }

  if (passwordError.value) {
    await nextTick()
    passwordInput.value?.focus()
  }
}

defineExpose({ open })
</script>

<template>
  <dialog
    ref="dialog"
    class="deactivation-dialog"
    aria-labelledby="deactivation-title"
    aria-describedby="deactivation-description"
    @cancel="guardCancel"
    @close="reset"
  >
    <h2 id="deactivation-title" class="h4">회원 탈퇴</h2>
    <p id="deactivation-description" class="text-secondary">
      탈퇴하면 계정이 비활성화되고, 모든 기기에서 이 계정의 이용이 종료돼요.
    </p>
    <form class="d-grid gap-3" :aria-busy="pending" @submit.prevent="submit">
      <p v-if="requestError" class="alert alert-danger mb-0" role="alert">{{ requestError }}</p>

      <div>
        <label class="form-label" for="deactivation-password">현재 비밀번호</label>
        <input
          id="deactivation-password"
          ref="passwordInput"
          v-model="password"
          class="form-control"
          :class="{ 'is-invalid': passwordError }"
          name="password"
          type="password"
          autocomplete="current-password"
          autofocus
          required
          :disabled="pending"
          :aria-invalid="passwordError ? 'true' : undefined"
          :aria-describedby="passwordError ? 'deactivation-password-error' : undefined"
          @input="passwordError = ''"
        />
        <p v-if="passwordError" id="deactivation-password-error" class="invalid-feedback mb-0" role="alert">
          {{ passwordError }}
        </p>
      </div>

      <div class="form-check">
        <input id="deactivation-confirm" v-model="confirmed" class="form-check-input" type="checkbox" required :disabled="pending" />
        <label class="form-check-label" for="deactivation-confirm">회원 탈퇴에 동의해요.</label>
      </div>

      <div class="d-flex flex-wrap justify-content-end gap-2">
        <button class="btn btn-guide-outline" type="button" :disabled="pending" @click="dialog?.close()">취소</button>
        <button class="btn btn-guide-primary" type="submit" :disabled="pending || !password || !confirmed">
          {{ pending ? '처리 중…' : '회원 탈퇴' }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.deactivation-dialog {
  width: min(28rem, calc(100% - 2rem));
  max-height: calc(100% - 2rem);
  padding: clamp(1rem, 4vw, 1.5rem);
  color: var(--pdaero-ink);
  background: var(--pdaero-background);
  border: 1px solid var(--pdaero-border);
  border-radius: .875rem;
}

.deactivation-dialog::backdrop {
  background: color-mix(in srgb, var(--pdaero-ink), transparent 50%);
}
</style>
