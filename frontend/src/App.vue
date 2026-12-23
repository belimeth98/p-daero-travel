<script setup>
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from './components/AppIcon.vue'
import AppSidebar from './components/AppSidebar.vue'
import BrandLogo from './components/BrandLogo.vue'
import BackToTop from './components/BackToTop.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import IntroLoader from './components/IntroLoader.vue'
import MemberAvatar from './components/MemberAvatar.vue'
import SceneFilters from './components/scenes/SceneFilters.vue'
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
const sidebarDrawer = ref(null)
const sidebarOpen = ref(false)

function openSidebar() {
  sidebarDrawer.value.showModal()
  sidebarOpen.value = true
}

function closeSidebar() {
  sidebarDrawer.value?.close()
  sidebarOpen.value = false
}

watch(
  () => route.fullPath,
  () => {
    menuOpen.value = false
    if (exploreMenu.value) exploreMenu.value.open = false
    closeSidebar()
  },
)

// 상단 메뉴 영역이 바뀔 때만 화면이 옆에서 밀려온다. 같은 영역 안에서는 다시 그리지 않는다.
const areaOrder = ['home', 'explore', 'travel', 'community', 'profile']
const area = computed(() => route.meta.area || route.name || 'home')
const paneClass = ref('')
const areaIndex = (value) => Math.max(areaOrder.indexOf(value.meta.area), 0)
const stopPaneWatch = router.afterEach((to, from, failure) => {
  // 첫 진입과 같은 영역 안의 이동은 움직이지 않는다.
  if (failure || !from.matched.length || (to.meta.area || to.name) === (from.meta.area || from.name)) return
  paneClass.value = areaIndex(to) >= areaIndex(from) ? 'pane-right' : 'pane-left'
})
onBeforeUnmount(stopPaneWatch)

const headerMenu = ref(null)
const underline = ref({ opacity: 0 })
async function placeUnderline() {
  await nextTick()
  const active = headerMenu.value?.querySelector('.header-link.active, .explore-menu summary.active')
  if (!active) {
    underline.value = { ...underline.value, opacity: 0 }
    return
  }
  const box = active.getBoundingClientRect()
  const menu = headerMenu.value.getBoundingClientRect()
  underline.value = { ...(underline.value.width ? {} : { transition: 'none' }), opacity: 1, width: `${box.width - 24}px`, transform: `translateX(${box.left - menu.left + 12}px)` }
}
watch(() => route.fullPath, placeUnderline)
const menuSize = new ResizeObserver(placeUnderline)
onMounted(() => {
  placeUnderline()
  document.fonts?.ready.then(placeUnderline)
  window.addEventListener('resize', placeUnderline)
  menuSize.observe(headerMenu.value)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', placeUnderline)
  menuSize.disconnect()
})
</script>
<template>
  <SceneFilters />
  <IntroLoader />
  <a class="visually-hidden-focusable skip-link" href="#main-content"
    >본문으로 바로가기</a
  >
  <header class="site-header">
    <nav class="shell header-inner" aria-label="주 메뉴">
      <RouterLink to="/" class="brand-link" aria-label="P대로 홈"
        ><BrandLogo
      /></RouterLink>
      <button
        v-if="route.meta.sidebarDrawer"
        type="button"
        class="icon-button sidebar-menu-toggle"
        aria-label="사이드 메뉴 열기"
        aria-haspopup="dialog"
        aria-controls="sidebar-drawer"
        :aria-expanded="sidebarOpen"
        @click="openSidebar"
      >
        <AppIcon name="menu" />
      </button>
      <button
        v-else
        type="button"
        class="mobile-menu icon-button"
        aria-label="메뉴 열기"
        aria-controls="primary-navigation"
        :aria-expanded="menuOpen"
        @click="menuOpen = !menuOpen"
      >
        <AppIcon name="menu" />
      </button>
      <div id="primary-navigation" ref="headerMenu" class="header-menu" :class="{ open: menuOpen }">
        <details ref="exploreMenu" class="explore-menu">
          <summary :class="{ active: route.meta.area === 'explore' }">
            여행 탐색 <AppIcon name="down" :size="17" />
          </summary>
          <div class="dropdown-panel">
            <RouterLink to="/destinations">관광지 탐색</RouterLink
            ><RouterLink to="/recommendations">맞춤 추천</RouterLink
            ><RouterLink v-if="auth.account" to="/favorites">찜한 여행지</RouterLink>
          </div>
        </details>
        <RouterLink class="header-link" :class="{ active: route.meta.area === 'travel' }" to="/trips">내 여행</RouterLink
        ><RouterLink class="header-link" :class="{ active: route.meta.area === 'community' }" to="/community">커뮤니티</RouterLink
        ><RouterLink class="header-link" :class="{ active: route.meta.area === 'profile' }" :to="{ name: 'profile' }"
          >마이페이지</RouterLink
        >
        <span class="header-underline" :style="underline" aria-hidden="true"></span>
      </div>
      <div class="header-actions">
        <RouterLink
          to="/destinations"
          class="icon-button"
          aria-label="관광지 검색"
          ><AppIcon name="search" :size="27" /></RouterLink
        ><span class="header-divider"></span
        ><template v-if="auth.account"
          ><MemberAvatar :src="auth.account.avatar_url" :size="32" /><span class="account-name">{{ auth.account.nickname }}님</span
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
  <dialog v-if="route.meta.sidebarDrawer" id="sidebar-drawer" ref="sidebarDrawer" class="sidebar-drawer"
    aria-labelledby="sidebar-drawer-title" @close="sidebarOpen = false" @click.self="closeSidebar">
    <div class="d-flex align-items-center justify-content-between gap-2 mb-3">
      <h2 id="sidebar-drawer-title" class="h5 mb-0">{{ route.meta.sidebar === 'auth' ? '계정 메뉴' : '빠른 메뉴' }}</h2>
      <button type="button" class="icon-button" aria-label="사이드 메뉴 닫기" autofocus @click="closeSidebar"><AppIcon name="close" /></button>
    </div>
    <AppSidebar :section="route.meta.sidebar" @navigate="closeSidebar" />
  </dialog>
  <main id="main-content">
    <p v-if="logoutError" class="shell notice-panel" role="alert">
      {{ logoutError }}
    </p>
    <RouterView v-slot="{ Component }">
      <div :key="area" :class="paneClass">
        <div v-if="route.meta.sidebar && !route.meta.sidebarDrawer" class="workspace shell route-layout">
          <AppSidebar :section="route.meta.sidebar" />
          <div class="workspace-main route-content"><component :is="Component" /></div>
        </div>
        <component :is="Component" v-else />
      </div>
    </RouterView>
  </main>
  <BackToTop v-if="!$route.meta.hideBackToTop" />
  <ConfirmDialog />
  <footer class="shell site-footer">
    <BrandLogo /><span>P들을 위한 여행가이드</span>
  </footer>
</template>
