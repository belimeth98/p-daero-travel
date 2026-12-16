<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import AccountDeactivationDialog from '../components/AccountDeactivationDialog.vue'
import AppIcon from '../components/AppIcon.vue'
import TravelPreferences from '../components/TravelPreferences.vue'

import { useAuthStore } from '../stores/auth.js'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const draft = reactive({ nickname: '', email: '' })
const nicknameInput = ref(null)
const emailInput = ref(null)
const avatarInput = ref(null)
const deactivationDialog = ref(null)
const editingEmail = ref(false)
const loading = ref(true)
const saving = ref(false)
const savingAvatar = ref(false)
const avatarError = ref('')
const avatarMessage = ref('')
const unavailableAvatarUrl = ref('')
const loadError = ref('')
const saveError = ref('')
const saveMessage = ref('')
const fieldErrors = ref({})

const changes = computed(() => {
  if (!auth.account) return {}

  const patch = {}
  const nickname = draft.nickname.trim()
  const email = draft.email.trim()
  if (nickname !== auth.account.nickname) patch.nickname = nickname
  if (email !== auth.account.email) patch.email = email
  return patch
})
const hasChanges = computed(() => Object.keys(changes.value).length > 0)
const avatarUrl = computed(() => auth.account?.avatar_url)
const avatarAction = computed(() => avatarUrl.value ? '프로필 사진 변경' : '프로필 사진 등록')

function resetDraft() {
  draft.nickname = auth.account.nickname
  draft.email = auth.account.email
  editingEmail.value = false
  fieldErrors.value = {}
  saveError.value = ''
  saveMessage.value = ''
}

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

async function handleDeactivation() {
  if (route.name === 'profile') {
    await router.replace({ name: 'home', state: { accountDeactivated: true } })
  }
}

