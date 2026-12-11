<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRouter } from 'vue-router'

import { useAuthStore } from './stores/auth.js'

const auth = useAuthStore()
const router = useRouter()
const checkingSession = ref(true)
const signingOut = ref(false)
const logoutError = ref('')

onMounted(() => {
  auth.restoreSession()
    .catch(() => {})
    .finally(() => { checkingSession.value = false })
})

async function submitLogout() {
  if (signingOut.value) return

  signingOut.value = true
  logoutError.value = ''

  try {
    await auth.signOut()
  } catch {
    logoutError.value = '로그아웃 요청을 처리하지 못했어요. 다시 시도해 주세요.'
    return
  } finally {
    signingOut.value = false
  }

  await router.replace({ name: 'home' })
}
</script>
<template>
  <a class="visually-hidden-focusable" href="#main-content">본문으로 바로가기</a>
  <nav class="navbar site-header" aria-label="주 메뉴">
    <div class="site-header-inner">
      <RouterLink to="/" class="navbar-brand">P대로</RouterLink>
      <div class="header-menu d-flex flex-wrap gap-1">
        <RouterLink class="nav-link" to="/destinations">관광지</RouterLink>
        <RouterLink class="nav-link" to="/recommendations">맞춤 추천</RouterLink>
        <RouterLink class="nav-link" to="/favorites">내 찜</RouterLink>
        <RouterLink class="nav-link" :to="{ name: 'profile' }">마이페이지</RouterLink>
      </div>
      <div class="navbar-account">
        <template v-if="auth.account">
          <span class="text-secondary fw-semibold">{{ auth.account.nickname }}님</span>
          <button class="btn btn-guide-outline" type="button" :disabled="signingOut" @click="submitLogout">
            {{ signingOut ? '로그아웃 중…' : '로그아웃' }}
          </button>
        </template>
        <template v-else-if="!checkingSession">
          <RouterLink class="btn btn-guide-outline" :to="{ name: 'login' }">로그인</RouterLink>
          <RouterLink class="btn btn-guide-secondary" :to="{ name: 'signup' }">회원가입</RouterLink>
        </template>
      </div>
    </div>
  </nav>
  <main id="main-content">
    <p v-if="logoutError" class="container alert alert-danger mt-3" role="alert">{{ logoutError }}</p>
    <RouterView />
  </main>
  <footer class="container py-4 text-secondary small">P대로 · P들을 위한 여행가이드</footer>
</template>

<style scoped>
.site-header {
  padding: 0;
}

.site-header-inner {
  display: grid;
  width: 100%;
  min-height: 5rem;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: center;
  gap: 0.75rem;
  padding-inline: clamp(1rem, 4.9vw, 4.75rem) clamp(1rem, 2.93vw, 2.8125rem);
}

.site-header-inner .navbar-brand {
  justify-self: start;
  margin-right: 0;
}

.navbar-account {
  display: flex;
  min-height: 2.875rem;
  min-width: 0;
  align-items: center;
  justify-content: flex-end;
  gap: 0.75rem;
  overflow-wrap: anywhere;
}

.navbar-account .btn {
  --bs-btn-border-radius: 0.875rem;
  --bs-btn-font-size: 1.25rem;
  --bs-btn-font-weight: 700;
  --bs-btn-padding-y: 0.4375rem;
  --bs-btn-padding-x: 1.25rem;
  white-space: nowrap;
}

@media (max-width: 991.98px) {
  .site-header-inner {
    grid-template-columns: auto minmax(0, 1fr);
    gap: 0.5rem;
    padding-block: 0.625rem;
  }

  .header-menu {
    grid-column: 1 / -1;
    grid-row: 2;
  }

  .navbar-account .btn {
    --bs-btn-padding-x: 0.875rem;
  }
}
</style>
