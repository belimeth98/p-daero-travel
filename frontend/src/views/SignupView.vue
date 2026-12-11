<script setup>
import { reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'

import { signup } from '../api/accounts.js'

const fields = [
  { name: 'username', label: '아이디', type: 'text', autocomplete: 'username', maxlength: 150 },
  { name: 'nickname', label: '닉네임', type: 'text', autocomplete: 'nickname', maxlength: 50 },
  { name: 'password', label: '비밀번호', type: 'password', autocomplete: 'new-password', minlength: 8 },
  { name: 'email', label: '이메일', type: 'email', autocomplete: 'email', maxlength: 254, optional: true },
]

const form = reactive({ username: '', nickname: '', password: '', email: '' })
const fieldErrors = ref({})
const errorMessage = ref('')
const createdAccount = ref(null)
const pending = ref(false)

async function submitSignup() {
  if (pending.value) return

  pending.value = true
  fieldErrors.value = {}
  errorMessage.value = ''

  try {
    const { data } = await signup({
      username: form.username.trim(),
      nickname: form.nickname.trim(),
      password: form.password,
      email: form.email.trim(),
    })
    form.password = ''
    createdAccount.value = data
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
  <main class="signup-page">
    <section class="signup-card" aria-labelledby="signup-title">
      <RouterLink class="brand-link" :to="{ name: 'home' }" aria-label="P대로 홈">
        P대로
      </RouterLink>

      <template v-if="createdAccount">
        <div role="status">
          <h1 id="signup-title">가입이 완료됐어요</h1>
          <p class="success-details">
            <strong>{{ createdAccount.username }}</strong> 아이디를 만들었어요.
            로그인할 때 이 아이디를 사용해 주세요.
          </p>
        </div>
        <RouterLink class="btn signup-button" :to="{ name: 'home' }">
          홈으로 돌아가기
        </RouterLink>
      </template>

      <template v-else>
        <h1 id="signup-title">회원가입</h1>

        <form class="signup-form" :aria-busy="pending" @submit.prevent="submitSignup">
          <p v-if="errorMessage" class="alert alert-danger mb-0" role="alert">
            {{ errorMessage }}
          </p>

          <div v-for="field in fields" :key="field.name">
            <label class="form-label" :for="field.name">
              {{ field.label }}
              <span v-if="field.optional" class="field-hint">선택</span>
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
              :aria-invalid="fieldErrors[field.name] ? 'true' : undefined"
              :aria-describedby="[
                field.name === 'password' ? 'password-hint' : '',
                fieldErrors[field.name] ? field.name + '-error' : '',
              ].filter(Boolean).join(' ') || undefined"
            />
            <p v-if="field.name === 'password'" id="password-hint" class="field-hint mt-1 mb-0">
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

          <button class="btn signup-button" type="submit" :disabled="pending">
            {{ pending ? '가입 중…' : '가입하기' }}
          </button>
        </form>
      </template>
    </section>
  </main>
</template>

<style scoped>
.signup-page {
  display: grid;
  min-height: 100vh;
  place-items: center;
  padding: clamp(1rem, 4vw, 3rem);
  color: #253745;
  background: linear-gradient(150deg, #eef2f7, #f4f8ef);
  font-family: Pretendard, system-ui, sans-serif;
}

.signup-card {
  width: min(100%, 29rem);
  padding: clamp(1.25rem, 5vw, 2.5rem);
  background: #fff;
  border: 1px solid #d5dfe6;
  border-radius: 1.25rem;
  box-shadow: 0 1rem 3rem #2537450d;
}

.brand-link {
  display: inline-block;
  margin-bottom: 1.5rem;
  color: #4a606f;
  font-weight: 800;
  text-decoration: none;
}

.brand-link:hover {
  text-decoration: underline;
}

h1 {
  margin-bottom: 1.5rem;
  font-family: "SEBANG Gothic", Pretendard, system-ui, sans-serif;
  font-size: clamp(1.75rem, 5vw, 2.25rem);
  font-weight: 800;
  letter-spacing: -0.04em;
}

.signup-form {
  display: grid;
  gap: 1rem;
}

.form-label {
  margin-bottom: 0.375rem;
  font-weight: 600;
}

.form-control {
  min-height: 2.75rem;
  border-color: #8394a1;
}

.form-control:focus {
  border-color: #526b7b;
  box-shadow: 0 0 0 0.2rem #a1b5d86e;
}

.field-hint {
  color: #4e616f;
  font-size: 0.875rem;
  font-weight: 400;
}

.signup-button {
  --bs-btn-color: #fff;
  --bs-btn-bg: #405765;
  --bs-btn-border-color: #405765;
  --bs-btn-hover-color: #fff;
  --bs-btn-hover-bg: #304552;
  --bs-btn-hover-border-color: #304552;
  --bs-btn-focus-shadow-rgb: 101, 125, 147;
  --bs-btn-active-color: #fff;
  --bs-btn-active-bg: #304552;
  --bs-btn-active-border-color: #304552;
  --bs-btn-disabled-color: #fff;
  --bs-btn-disabled-bg: #405765;
  --bs-btn-disabled-border-color: #405765;
  margin-top: 0.5rem;
  padding: 0.625rem 1rem;
  font-weight: 650;
}

.success-details {
  margin-bottom: 1rem;
  overflow-wrap: anywhere;
}
</style>