async function loadProfile() {
  loading.value = true
  loadError.value = ''

  try {
    await auth.restoreSession()
    if (auth.account) resetDraft()
    else await requireLogin()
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

async function editEmail() {
  editingEmail.value = true
  await nextTick()
  emailInput.value?.focus()
}

async function submitAvatar(event) {
  const input = event.currentTarget
  const file = input.files?.[0]
  input.value = ''
  if (!file || savingAvatar.value || saving.value) return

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

async function submitChanges() {
  if (saving.value || savingAvatar.value || !hasChanges.value) return

  saving.value = true
  fieldErrors.value = {}
  saveError.value = ''
  saveMessage.value = ''

  try {
    await auth.saveProfile(changes.value)
    if (auth.account) {
      resetDraft()
      saveMessage.value = '변경 사항을 저장했어요.'
    }
  } catch (error) {
    if (error.response?.status === 401 && !auth.account) {
      await requireLogin()
      return
    }

    const issue = error.response?.data?.error
    fieldErrors.value = issue?.fields ?? {}
    saveError.value = issue?.code === 'CSRF_FAILED'
      ? '저장 요청이 만료됐어요. 다시 시도해 주세요.'
      : issue?.message ?? '변경 사항을 저장하지 못했어요. 다시 시도해 주세요.'
  } finally {
    saving.value = false
  }
}

onMounted(loadProfile)
</script>

<template>
  <div class="profile-page">
    <aside class="profile-sidebar" aria-labelledby="mypage-title">
      <h2 id="mypage-title">마이페이지</h2>
      <nav class="profile-menu" aria-label="마이페이지 메뉴">
        <RouterLink v-if="auth.account" class="profile-menu-item" :to="'/users/' + auth.account.id">
          <AppIcon name="users" :size="22" />공개 프로필·팔로우
        </RouterLink>
        <RouterLink class="profile-menu-item" to="/travel-analysis">
          <AppIcon name="chart" :size="22" />여행 취향 분석
        </RouterLink>
        <RouterLink class="profile-menu-item" to="/challenges?status=JOINED">
          <AppIcon name="flag" :size="22" />내 챌린지
        </RouterLink>
        <RouterLink class="profile-menu-item" :to="{ name: 'profile' }">
          <span class="profile-icon profile-icon-person" aria-hidden="true"></span>
          프로필 관리
        </RouterLink>
        <a v-if="auth.account && !loading && !loadError" class="profile-menu-item" href="#profile-account">
          <span class="profile-icon profile-icon-lock" aria-hidden="true"></span>
          계정 및 보안
        </a>
        <a v-if="auth.account && !loading && !loadError" class="profile-menu-item" href="#travel-settings">
          <AppIcon name="settings" :size="22" aria-hidden="true" />
          여행 설정
        </a>
        <RouterLink class="profile-menu-item profile-saved-link" :to="{ name: 'favorites' }">
          <span class="profile-icon profile-icon-bookmark" aria-hidden="true"></span>
          저장한 여행지
        </RouterLink>
      </nav>
    </aside>

    <section class="profile-content" aria-labelledby="profile-title">
      <header class="profile-heading">
        <h1 id="profile-title">프로필 관리</h1>
        <p>내 계정 정보를 확인하고 수정할 수 있어요.</p>
      </header>

      <div v-if="loading" class="state-panel" role="status">내 정보를 불러오고 있어요…</div>
      <div v-else-if="loadError" class="state-panel">
        <p role="alert">{{ loadError }}</p>
        <button class="btn btn-guide-outline" type="button" @click="loadProfile">다시 시도</button>
      </div>

      <form v-else-if="auth.account" :aria-busy="saving" @submit.prevent="submitChanges">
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
              :disabled="saving || savingAvatar"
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
          <button class="btn btn-guide-outline profile-edit" type="button" :disabled="saving" @click="nicknameInput?.focus()">
            <span class="profile-icon profile-icon-pencil" aria-hidden="true"></span>
            프로필 수정
          </button>
        </section>

        <div class="profile-panels">
          <section class="profile-panel" aria-labelledby="basic-information-title">
            <h2 id="basic-information-title">
              <span class="profile-icon profile-icon-person" aria-hidden="true"></span>
              기본 정보
            </h2>
            <div class="profile-field">
              <label for="profile-nickname">닉네임</label>
              <div>
                <input
                  id="profile-nickname"
                  ref="nicknameInput"
                  v-model="draft.nickname"
                  class="form-control"
                  :class="{ 'is-invalid': fieldErrors.nickname }"
                  type="text"
                  autocomplete="nickname"
                  maxlength="50"
                  required
                  :disabled="saving"
                  :aria-invalid="fieldErrors.nickname ? 'true' : undefined"
                  :aria-describedby="fieldErrors.nickname ? 'profile-nickname-error' : undefined"
                />
                <p v-if="fieldErrors.nickname" id="profile-nickname-error" class="invalid-feedback">
                  {{ fieldErrors.nickname[0] }}
                </p>
              </div>
            </div>
          </section>

          <section id="profile-account" class="profile-panel" aria-labelledby="account-information-title">
            <h2 id="account-information-title">
              <span class="profile-icon profile-icon-lock" aria-hidden="true"></span>
              계정 정보
            </h2>
            <div class="profile-field profile-email-field">
              <label for="profile-email">이메일</label>
              <div>
                <input
                  id="profile-email"
                  ref="emailInput"
                  v-model="draft.email"
                  class="form-control"
                  :class="{ 'is-invalid': fieldErrors.email }"
                  type="email"
                  autocomplete="email"
                  maxlength="254"
                  :placeholder="editingEmail ? undefined : '등록된 이메일 없음'"
                  :readonly="!editingEmail"
                  :disabled="saving"
                  :aria-invalid="fieldErrors.email ? 'true' : undefined"
                  :aria-describedby="fieldErrors.email ? 'profile-email-error' : undefined"
                />
                <p v-if="fieldErrors.email" id="profile-email-error" class="invalid-feedback">
                  {{ fieldErrors.email[0] }}
                </p>
              </div>
              <button
                v-if="!editingEmail"
                class="btn btn-guide-outline btn-sm"
                type="button"
                aria-label="이메일 변경"
                :disabled="saving"
                @click="editEmail"
              >
                변경
              </button>
            </div>
            <div class="profile-field profile-deactivation-field">
              <strong>회원 탈퇴</strong>
              <p class="text-secondary small mb-0">탈퇴하면 계정이 비활성화돼요.</p>
              <button
                class="btn btn-guide-outline btn-sm deactivation-entry"
                type="button"
                aria-haspopup="dialog"
                :disabled="saving || savingAvatar"
                @click="deactivationDialog?.open()"
              >
                회원 탈퇴
              </button>
            </div>
          </section>
        </div>

        <p v-if="saveError" class="alert alert-danger mt-3 mb-0" role="alert">{{ saveError }}</p>
        <p v-if="saveMessage" class="profile-feedback mb-0" role="status">{{ saveMessage }}</p>

        <div class="profile-actions">
          <button class="btn btn-guide-outline" type="button" :disabled="saving || (!hasChanges && !editingEmail)" @click="resetDraft">
            취소
          </button>
          <button class="btn btn-guide-primary" type="submit" :disabled="saving || savingAvatar || !hasChanges">
            {{ saving ? '저장 중…' : '변경 사항 저장' }}
          </button>
        </div>
      </form>
      <AccountDeactivationDialog
        ref="deactivationDialog"
        @deactivated="handleDeactivation"
        @session-expired="requireLogin(false)"
      />
      <TravelPreferences v-if="auth.account && !loading && !loadError" @session-expired="handleTravelSessionExpiry" />
    </section>
  </div>
</template>

<style scoped>
.profile-page {
  display: grid;
  grid-template-columns: minmax(12rem, 15rem) minmax(0, 1fr);
  gap: clamp(1.25rem, 2.2vw, 2.125rem);
  max-width: 100rem;
  margin-inline: auto;
  padding: clamp(1.5rem, 2.7vw, 2.625rem) clamp(1rem, 2.8vw, 2.75rem);
}

.profile-sidebar {
  border-inline-end: 1px solid var(--pdaero-border);
  padding-inline-end: clamp(1rem, 1.4vw, 1.375rem);
}

.profile-sidebar h2, .profile-heading h1 {
  font-family: "SEBANG Gothic", Pretendard, system-ui, sans-serif;
  font-size: clamp(1.625rem, 2.2vw, 2.125rem);
}

.profile-sidebar h2 {
  margin: .5rem .5rem 2rem;
}

.profile-menu {
  display: grid;
  gap: .25rem;
}

.profile-menu-item {
  display: flex;
  align-items: center;
  gap: .875rem;
  padding: .75rem 1rem;
  border-radius: .625rem;
  color: var(--pdaero-ink);
  text-decoration: none;
}

.profile-menu-item:hover, .profile-menu-item.router-link-exact-active {
  background: var(--pdaero-accent);
}

.profile-menu-item.router-link-exact-active {
  font-weight: 700;
}

.profile-saved-link {
  margin-top: .75rem;
  border-top: 1px solid var(--pdaero-border);
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}

.profile-heading {
  margin-bottom: 1.5rem;
}

.profile-heading p, .profile-identity p {
  margin-bottom: 0;
  color: var(--pdaero-muted);
}

.profile-summary, .profile-panel {
  min-width: 0;
  border: 1px solid var(--pdaero-border);
  border-radius: .875rem;
}

.profile-summary {
  display: flex;
  align-items: center;
  gap: clamp(1rem, 2.8vw, 2.625rem);
  padding: 1.125rem clamp(1rem, 2.6vw, 2.5rem);
  background: color-mix(in srgb, var(--pdaero-background) 88%, var(--pdaero-border));
}

.profile-identity {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}

.profile-identity h2 {
  margin-bottom: .375rem;
  font-size: clamp(1.375rem, 2vw, 1.875rem);
}

.profile-avatar-control {
  position: relative;
  flex-shrink: 0;
}

.profile-avatar {
  display: grid;
  width: clamp(4.25rem, 8vw, 7.625rem);
  aspect-ratio: 1;
  place-items: center;
  border-radius: 50%;
  overflow: hidden;
  background: var(--pdaero-secondary);
}

.profile-avatar img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.profile-avatar-button {
  position: absolute;
  inset-inline-end: -.25rem;
  inset-block-end: .125rem;
  display: grid;
  width: clamp(2.25rem, 3.1vw, 2.875rem);
  aspect-ratio: 1;
  place-items: center;
  padding: 0;
  border: 2px solid var(--pdaero-background);
  border-radius: 50%;
  background: var(--pdaero-accent);
  color: var(--pdaero-ink);
}

.profile-avatar-button:hover:not(:disabled) { background: var(--pdaero-accent-secondary); }
.profile-avatar-button:disabled { opacity: .65; }

.profile-edit {
  display: inline-flex;
  align-items: center;
  gap: .5rem;
  white-space: nowrap;
}

.profile-panels {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: clamp(1rem, 1.8vw, 1.75rem);
  margin-top: 1.625rem;
}

.profile-panel {
  padding: 1rem clamp(1rem, 1.6vw, 1.5rem) 1.5rem;
}

.profile-panel h2 {
  display: flex;
  align-items: center;
  gap: .75rem;
  margin-bottom: 1rem;
  font-size: clamp(1.25rem, 1.65vw, 1.5rem);
}

.profile-field {
  display: grid;
  grid-template-columns: minmax(3.25rem, 24%) minmax(0, 1fr);
  align-items: baseline;
  gap: .75rem;
}

.profile-field label {
  font-weight: 600;
}

.profile-email-field:has(button) {
  grid-template-columns: minmax(3.25rem, 20%) minmax(0, 1fr) auto;
}

.profile-deactivation-field {
  grid-template-columns: minmax(3.25rem, 20%) minmax(0, 1fr) auto;
  padding-top: .75rem;
  border-top: 1px solid var(--pdaero-border);
}

.deactivation-entry {
  --bs-btn-bg: color-mix(in srgb, var(--pdaero-accent), var(--pdaero-background) 60%);
  white-space: nowrap;
}

.profile-email-field .form-control[readonly] {
  padding-inline: 0;
  border-color: transparent;
  text-overflow: ellipsis;
}

.profile-email-field .btn {
  min-width: 4rem;
  white-space: nowrap;
}

.profile-feedback {
  margin-top: 1rem;
  padding: .75rem 1rem;
  border-radius: .5rem;
  background: var(--pdaero-accent);
}

.profile-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: .875rem;
  margin-top: 1.5rem;
}

.profile-actions .btn {
  min-height: 2.75rem;
  min-width: 8rem;
  font-weight: 700;
}

.profile-actions .btn-guide-primary {
  min-width: 11rem;
}

.profile-icon {
  position: relative;
  display: inline-block;
  width: 1em;
  height: 1em;
  flex: none;
  font-size: 1.375rem;
  color: var(--pdaero-muted);
}

.profile-icon::before, .profile-icon::after {
  position: absolute;
  content: "";
}

.profile-icon-person::before {
  inset: 0 28% 56%;
  border: 2px solid;
  border-radius: 50%;
}

.profile-icon-person::after {
  inset: 52% 5% 0;
  border: 2px solid;
  border-radius: 1em 1em .15em .15em;
}

.profile-avatar .profile-icon-person {
  font-size: clamp(2.6rem, 5vw, 4.75rem);
  color: var(--pdaero-background);
}

.profile-avatar .profile-icon-person::before, .profile-avatar .profile-icon-person::after {
  border: 0;
  background: currentColor;
}

.profile-avatar .profile-icon-person::after {
  border-radius: 55% 55% 32% 32%;
}

.profile-icon-lock::before {
  inset: 0 24% 40%;
  border: 2px solid;
  border-radius: .4em .4em 0 0;
}

.profile-icon-lock::after {
  inset: 39% 9% 0;
  border: 2px solid;
  border-radius: .15em;
  background: var(--pdaero-background);
}

.profile-icon-bookmark::before, .profile-icon-bookmark::after {
  inset: 0 13%;
  background: currentColor;
  clip-path: polygon(0 0, 100% 0, 100% 100%, 50% 74%, 0 100%);
}

.profile-icon-bookmark::after {
  inset: 2px calc(13% + 2px) 4px;
  background: var(--pdaero-background);
}

.profile-icon-pencil::before {
  inset: 39% 1%;
  border: 2px solid;
  border-radius: .2em;
  transform: rotate(-45deg);
}

@media (max-width: 991.98px) {
  .profile-page { grid-template-columns: minmax(0, 1fr); }
  .profile-sidebar { border-inline-end: 0; border-bottom: 1px solid var(--pdaero-border); padding: 0 0 .75rem; }
  .profile-sidebar h2 { margin: 0 0 .75rem; }
  .profile-menu { display: flex; flex-wrap: wrap; }
  .profile-saved-link { margin-top: 0; border-top: 0; border-radius: .625rem; }
}

@media (max-width: 767.98px) {
  .profile-panels { grid-template-columns: minmax(0, 1fr); }
}

@media (max-width: 479.98px) {
  .profile-summary { flex-wrap: wrap; }
  .profile-edit { margin-inline-start: auto; }
  .profile-menu-item { padding-inline: .625rem; }
  .profile-deactivation-field { grid-template-columns: minmax(0, 1fr) auto; }
  .profile-deactivation-field p { grid-column: 1 / -1; grid-row: 2; }
  .profile-actions .btn { flex: 1; min-width: min-content; white-space: nowrap; }
}
</style>
