<script setup>
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { boards } from '../api/community'
import { useAuthStore } from '../stores/auth'
import AppIcon from './AppIcon.vue'
import { showTravelChallenges } from '../config/features.js'

const emit = defineEmits(['navigate'])
const route = useRoute()
const auth = useAuthStore()
const boardIcons = { REVIEW: 'pin', FREE: 'users' }
const list = computed(() => route.name === 'community')
const following = computed(() => list.value && route.query.following === 'true')
const mine = computed(() => list.value && route.query.mine === 'true')
const board = computed(() => (list.value && !following.value && !mine.value ? route.query.board_type || '' : null))
const sidebarBoards = Object.entries(boards).filter(([key]) => key !== 'KNOWHOW')
</script>

<template>
  <aside class="app-sidebar">
    <nav aria-label="커뮤니티 메뉴">
      <RouterLink class="sidebar-link" :class="{ selected: board === '' }" :to="{ name: 'community' }" @click="emit('navigate')">
        <AppIcon name="note" />전체 글
      </RouterLink>
      <RouterLink v-if="auth.account" class="sidebar-link" :class="{ selected: following }"
        :to="{ name: 'community', query: { following: 'true' } }" @click="emit('navigate')">
        <AppIcon name="users" />팔로잉 소식
      </RouterLink>
      <RouterLink v-for="[key, label] in sidebarBoards" :key="key" class="sidebar-link" :class="{ selected: board === key }"
        :to="{ name: 'community', query: { board_type: key } }" @click="emit('navigate')">
        <AppIcon :name="boardIcons[key] || 'note'" />{{ label }}
      </RouterLink>
      <RouterLink class="sidebar-link" :class="{ selected: route.name === 'courses' }" to="/courses" @click="emit('navigate')">
        <AppIcon name="route" />공유 코스
      </RouterLink>
      <RouterLink v-if="showTravelChallenges" class="sidebar-link" :class="{ selected: ['challenges', 'challenge'].includes(route.name) }" to="/challenges" @click="emit('navigate')">
        <AppIcon name="flag" />여행 챌린지
      </RouterLink>
    </nav>
  </aside>
</template>
