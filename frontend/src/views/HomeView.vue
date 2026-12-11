<script setup>
import { RouterLink } from 'vue-router'

import { useAuthStore } from '../stores/auth.js'

const auth = useAuthStore()
</script>

<template>
  <section class="container py-4">
    <div class="home-intro">
      <p class="eyebrow">P들을 위한 여행가이드</p>
      <h1>계획은 가볍게,<br>여행은 나답게.</h1>
      <p class="lead mt-4">
        지금 끌리는 장소를 찾아보고,<br>
        마음에 드는 곳부터 하나씩 담아보세요.
      </p>
      <div class="d-flex flex-wrap gap-3 mt-4">
        <RouterLink class="btn btn-guide-primary btn-lg" :to="{ name: 'destinations' }">
          여행지 둘러보기
        </RouterLink>
        <RouterLink class="btn btn-guide-outline btn-lg" :to="{ name: 'favorites' }">
          찜한 장소 보기
        </RouterLink>
        <RouterLink v-if="!auth.account" class="btn btn-guide-secondary btn-lg" :to="{ name: 'signup' }">
          회원가입
        </RouterLink>
      </div>
    </div>
  </section>
</template>
