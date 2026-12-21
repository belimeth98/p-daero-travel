<script setup>
import { nextTick, reactive, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import { signup } from '../api/accounts.js'

const fields = [
  { name: 'username', label: '아이디', type: 'text', autocomplete: 'username', maxlength: 150 },
  { name: 'nickname', label: '닉네임', type: 'text', autocomplete: 'nickname', maxlength: 50 },
  { name: 'password', label: '비밀번호', type: 'password', autocomplete: 'new-password', minlength: 8 },
  { name: 'passwordConfirm', label: '비밀번호 확인', type: 'password', autocomplete: 'new-password' },
  { name: 'email', label: '이메일', type: 'email', autocomplete: 'email', maxlength: 254, optional: true },
]

const router = useRouter()
const signupForm = ref(null)
const successDialog = ref(null)
const form = reactive({ username: '', nickname: '', password: '', passwordConfirm: '', email: '' })
const fieldErrors = ref({})
const errorMessage = ref('')
const createdAccount = ref(null)
const pending = ref(false)

function validatePasswordConfirmation() {
  const message = !form.passwordConfirm
    ? '비밀번호를 한 번 더 입력해 주세요.'
    : form.password !== form.passwordConfirm
      ? '비밀번호가 일치하지 않아요.'
      : ''

  if (message) fieldErrors.value.passwordConfirm = [message]
  else delete fieldErrors.value.passwordConfirm
  return !message
}

watch(() => [form.password, form.passwordConfirm], () => {
  if (fieldErrors.value.passwordConfirm) validatePasswordConfirmation()
})

function goHome() {
  if (createdAccount.value) router.replace({ name: 'home' })
}

async function submitSignup() {
  if (pending.value || createdAccount.value) return

  fieldErrors.value = {}
  errorMessage.value = ''

  if (!validatePasswordConfirmation()) {
    await nextTick()
    signupForm.value?.elements.namedItem('passwordConfirm')?.focus()
    return
  }

  pending.value = true

  try {
    const { data } = await signup({
      username: form.username.trim(),
      nickname: form.nickname.trim(),
      password: form.password,
      email: form.email.trim(),
    })
    form.password = ''
    form.passwordConfirm = ''
    createdAccount.value = data
    await nextTick()
    successDialog.value.showModal()
  } catch (error) {
    const issue = error.response?.data?.error
    fieldErrors.value = issue?.fields ?? {}
    errorMessage.value = fieldErrors.value.non_field_errors?.[0]
      ?? issue?.message
      ?? '가입 요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.'
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <div class="auth-page">
    <section class="auth-card" aria-labelledby="signup-title">
      <RouterLink class="auth-brand" :to="{ name: 'home' }" aria-label="P대로 홈">
        P대로
      </RouterLink>

      <h1 id="signup-title">회원가입</h1>

      <form ref="signupForm" class="auth-form" :aria-busy="pending" @submit.prevent="submitSignup">
        <p v-if="errorMessage" class="alert alert-danger mb-0" role="alert">
          {{ errorMessage }}
        </p>

        <div v-for="field in fields" :key="field.name">
          <label class="form-label" :for="field.name">
            {{ field.label }}
            <span v-if="field.optional" class="auth-hint">선택</span>
          </label>
          <input
            :id="field.name"
            v-model="form[field.name]"
            class="form-control"
            :class="{ 'is-invalid': fieldErrors[field.name] }"
            :name="field.name"
            :type="field.type"
            :autocomplete="field.autocomplete"
            :maxlength="field.maxlength"
            :minlength="field.minlength"
            :required="!field.optional"
            :disabled="pending || Boolean(createdAccount)"
            :aria-invalid="fieldErrors[field.name] ? 'true' : undefined"
            :aria-describedby="[
              field.name === 'password' ? 'password-hint' : '',
              fieldErrors[field.name] ? field.name + '-error' : '',
            ].filter(Boolean).join(' ') || undefined"
          />
          <p v-if="field.name === 'password'" id="password-hint" class="auth-hint mt-1 mb-0">
            8자 이상을 입력해 주세요.
          </p>
          <ul
            v-if="fieldErrors[field.name]"
            :id="field.name + '-error'"
            class="invalid-feedback list-unstyled mb-0"
          >
            <li v-for="message in fieldErrors[field.name]" :key="message">{{ message }}</li>
          </ul>
        </div>

        <button class="btn btn-guide-primary auth-button" type="submit" :disabled="pending || Boolean(createdAccount)">
          {{ pending ? '가입 중…' : '가입하기' }}
        </button>
      </form>

      <p class="auth-hint mb-0 mt-4">
        이미 계정이 있나요? <RouterLink class="link-dark fw-semibold" :to="{ name: 'login' }">로그인</RouterLink>
      </p>
    </section>

    <dialog
      ref="successDialog"
      class="signup-success-dialog"
      aria-labelledby="signup-success-title"
      aria-describedby="signup-success-description"
      @close="goHome"
    >
      <h2 id="signup-success-title" class="h4">가입이 완료됐어요</h2>
      <p id="signup-success-description">
        <strong>{{ createdAccount?.username }}</strong> 아이디를 만들었어요.
        홈에서 로그인하고 여행을 시작해 보세요.
      </p>
      <form method="dialog" class="d-grid">
        <button class="btn btn-guide-primary auth-button" type="submit" autofocus>
          확인하고 홈으로 가기
        </button>
      </form>
    </dialog>
  </div>
</template>

<style scoped>
.signup-success-dialog {
  width: min(28rem, calc(100% - 2rem));
  max-height: calc(100% - 2rem);
  padding: clamp(1rem, 4vw, 1.5rem);
  color: var(--pdaero-ink);
  background: var(--pdaero-background);
  border: 1px solid var(--pdaero-border);
  border-radius: .875rem;
  overflow-wrap: anywhere;
}

.signup-success-dialog::backdrop {
  background: color-mix(in srgb, var(--pdaero-ink), transparent 50%);
}
</style>
