<script setup>
import KakaoMapFrame from '../components/KakaoMapFrame.vue'
import { directionsUrl } from '../api/kakaoMap.js'
</script>

<template>
  <section>
    <h1>국내 교통편 검색</h1>
    <p class="text-secondary">카카오맵에서 경로를 확인해요. 여기서 본 결과는 저장되지 않아요.</p>
    <KakaoMapFrame :src="directionsUrl()" title="카카오맵 길찾기" />
  </section>
</template>
