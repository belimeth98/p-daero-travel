<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AccountDeactivationDialog from '../components/AccountDeactivationDialog.vue'
import MyPageLayout from '../components/MyPageLayout.vue'

import { useAuthStore } from '../stores/auth.js'
import { checkNickname } from '../api/accounts.js'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const draft = reactive({ nickname: '', email: '' })
const nicknameInput = ref(null)
const emailInput = ref(null)
const deactivationDialog = ref(null)
const editingEmail = ref(false)
const loading = ref(true)
const saving = ref(false)
const loadError = ref('')
const saveError = ref('')
const saveMessage = ref('')
const fieldErrors = ref({})
const passwordOpen = ref(false)
const passwordDraft = reactive({ current: '', next: '', confirm: '' })
const passwordSaving = ref(false)
const passwordErrors = ref({})
const passwordError = ref('')
const passwordMessage = ref('')
const currentPasswordInput = ref(null)
const passwordMismatch = computed(() => !!passwordDraft.confirm && passwordDraft.next !== passwordDraft.confirm)
const canChangePassword = computed(() => !!passwordDraft.current && !!passwordDraft.next
  && passwordDraft.next === passwordDraft.confirm && !passwordSaving.value && !saving.value)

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

const nicknameCheck = ref('') // '', 'checking', 'available'
const nicknameChanged = computed(() => !!draft.nickname.trim() && draft.nickname.trim() !== auth.account?.nickname)

// A result belongs to the text that was checked.
watch(() => draft.nickname, () => {
  nicknameCheck.value = ''
  delete fieldErrors.value.nickname
})

async function checkDuplicate() {
  if (!nicknameChanged.value || nicknameCheck.value === 'checking') return
  const value = draft.nickname.trim()
  const stale = () => draft.nickname.trim() !== value
  delete fieldErrors.value.nickname
  nicknameCheck.value = 'checking'
  try {
    const { data } = await checkNickname(value)
    if (stale()) return
    nicknameCheck.value = data.available ? 'available' : ''
    if (!data.available) fieldErrors.value.nickname = ['이미 사용 중인 닉네임이에요.']
  } catch (error) {
    if (stale()) return
    nicknameCheck.value = ''
    fieldErrors.value.nickname = error.response?.data?.error?.fields?.nickname
      ?? [error.response?.status === 429
        ? '확인 요청이 많아요. 잠시 후 다시 시도해 주세요.'
        : '닉네임 중복 확인을 하지 못했어요. 잠시 후 다시 시도해 주세요.']
  }
}

function resetDraft() {
  draft.nickname = auth.account.nickname
  draft.email = auth.account.email
  editingEmail.value = false
  nicknameCheck.value = ''
  fieldErrors.value = {}
  saveError.value = ''
  saveMessage.value = ''
}

async function requireLogin() {
  if (route.name !== 'account-security') return
  await router.replace({ name: 'login', query: { next: 'account-security' } })
}

