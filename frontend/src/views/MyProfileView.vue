<script setup>
import { confirmAction } from '../api/confirm.js'
import defaultAvatar from '../assets/default-avatar.webp'
import SceneBanner from '../components/scenes/SceneBanner.vue'
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import AppIcon from '../components/AppIcon.vue'
import ProfileActivity from '../components/ProfileActivity.vue'
import MyPageLayout from '../components/MyPageLayout.vue'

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
const counts = ref(null)

const avatarUrl = computed(() => auth.account?.avatar_url)
// A photo is not replaced in place: it is deleted first, then a new one is registered.
const avatarAction = computed(() => avatarUrl.value ? '프로필 사진 삭제' : '프로필 사진 등록')

async function requireLogin() {
  if (route.name !== 'profile') return
  await router.replace({ name: 'login', query: { next: 'profile' } })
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
      await requireLogin()
      return
    }

    if (status === 409) {
      await auth.restoreSession().catch(() => {})
      if (!auth.account) {
        await requireLogin()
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

async function removeAvatar() {
  if (savingAvatar.value || !await confirmAction('프로필 사진을 삭제할까요?')) return

  avatarError.value = ''
  avatarMessage.value = ''
  savingAvatar.value = true
  try {
    await auth.removeAvatar()
    unavailableAvatarUrl.value = ''
    avatarMessage.value = '프로필 사진을 삭제했어요.'
  } catch (error) {
    const status = error.response?.status

    if (status === 401 && !auth.account) {
      await requireLogin()
      return
    }

    if (status === 409) {
      await auth.restoreSession().catch(() => {})
      if (!auth.account) {
        await requireLogin()
        return
      }
      avatarError.value = '다른 곳에서 프로필 사진이 변경됐어요. 다시 시도해 주세요.'
    } else {
      avatarError.value = error.response?.data?.error?.code === 'CSRF_FAILED'
        ? '사진 삭제 요청이 만료됐어요. 다시 시도해 주세요.'
        : '프로필 사진을 삭제하지 못했어요. 다시 시도해 주세요.'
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
        <p>프로필 사진을 관리할 수 있어요.</p>
        <SceneBanner variant="profile" />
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
              <img v-else :src="defaultAvatar" alt="" />
            </span>
            <input ref="avatarInput" type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" hidden @change="submitAvatar" />
            <button
              class="profile-avatar-button"
              :class="{ 'is-delete': avatarUrl }"
              type="button"
              :aria-label="avatarAction"
              :title="avatarAction"
              :aria-describedby="avatarUrl ? undefined : 'profile-avatar-formats'"
              :disabled="savingAvatar"
              @click="avatarUrl ? removeAvatar() : avatarInput?.click()"
            >
              <AppIcon :name="avatarUrl ? 'trash' : 'camera'" :size="22" />
            </button>
            <span id="profile-avatar-formats" class="visually-hidden">JPEG, PNG 또는 WebP 정지 이미지, 최대 5 MiB</span>
          </div>
          <div class="profile-identity">
            <h2 id="profile-name">{{ auth.account.nickname }}</h2>
            <p class="mb-0">아이디 {{ auth.account.username }}</p>
            <p v-if="counts" class="mb-0 mt-1">팔로워 {{ counts.follower_count }}명 · 팔로잉 {{ counts.following_count }}명</p>
            <p v-if="avatarError" class="small text-danger mt-2" role="alert">{{ avatarError }}</p>
            <p v-else-if="savingAvatar || avatarMessage" class="small mt-2" role="status">
              {{ savingAvatar ? '프로필 사진을 처리하고 있어요…' : avatarMessage }}
            </p>
          </div>
          <RouterLink class="btn btn-guide-outline profile-edit" :to="{ name: 'account-security' }">
            <span class="profile-icon profile-icon-pencil" aria-hidden="true"></span>
            닉네임·계정 관리
          </RouterLink>
        </section>
      </template>
      <ProfileActivity v-if="auth.account && !loading && !loadError" :user-id="auth.account.id" @counts="counts = $event" />
    </section>
  </MyPageLayout>
</template>
