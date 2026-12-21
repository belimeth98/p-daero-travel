<script setup>
import { RouterLink } from 'vue-router'
import AppIcon from './AppIcon.vue'
defineProps({ current: { type: String, required: true }, tripId: { type: [String, Number], default: null }, tripTitle: { type: String, default: '' } })
</script>
<template>
  <nav class="text-secondary d-flex flex-wrap gap-2 align-items-center mb-3" aria-label="현재 위치">
    <AppIcon name="home" :size="18" /><RouterLink to="/trips">내 여행</RouterLink>
    <template v-if="tripId">
      › <RouterLink :to="{ name: 'trip-detail', params: { id: tripId } }">여행 상세</RouterLink>
    </template>
    › <span aria-current="page">{{ current }}</span>
  </nav>
</template>
