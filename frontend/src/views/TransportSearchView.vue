<script setup>
import { ref } from 'vue'
import KakaoMapFrame from '../components/KakaoMapFrame.vue'
import { directionsUrl } from '../api/kakaoMap.js'

const region = ref('domestic')
// Google Maps cannot be framed without a separate Embed API key, so overseas directions open in a new tab.
const overseasUrl = 'https://www.google.com/maps/dir/?api=1&travelmode=transit'
</script>

<template>
  <section>
    <h1>교통편 검색</h1>
    <div class="btn-group mb-3" role="group" aria-label="검색 지역">
      <button type="button" class="btn btn-outline-secondary" :class="{ active: region === 'domestic' }"
        :aria-pressed="region === 'domestic'" @click="region = 'domestic'">국내</button>
      <button type="button" class="btn btn-outline-secondary" :class="{ active: region === 'overseas' }"
        :aria-pressed="region === 'overseas'" @click="region = 'overseas'">해외</button>
    </div>
    <template v-if="region === 'domestic'">
      <p class="text-secondary">카카오맵에서 경로를 확인해요. 여기서 본 결과는 저장되지 않아요.</p>
      <KakaoMapFrame :src="directionsUrl()" title="카카오맵 길찾기" />
    </template>
    <template v-else>
      <p class="text-secondary">해외 경로는 Google Maps에서 확인해요. 여기서 본 결과는 저장되지 않아요.</p>
      <a :href="overseasUrl" target="_blank" rel="noopener noreferrer" class="btn btn-primary">Google Maps 길찾기 열기 ↗</a>
    </template>
  </section>
</template>
