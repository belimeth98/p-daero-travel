<script setup>
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppIcon from './AppIcon.vue'
const props = defineProps({ section: { type: String, default: 'travel' } })
const emit = defineEmits(['navigate'])
const route = useRoute()
const mainLinks = [
  ['destinations', '관광지 탐색', 'pin'],
  ['recommendations', '맞춤 추천', 'compass'],
  ['favorites', '찜한 여행지', 'heart'],
  ['transport', '교통편 검색', 'train'],
  ['assistant', '여행 AI 대화', 'note'],
  ['trips', '내 여행', 'calendar'],
  ['community', '커뮤니티', 'users'],
  ['profile', '마이페이지', 'user'],
]
const menus = {
  home: [
    ['home', '홈', 'home'],
    ...mainLinks,
  ],
  auth: [
    ['home', '홈', 'home'],
    ['login', '로그인', 'user'],
    ['signup', '회원가입', 'plus'],
    ...mainLinks,
  ],
  travel: [
    ['trips', '내 여행', 'calendar'],
    ['trip-create', '여행 만들기', 'plus'],
    ['favorites', '찜한 여행지', 'heart'],
  ],
  trip: [
    ['trip-detail', '여행 일정', 'calendar', ['trip-edit']],
    ['trip-manual', '직접 일정 작성', 'edit'],
    ['trip-proposals', 'AI 일정 제안', 'note'],
    ['expenses', '지출 및 예산', 'wallet'],
    ['visits', '방문 기록', 'pin'],
    ['trip-analysis', '시간·동선 분석', 'chart'],
    ['checklist', '준비물', 'check'],
    ['course-share', '코스 공유', 'route'],
    ['trips', '내 여행 목록', 'chevron'],
  ],
  explore: [
    ['destinations', '관광지 탐색', 'pin', ['destination-detail']],
    ['recommendations', '맞춤 추천', 'compass'],
    ['travel-analysis', '여행 취향 분석', 'chart'],
    ['favorites', '찜한 여행지', 'heart'],
    ['transport', '교통편 검색', 'train'],
    ['assistant', '여행 AI 대화', 'note'],
  ],
  community: [
    ['community', '커뮤니티', 'users', ['post-detail', 'post-edit', 'public-profile']],
    ['courses', '공유 코스', 'route', ['course']],
    ['challenges', '챌린지', 'check', ['challenge']],
    ['post-create', '게시글 작성', 'edit'],
  ],
}
const labels = { home: '빠른 메뉴', auth: '계정 메뉴', travel: '내 여행 메뉴', trip: '여행 메뉴', explore: '여행 탐색 메뉴', community: '커뮤니티 메뉴' }
const items = computed(() => menus[props.section] || menus.travel)

function target(name) {
  if (props.section === 'trip' && name !== 'trips') return { name, params: { id: route.params.id } }
  return { name }
}

function follow(event, navigate) {
  navigate(event)
  emit('navigate')
}
</script>
<template>
  <aside class="app-sidebar">
    <nav :aria-label="labels[section] || labels.travel">
      <RouterLink
        v-for="[name, label, icon, related = []] in items"
        :key="name" :to="target(name)" custom v-slot="{ href, navigate, isExactActive }">
        <a :href="href" class="sidebar-link" :class="{ selected: isExactActive || related.includes(route.name) }"
          :aria-current="isExactActive ? 'page' : related.includes(route.name) ? 'location' : undefined"
          @click="follow($event, navigate)">
          <AppIcon :name="icon" />{{ label }}
        </a>
      </RouterLink>
    </nav>
  </aside>
</template>
