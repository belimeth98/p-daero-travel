<script setup>
import { computed, reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '../stores/auth.js'
import { tripPlaceEntry, tripPhaseQuery } from '../api/trips.js'
import { assistantQuery } from '../api/assistant.js'
import { catalogReturn } from '../api/catalogRoute.js'
import { writeBoard } from '../api/communityRoute.js'
import { privateLoginReturn } from '../api/authNavigation.js'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const loginDestination = computed(() => {
  const next = route.query.next
  const catalog = catalogReturn(route.query)
  if (catalog) return catalog
  const privateTarget = privateLoginReturn(route.query)
  if (privateTarget) return privateTarget
  if (typeof next === 'string' && /^\/(?:travel-analysis|trips\/\d+\/(?:analysis|ai-proposals))$/.test(next)) {
    return { path: next }
  }
  if (typeof next === 'string' && /^\/(?:users\/\d+|courses\/\d+|challenges(?:\/\d+)?)$/.test(next)) {
    const query = {}
    if (next.startsWith('/users/') && ['followers', 'following'].includes(route.query.tab)) query.tab = route.query.tab
    if (next === '/challenges' && ['JOINED', 'MINE'].includes(route.query.status)) query.status = route.query.status
    return { path: next, query }
  }
  if (next === '/community/new' && writeBoard(route.query.board_type)) {
    return { path: next, query: { board_type: route.query.board_type } }
  }
  if (typeof next === 'string' && /^\/community(?:\/new|\/\d+(?:\/edit)?)?$/.test(next)) {
    return { path: next }
  }
  if (next === 'account-security') return { name: 'account-security' }
  if (next === 'travel-settings') return { name: 'travel-settings' }
  if (next === 'transport') return { name: 'transport' }
  if (next === 'assistant') return { name: 'assistant', query: assistantQuery(route.query) }
  if (typeof next === 'string' && /^\/trips(?:\/new|\/\d+(?:\/(?:edit|manage))?)?$/.test(next)) {
    return { path: next, query: { ...tripPlaceEntry(route.query), ...tripPhaseQuery(route.query.phase) } }
  }
  if (next !== 'profile') return { name: 'home' }
  return { name: 'profile' }
})
const continueLabel = computed(() => {
  if (catalogReturn(route.query)) return '관광지 화면으로 돌아가기'
  if (loginDestination.value.path?.endsWith('analysis')) return '분석 화면으로 돌아가기'
  if (loginDestination.value.path?.startsWith('/users/')) return '공개 프로필로 가기'
  if (loginDestination.value.path?.startsWith('/challenges')) return '챌린지로 가기'
  if (loginDestination.value.path?.startsWith('/courses/')) return '공유 코스로 가기'
  if (loginDestination.value.path?.startsWith('/community')) return '커뮤니티로 가기'
  if (loginDestination.value.path) return '여행 화면으로 가기'
  if (['profile', 'account-security', 'travel-settings'].includes(loginDestination.value.name)) return '마이페이지로 가기'
  if (loginDestination.value.name === 'transport') return '교통편 검색으로 가기'
  if (loginDestination.value.name === 'assistant') return 'AI 대화로 가기'
  return '홈으로 가기'
})

const fields = [
  { name: 'username', label: '아이디', type: 'text', autocomplete: 'username', maxlength: 150 },
  { name: 'password', label: '비밀번호', type: 'password', autocomplete: 'current-password' },
]

const form = reactive({ username: '', password: '' })
const fieldErrors = ref({})
const errorMessage = ref('')
const pending = ref(false)

async function submitLogin() {
  if (pending.value) return

  pending.value = true
  fieldErrors.value = {}
  errorMessage.value = ''

  try {
    await auth.signIn({ username: form.username.trim(), password: form.password })
  } catch (error) {
    const issue = error.response?.data?.error
    fieldErrors.value = issue?.fields ?? {}

    if (error.response?.status === 401) {
      errorMessage.value = '아이디 또는 비밀번호를 확인해 주세요.'
    } else if (issue?.code === 'CSRF_FAILED') {
      errorMessage.value = '로그인 요청이 만료됐어요. 다시 시도해 주세요.'
    } else {
      errorMessage.value = fieldErrors.value.non_field_errors?.[0]
        ?? issue?.message
        ?? '로그인 요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.'
    }

    if (issue?.code === 'ALREADY_AUTHENTICATED') {
      form.password = ''
      await auth.restoreSession().catch(() => {})
    }
    return
  } finally {
    pending.value = false
  }

  form.password = ''
  if (route.name === 'login') await router.replace(loginDestination.value)
}
</script>

<template>
  <div class="auth-page">
    <section class="auth-card" aria-labelledby="login-title">
      <RouterLink class="auth-brand" :to="{ name: 'home' }" aria-label="P대로 홈">
        P대로
      </RouterLink>
      <h1 id="login-title">로그인</h1>
      <p v-if="route.query.session_check === 'expired' && !auth.account" class="alert alert-warning" role="alert">
        로그인 시간이 만료됐어요. 다시 로그인해 주세요.
      </p>
      <p v-if="route.query.session_check === 'failed'" class="alert alert-warning" role="alert">
        로그인 상태를 확인하지 못했어요. 잠시 후 다시 시도해 주세요.
      </p>

      <template v-if="auth.account">
        <p role="status"><strong>{{ auth.account.nickname }}</strong>님으로 로그인되어 있어요.</p>
        <RouterLink class="btn btn-guide-outline auth-button" :to="loginDestination">
          {{ continueLabel }}
        </RouterLink>
      </template>

      <template v-else>
        <form class="auth-form" :aria-busy="pending" @submit.prevent="submitLogin">
          <p v-if="errorMessage" class="alert alert-danger mb-0" role="alert">{{ errorMessage }}</p>

          <div v-for="field in fields" :key="field.name">
            <label class="form-label" :for="`login-${field.name}`">{{ field.label }}</label>
            <input
              :id="`login-${field.name}`"
              v-model="form[field.name]"
              class="form-control"
              :class="{ 'is-invalid': fieldErrors[field.name] }"
              :name="field.name"
              :type="field.type"
              :autocomplete="field.autocomplete"
              :maxlength="field.maxlength"
              :aria-invalid="fieldErrors[field.name] ? 'true' : undefined"
              :aria-describedby="fieldErrors[field.name] ? `login-${field.name}-error` : undefined"
              required
            />
            <ul
              v-if="fieldErrors[field.name]"
              :id="`login-${field.name}-error`"
              class="invalid-feedback list-unstyled mb-0"
            >
              <li v-for="message in fieldErrors[field.name]" :key="message">{{ message }}</li>
            </ul>
          </div>

          <button class="btn btn-guide-primary auth-button" type="submit" :disabled="pending">
            {{ pending ? '로그인 중…' : '로그인' }}
          </button>
        </form>

        <p class="auth-hint mb-0 mt-4">
          처음이신가요? <RouterLink class="link-dark fw-semibold" :to="{ name: 'signup' }">회원가입</RouterLink>
        </p>
      </template>
    </section>
  </div>
</template>
