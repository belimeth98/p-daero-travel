<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import AppIcon from '../components/AppIcon.vue'
import MyPageLayout from '../components/MyPageLayout.vue'
import TravelPreferences from '../components/TravelPreferences.vue'

import { useAuthStore } from '../stores/auth.js'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const avatarInput = ref(null)
const loading = ref(true)
const savingAvatar = ref(false)
const avatarError = ref('')
const avatarMessage = ref('')
const unavailableAvatarUrl = ref('')
const loadError = ref('')

const avatarUrl = computed(() => auth.account?.avatar_url)
const avatarAction = computed(() => avatarUrl.value ? '프로필 사진 변경' : '프로필 사진 등록')

async function requireLogin(travelSettings = route.hash === '#travel-settings') {
  if (route.name !== 'profile') return

  const query = { next: 'profile' }
  if (travelSettings) query.section = 'travel-settings'
  await router.replace({ name: 'login', query })
}

async function handleTravelSessionExpiry() {
  if (route.name !== 'profile') return
  auth.account = null
  await requireLogin(true)
}

async function loadProfile() {
  loading.value = true
  loadError.value = ''

  try {
    await auth.restoreSession()
    if (!auth.account) await requireLogin()
  } catch {
    loadError.value = '내 정보를 불러오지 못했어요. 다시 시도해 주세요.'
  } finally {
    loading.value = false
  }

  if (auth.account && !loadError.value && route.hash === '#travel-settings') {
    await nextTick()
    document.getElementById('travel-settings')?.scrollIntoView()
  }
}

async function submitAvatar(event) {
  const input = event.currentTarget
  const file = input.files?.[0]
  input.value = ''
  if (!file || savingAvatar.value) return

  avatarError.value = ''
  avatarMessage.value = ''
  if (file.size > 5 * 1024 * 1024) {
    avatarError.value = '프로필 사진은 5 MiB 이하여야 해요.'
    return
  }

  savingAvatar.value = true
  try {
    await auth.saveAvatar(file)
    unavailableAvatarUrl.value = ''
    avatarMessage.value = '프로필 사진을 저장했어요.'
  } catch (error) {
    const status = error.response?.status
    const issue = error.response?.data?.error

    if (status === 401 && !auth.account) {
      await requireLogin(false)
      return
    }

    if (status === 409) {
      await auth.restoreSession().catch(() => {})
      if (!auth.account) {
        await requireLogin(false)
        return
      }
      avatarError.value = '다른 곳에서 프로필 사진이 변경됐어요. 다시 선택해 주세요.'
    } else {
      avatarError.value = issue?.fields?.avatar?.[0]
        ?? (issue?.code === 'CSRF_FAILED'
          ? '사진 저장 요청이 만료됐어요. 다시 선택해 주세요.'
          : '프로필 사진을 저장하지 못했어요. 다시 시도해 주세요.')
    }
  } finally {
    savingAvatar.value = false
  }
}

onMounted(loadProfile)
</script>

<template>
  <MyPageLayout>
    <section class="profile-content" aria-labelledby="profile-title">
      <header class="profile-heading">
        <h1 id="profile-title">프로필 관리</h1>
        <p>프로필 사진과 여행 설정을 관리할 수 있어요.</p>
      </header>

      <div v-if="loading" class="state-panel" role="status">내 정보를 불러오고 있어요…</div>
      <div v-else-if="loadError" class="state-panel">
        <p role="alert">{{ loadError }}</p>
        <button class="btn btn-guide-outline" type="button" @click="loadProfile">다시 시도</button>
      </div>

      <template v-else-if="auth.account">
        <section class="profile-summary" aria-labelledby="profile-name">
          <div class="profile-avatar-control" :aria-busy="savingAvatar">
            <span class="profile-avatar">
              <img
                v-if="avatarUrl && avatarUrl !== unavailableAvatarUrl"
                :key="avatarUrl"
                :src="avatarUrl"
                alt="프로필 사진"
                @error="unavailableAvatarUrl = $event.currentTarget.getAttribute('src')"
              />
              <span v-else class="profile-icon profile-icon-person" aria-hidden="true"></span>
            </span>
            <input ref="avatarInput" type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" hidden @change="submitAvatar" />
            <button
              class="profile-avatar-button"
              type="button"
              :aria-label="avatarAction"
              :title="avatarAction"
              aria-describedby="profile-avatar-formats"
              :disabled="savingAvatar"
              @click="avatarInput?.click()"
            >
              <AppIcon name="camera" :size="22" />
            </button>
            <span id="profile-avatar-formats" class="visually-hidden">JPEG, PNG 또는 WebP 정지 이미지, 최대 5 MiB</span>
          </div>
          <div class="profile-identity">
            <h2 id="profile-name">{{ auth.account.nickname }}</h2>
            <p class="mb-0">아이디 {{ auth.account.username }}</p>
            <p v-if="avatarError" class="small text-danger mt-2" role="alert">{{ avatarError }}</p>
            <p v-else-if="savingAvatar || avatarMessage" class="small mt-2" role="status">
              {{ savingAvatar ? '프로필 사진을 저장하고 있어요…' : avatarMessage }}
            </p>
          </div>
          <RouterLink class="btn btn-guide-outline profile-edit" :to="{ name: 'account-security' }">
            <span class="profile-icon profile-icon-pencil" aria-hidden="true"></span>
            닉네임·계정 관리
          </RouterLink>
        </section>
      </template>
      <TravelPreferences v-if="auth.account && !loading && !loadError" @session-expired="handleTravelSessionExpiry" />
    </section>
  </MyPageLayout>
</template>
