<script setup>
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { onMounted, ref, watch } from 'vue'
import AppIcon from './components/AppIcon.vue'
import BrandLogo from './components/BrandLogo.vue'
import { useAuthStore } from './stores/auth.js'
const auth = useAuthStore()
const router = useRouter()
const checkingSession = ref(true)
const signingOut = ref(false)
const logoutError = ref('')
onMounted(() =>
  auth
    .restoreSession()
    .catch(() => {})
    .finally(() => {
      checkingSession.value = false
    }),
)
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
const menuOpen = ref(false)
const route = useRoute()
const exploreMenu = ref(null)
watch(
  () => route.fullPath,
  () => {
    menuOpen.value = false
    if (exploreMenu.value) exploreMenu.value.open = false
  },
)
</script>
<template>
  <a class="visually-hidden-focusable skip-link" href="#main-content"
    >본문으로 바로가기</a
  >
  <header class="site-header">
    <nav class="shell header-inner" aria-label="주 메뉴">
      <RouterLink to="/" class="brand-link" aria-label="P대로 홈"
        ><BrandLogo
      /></RouterLink>
      <button
        class="mobile-menu icon-button"
        aria-label="메뉴 열기"
        :aria-expanded="menuOpen"
        @click="menuOpen = !menuOpen"
      >
        <AppIcon name="menu" />
      </button>
      <div class="header-menu" :class="{ open: menuOpen }">
        <details ref="exploreMenu" class="explore-menu">
          <summary
            :class="{
              active: [
                'destinations',
                'recommendations',
                'favorites',
                'destination-detail',
                'assistant',
              ].includes(route.name),
            }"
          >
            여행 탐색 <AppIcon name="down" :size="17" />
          </summary>
          <div class="dropdown-panel">
            <RouterLink to="/destinations">관광지 탐색</RouterLink
            ><RouterLink to="/recommendations">맞춤 추천</RouterLink
            ><RouterLink to="/favorites">찜한 여행지</RouterLink>
            <RouterLink :to="{ name: 'assistant' }">여행 AI 대화</RouterLink>
          </div>
        </details>
        <RouterLink class="header-link" to="/trips">내 여행</RouterLink
        ><RouterLink class="header-link" to="/community">커뮤니티</RouterLink
        ><RouterLink class="header-link" :to="{ name: 'profile' }"
          >마이페이지</RouterLink
        >
      </div>
      <div class="header-actions">
        <RouterLink
          to="/destinations"
          class="icon-button"
          aria-label="관광지 검색"
          ><AppIcon name="search" :size="27" /></RouterLink
        ><span class="header-divider"></span
        ><template v-if="auth.account"
          ><span class="account-name">{{ auth.account.nickname }}님</span
          ><button
            class="btn btn-outline-secondary"
            :disabled="signingOut"
            @click="submitLogout"
          >
            {{ signingOut ? '로그아웃 중…' : '로그아웃' }}
          </button></template
        ><template v-else-if="!checkingSession"
          ><RouterLink to="/login" class="btn btn-outline-secondary"
            >로그인</RouterLink
          ><RouterLink to="/signup" class="btn btn-secondary"
            >회원가입</RouterLink
          ></template
        >
      </div>
    </nav>
  </header>
  <main id="main-content">
    <p v-if="logoutError" class="shell notice-panel" role="alert">
      {{ logoutError }}
    </p>
    <RouterView />
  </main>
  <footer class="shell site-footer">
    <BrandLogo /><span>P들을 위한 여행가이드</span>
  </footer>
</template>
