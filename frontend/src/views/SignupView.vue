<script setup>
import { nextTick, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { checkNickname, checkUsername } from '../api/accounts.js'
import { useAuthStore } from '../stores/auth.js'

const fields = [
  { name: 'username', label: '아이디', type: 'text', autocomplete: 'username', maxlength: 150 },
  { name: 'nickname', label: '닉네임', type: 'text', autocomplete: 'nickname', maxlength: 50 },
  { name: 'password', label: '비밀번호', type: 'password', autocomplete: 'new-password', minlength: 8 },
  { name: 'passwordConfirm', label: '비밀번호 확인', type: 'password', autocomplete: 'new-password' },
  { name: 'email', label: '이메일', type: 'email', autocomplete: 'email', maxlength: 254, optional: true },
]

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const signupForm = ref(null)
const form = reactive({ username: '', nickname: '', password: '', passwordConfirm: '', email: '' })
const fieldErrors = ref({})
const errorMessage = ref('')
const createdAccount = ref(null)
const pending = ref(false)

// Fields that can be checked for duplicates before signing up.
const duplicateChecks = {
  username: { request: checkUsername, label: '아이디', available: '사용할 수 있는 아이디예요.', taken: '이미 사용 중인 아이디예요.' },
  nickname: { request: checkNickname, label: '닉네임', available: '사용할 수 있는 닉네임이에요.', taken: '이미 사용 중인 닉네임이에요.' },
}
const checkState = reactive({ username: '', nickname: '' }) // '', 'checking', 'available'

// A result belongs to the text that was checked.
for (const name of Object.keys(duplicateChecks)) {
  watch(() => form[name], () => {
    checkState[name] = ''
    delete fieldErrors.value[name]
  })
}

async function checkDuplicate(name) {
  const { request, label, taken } = duplicateChecks[name]
  const value = form[name].trim()
  delete fieldErrors.value[name]
  if (!value) return

  checkState[name] = 'checking'
  const stale = () => form[name].trim() !== value
  try {
    const { data } = await request(value)
    if (stale()) return
    checkState[name] = data.available ? 'available' : ''
    if (!data.available) fieldErrors.value[name] = [taken]
  } catch (error) {
    if (stale()) return
    checkState[name] = ''
    const status = error.response?.status
    fieldErrors.value[name] = error.response?.data?.error?.fields?.[name]
      ?? [status === 429
        ? '확인 요청이 많아요. 잠시 후 다시 시도해 주세요.'
        : `${label} 중복 확인을 하지 못했어요. 잠시 후 다시 시도해 주세요.`]
  }
}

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

watch(() => form.password, () => { delete fieldErrors.value.password })

watch(() => [form.password, form.passwordConfirm], () => {
  if (fieldErrors.value.passwordConfirm) validatePasswordConfirmation()
})

async function submitSignup() {
  if (pending.value || createdAccount.value) return

  fieldErrors.value = {}
  errorMessage.value = ''
  checkState.username = ''
  checkState.nickname = ''

  const longEnough = form.password.length >= 8
  if (!longEnough) fieldErrors.value.password = ['비밀번호는 8자 이상이어야 해요.']
  const confirmed = validatePasswordConfirmation()
  if (!longEnough || !confirmed) {
    await nextTick()
    signupForm.value?.elements.namedItem(longEnough ? 'passwordConfirm' : 'password')?.focus()
    return
  }

  pending.value = true

  try {
    const data = await auth.signUp({
      username: form.username.trim(),
      nickname: form.nickname.trim(),
      password: form.password,
      email: form.email.trim(),
    })
    form.password = ''
    form.passwordConfirm = ''
    createdAccount.value = data
    if (route.name === 'signup') await router.replace({ name: 'home' })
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
          <div :class="{ 'd-flex gap-2': duplicateChecks[field.name] }">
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
          <button
            v-if="duplicateChecks[field.name]"
            type="button"
            class="btn btn-guide-outline flex-shrink-0"
            :aria-label="`${field.label} 중복확인`"
            :disabled="pending || Boolean(createdAccount) || checkState[field.name] === 'checking' || !form[field.name].trim()"
            @click="checkDuplicate(field.name)"
          >
            {{ checkState[field.name] === 'checking' ? '확인 중…' : '중복확인' }}
          </button>
          </div>
          <p v-if="duplicateChecks[field.name]" class="text-success small mt-1 mb-0" role="status">
            {{ checkState[field.name] === 'available' ? duplicateChecks[field.name].available : '' }}
          </p>
          <p v-if="field.name === 'password'" id="password-hint" class="auth-hint mt-1 mb-0">
            8자 이상을 입력해 주세요.
          </p>
          <ul
            v-if="fieldErrors[field.name]"
            :id="field.name + '-error'"
            class="invalid-feedback d-block list-unstyled mb-0"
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

  </div>
</template>
