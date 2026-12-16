<script setup>
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from './AppIcon.vue'
const props = defineProps({ section: { type: String, default: 'travel' } })
const menus = {
  travel: [
    ['/trips', '내 여행', 'calendar'],
    ['/trips/new', '여행 만들기', 'plus'],
    ['/favorites', '찜한 여행지', 'heart'],
  ],
  explore: [
    ['/destinations', '관광지 탐색', 'pin'],
    ['/recommendations', '맞춤 추천', 'compass'],
    ['/travel-analysis', '여행 취향 분석', 'chart'],
    ['/favorites', '찜한 여행지', 'heart'],
  ],
  profile: [
    ['/profile', '프로필 관리', 'user'],
    ['/profile#travel-settings', '여행 설정', 'settings'],
    ['/trips', '내 여행 목록', 'calendar'],
    ['/favorites', '저장한 여행지', 'heart'],
  ],
}
const items = computed(() => menus[props.section] || menus.travel)
</script>
<template>
  <aside class="app-sidebar">
    <h2 v-if="section === 'profile'" class="h3 mb-4">마이페이지</h2>
    <nav aria-label="보조 메뉴">
      <RouterLink
        v-for="[to, label, icon] in items"
        :key="to"
        :to="to"
        class="sidebar-link"
        exact-active-class="selected"
        ><AppIcon :name="icon" />{{ label }}</RouterLink
      >
    </nav>
  </aside>
</template>
