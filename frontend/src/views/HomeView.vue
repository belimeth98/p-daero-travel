<script setup>
import { RouterLink } from 'vue-router'
</script>

<template>
  <main class="container py-5">
    <h1>P대로</h1>
    <p>P들을 위한 여행가이드</p>
    <RouterLink class="btn btn-outline-secondary" :to="{ name: 'signup' }">회원가입</RouterLink>
  </main>
</template>
