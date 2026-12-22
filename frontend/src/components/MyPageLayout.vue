<script setup>
import { RouterLink } from 'vue-router'
import AppIcon from './AppIcon.vue'
import { useAuthStore } from '../stores/auth.js'
import { showTravelChallenges } from '../config/features.js'

// Shared "마이페이지" frame: the menu on the left, the page's own content on the right.
const auth = useAuthStore()
</script>

<template>
  <div class="profile-page">
    <aside class="profile-sidebar" aria-labelledby="mypage-title">
      <h2 id="mypage-title">마이페이지</h2>
      <nav class="profile-menu" aria-label="마이페이지 메뉴">
        <RouterLink class="profile-menu-item" :to="{ name: 'profile' }">
          <span class="profile-icon profile-icon-person" aria-hidden="true"></span>
          프로필 관리
        </RouterLink>
        <RouterLink v-if="auth.account" class="profile-menu-item" :to="{ name: 'account-security' }">
          <span class="profile-icon profile-icon-lock" aria-hidden="true"></span>
          계정 및 보안
        </RouterLink>
        <RouterLink v-if="auth.account" class="profile-menu-item" :to="{ name: 'travel-settings' }">
          <AppIcon name="settings" :size="22" aria-hidden="true" />
          여행 설정
        </RouterLink>
        <RouterLink class="profile-menu-item" :to="{ name: 'travel-analysis' }">
          <AppIcon name="chart" :size="22" />여행 취향 분석
        </RouterLink>
        <RouterLink v-if="auth.account" class="profile-menu-item profile-saved-link" :to="{ name: 'favorites' }">
          <span class="profile-icon profile-icon-bookmark" aria-hidden="true"></span>
          저장한 여행지
          <AppIcon class="profile-menu-go" name="external" :size="18" aria-hidden="true" />
        </RouterLink>
        <RouterLink v-if="showTravelChallenges" class="profile-menu-item" to="/challenges?status=JOINED">
          <AppIcon name="flag" :size="22" />내 챌린지
          <AppIcon class="profile-menu-go" name="external" :size="18" aria-hidden="true" />
        </RouterLink>
      </nav>
    </aside>
    <slot />
  </div>
</template>

<style>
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

.profile-menu-go {
  margin-left: auto;
  flex: none;
  color: var(--pdaero-muted);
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

.profile-password-field {
  grid-template-columns: minmax(3.25rem, 20%) minmax(0, 1fr) auto;
  padding-top: .75rem;
  border-top: 1px solid var(--pdaero-border);
}

.profile-password-field.profile-password-open {
  grid-template-columns: minmax(3.25rem, 20%) minmax(0, 1fr);
  align-items: start;
}

.profile-password-form {
  display: grid;
  gap: .5rem;
}

.profile-password-form label {
  margin-top: .25rem;
  font-weight: 600;
}

.profile-password-actions {
  display: flex;
  justify-content: flex-end;
  gap: .5rem;
  margin-top: .5rem;
}

.profile-account-panel {
  display: grid;
  gap: 1rem;
  max-width: 44rem;
}

/* 여행 취향 분석 카드와 같은 폭 */
.profile-content.profile-content-fixed { max-width: 1080px; }
.profile-content-fixed .profile-account-panel { max-width: none; }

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
  .profile-deactivation-field, .profile-password-field:not(.profile-password-open) { grid-template-columns: minmax(0, 1fr) auto; }
  .profile-password-field:not(.profile-password-open) > p { grid-column: 1 / -1; grid-row: 2; }
  .profile-deactivation-field p { grid-column: 1 / -1; grid-row: 2; }
  .profile-actions .btn { flex: 1; min-width: min-content; white-space: nowrap; }
}
</style>
