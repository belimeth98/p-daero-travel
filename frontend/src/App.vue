<script setup>
import { RouterLink, RouterView } from 'vue-router'
</script>
<template>
  <a class="visually-hidden-focusable" href="#main-content">본문으로 바로가기</a>
  <nav class="navbar" aria-label="주 메뉴"><div class="container d-flex flex-wrap gap-3 py-2"><RouterLink to="/" class="navbar-brand">P대로</RouterLink><div class="d-flex flex-wrap gap-1"><RouterLink class="nav-link" to="/destinations">관광지</RouterLink><RouterLink class="nav-link" to="/recommendations">맞춤 추천</RouterLink><RouterLink class="nav-link" to="/favorites">내 찜</RouterLink></div></div></nav>
  <main id="main-content"><RouterView /></main>
  <footer class="container py-4 text-secondary small">P대로 · P들을 위한 여행가이드</footer>
</template>
