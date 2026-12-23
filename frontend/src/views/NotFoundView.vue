<script setup>
import { RouterLink } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
</script>
<template>
  <section class="shell py-5">
    <div class="state-panel" role="alert">
      <AppIcon name="compass" :size="52" />
      <h1 class="h2 mt-4">페이지를 찾을 수 없어요</h1>
      <p class="text-secondary mt-3">주소가 바뀌었거나 없는 페이지예요. 주소를 다시 확인해 주세요.</p>
      <RouterLink to="/" class="btn btn-accent mt-3">홈으로 가기</RouterLink>
    </div>
  </section>
</template>