async function handleDeactivation() {
  if (route.name === 'account-security') {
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
}

async function openPassword() {
  passwordMessage.value = ''
  passwordOpen.value = true
  await nextTick()
  currentPasswordInput.value?.focus()
}

function closePassword() {
  passwordOpen.value = false
  Object.assign(passwordDraft, { current: '', next: '', confirm: '' })
  passwordErrors.value = {}
  passwordError.value = ''
}

async function submitPassword() {
  if (!canChangePassword.value) return
  passwordSaving.value = true
  passwordErrors.value = {}
  passwordError.value = ''
  passwordMessage.value = ''
  try {
    await auth.changePassword(passwordDraft.current, passwordDraft.next)
    closePassword()
    passwordMessage.value = '비밀번호를 변경했어요. 다른 기기에서는 다시 로그인해야 해요.'
  } catch (error) {
    if (error.response?.status === 401 && !auth.account) {
      await requireLogin()
      return
    }
    const fields = error.response?.data?.error?.fields ?? {}
    passwordErrors.value = fields
    if (!fields.current_password && !fields.new_password) {
      passwordError.value = error.response?.status === 409
        ? '다른 곳에서 비밀번호가 바뀌었어요. 다시 시도해 주세요.'
        : '비밀번호를 변경하지 못했어요. 다시 시도해 주세요.'
    }
  } finally {
    passwordSaving.value = false
  }
}

async function editEmail() {
  editingEmail.value = true
  await nextTick()
  emailInput.value?.focus()
}

async function submitChanges() {
  if (saving.value || !hasChanges.value) return

  saving.value = true
  nicknameCheck.value = ''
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
  <MyPageLayout>
    <section class="profile-content profile-content-fixed" aria-labelledby="security-title">
      <header class="profile-heading">
        <h1 id="security-title">계정 및 보안</h1>
        <p>닉네임·이메일·비밀번호를 관리하고 회원 탈퇴를 할 수 있어요.</p>
      </header>

      <div v-if="loading" class="state-panel" role="status">내 정보를 불러오고 있어요…</div>
      <div v-else-if="loadError" class="state-panel">
        <p role="alert">{{ loadError }}</p>
        <button class="btn btn-guide-outline" type="button" @click="loadProfile">다시 시도</button>
      </div>

      <form v-else-if="auth.account" :aria-busy="saving" @submit.prevent="submitChanges">
        <section id="profile-account" class="profile-panel profile-account-panel" aria-labelledby="account-information-title">
          <h2 id="account-information-title">
            <span class="profile-icon profile-icon-lock" aria-hidden="true"></span>
            계정 정보
          </h2>
          <div class="profile-field">
            <label for="profile-nickname">닉네임</label>
            <div>
              <div class="d-flex gap-2">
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
              <button
                class="btn btn-guide-outline btn-sm flex-shrink-0"
                type="button"
                aria-label="닉네임 중복확인"
                :disabled="saving || nicknameCheck === 'checking' || !nicknameChanged"
                @click="checkDuplicate"
              >
                {{ nicknameCheck === 'checking' ? '확인 중…' : '중복확인' }}
              </button>
              </div>
              <p v-if="fieldErrors.nickname" id="profile-nickname-error" class="invalid-feedback d-block" role="alert">
                {{ fieldErrors.nickname[0] }}
              </p>
              <p v-else-if="nicknameCheck === 'available'" class="small text-success mb-0 mt-1" role="status">
                사용할 수 있는 닉네임이에요.
              </p>
            </div>
          </div>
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
          <div class="profile-field profile-password-field" :class="{ 'profile-password-open': passwordOpen }">
            <strong>비밀번호</strong>
            <p v-if="!passwordOpen" class="text-secondary small mb-0">{{ passwordMessage || '주기적으로 바꾸면 계정을 더 안전하게 지킬 수 있어요.' }}</p>
            <button
              v-if="!passwordOpen"
              class="btn btn-guide-outline btn-sm"
              type="button"
              aria-label="비밀번호 변경"
              :disabled="saving"
              @click="openPassword"
            >
              변경
            </button>
            <div v-else class="profile-password-form" @keydown.enter.prevent="submitPassword">
              <label for="password-current">현재 비밀번호</label>
              <input id="password-current" ref="currentPasswordInput" v-model="passwordDraft.current" class="form-control"
                :class="{ 'is-invalid': passwordErrors.current_password }" type="password" autocomplete="current-password"
                :disabled="passwordSaving" />
              <p v-if="passwordErrors.current_password" class="invalid-feedback d-block">{{ passwordErrors.current_password[0] }}</p>
              <label for="password-new">새 비밀번호</label>
              <input id="password-new" v-model="passwordDraft.next" class="form-control"
                :class="{ 'is-invalid': passwordErrors.new_password }" type="password" autocomplete="new-password"
                :disabled="passwordSaving" />
              <p v-for="message in passwordErrors.new_password ?? []" :key="message" class="invalid-feedback d-block">{{ message }}</p>
              <label for="password-confirm">새 비밀번호 확인</label>
              <input id="password-confirm" v-model="passwordDraft.confirm" class="form-control"
                :class="{ 'is-invalid': passwordMismatch }" type="password" autocomplete="new-password" :disabled="passwordSaving" />
              <p v-if="passwordMismatch" class="invalid-feedback d-block">새 비밀번호가 서로 달라요.</p>
              <p v-if="passwordError" class="alert alert-danger mb-0" role="alert">{{ passwordError }}</p>
              <div class="profile-password-actions">
                <button class="btn btn-guide-outline btn-sm" type="button" :disabled="passwordSaving" @click="closePassword">취소</button>
                <button class="btn btn-guide-primary btn-sm" type="button" :disabled="!canChangePassword" @click="submitPassword">
                  {{ passwordSaving ? '변경 중…' : '비밀번호 변경' }}
                </button>
              </div>
            </div>
          </div>
          <div class="profile-field profile-deactivation-field">
            <strong>회원 탈퇴</strong>
            <p class="text-secondary small mb-0">탈퇴하면 계정이 비활성화돼요.</p>
            <button
              class="btn btn-guide-outline btn-sm deactivation-entry"
              type="button"
              aria-haspopup="dialog"
              :disabled="saving"
              @click="deactivationDialog?.open()"
            >
              회원 탈퇴
            </button>
          </div>
        </section>

        <p v-if="saveError" class="alert alert-danger mt-3 mb-0" role="alert">{{ saveError }}</p>
        <p v-if="saveMessage" class="profile-feedback mb-0" role="status">{{ saveMessage }}</p>

        <div class="profile-actions">
          <button class="btn btn-guide-outline" type="button" :disabled="saving || (!hasChanges && !editingEmail)" @click="resetDraft">
            취소
          </button>
          <button class="btn btn-guide-primary" type="submit" :disabled="saving || !hasChanges">
            {{ saving ? '저장 중…' : '변경 사항 저장' }}
          </button>
        </div>
      </form>
      <AccountDeactivationDialog
        ref="deactivationDialog"
        @deactivated="handleDeactivation"
        @session-expired="requireLogin"
      />
    </section>
  </MyPageLayout>
</template>
