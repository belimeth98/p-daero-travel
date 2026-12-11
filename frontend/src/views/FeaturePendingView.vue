<script setup>
import { RouterLink } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
defineProps({ title: { type: String, default: '새로운 여행 기능' } })
</script>
<template>
  <section class="shell py-5">
    <div class="state-panel">
      <AppIcon name="compass" :size="52" />
      <h1 class="h2 mt-4">{{ title }}</h1>
      <p class="text-secondary mt-3">
        더 편리한 여행을 위해 이 기능을 준비하고 있어요.
      </p>
      <RouterLink to="/destinations" class="btn btn-accent mt-3"
        >관광지 먼저 둘러보기</RouterLink
      >
    </div>
  </section>
</template>
