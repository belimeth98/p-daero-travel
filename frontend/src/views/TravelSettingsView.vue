<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import MyPageLayout from '../components/MyPageLayout.vue'
import TravelPreferences from '../components/TravelPreferences.vue'

import { useAuthStore } from '../stores/auth.js'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const loadError = ref('')

async function requireLogin() {
  if (route.name !== 'travel-settings') return
  await router.replace({ name: 'login', query: { next: 'travel-settings' } })
}

async function handleSessionExpiry() {
  auth.account = null
  await requireLogin()
}

async function loadAccount() {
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

onMounted(loadAccount)
</script>

<template>
  <MyPageLayout>
    <section class="profile-content profile-content-fixed" aria-labelledby="travel-settings-page-title">
      <header class="profile-heading">
        <h1 id="travel-settings-page-title">여행 설정</h1>
        <p>여행 일정을 만들 때 기본으로 쓸 값을 정해 둘 수 있어요.</p>
      </header>

      <div v-if="loading" class="state-panel" role="status">내 정보를 불러오고 있어요…</div>
      <div v-else-if="loadError" class="state-panel">
        <p role="alert">{{ loadError }}</p>
        <button class="btn btn-guide-outline" type="button" @click="loadAccount">다시 시도</button>
      </div>
      <TravelPreferences v-else-if="auth.account" @session-expired="handleSessionExpiry" />
    </section>
  </MyPageLayout>
</template>
