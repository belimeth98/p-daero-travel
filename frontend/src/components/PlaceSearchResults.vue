<script setup>
const props = defineProps({ result: { type: Object, required: true }, selectedIds: { type: Array, required: true }, full: Boolean, disabled: Boolean,
  registrationActions: { type: Boolean, default: true } })
const emit = defineEmits(['choose', 'register', 'manual'])
const labels = { DB: 'DB 검색 결과', KAKAO_LOCAL: '카카오 실시간 검색 결과', GOOGLE_PLACES: 'Google Maps 실시간 검색 결과' }
</script>

<template>
  <section class="place-search-results notice-panel mb-3" aria-label="장소 검색 결과">
    <h4 class="h6">{{ labels[result.source] || '장소 검색 결과' }}</h4>
    <p v-if="result.source !== 'DB'" class="source-line">
      <span v-if="result.source === 'GOOGLE_PLACES'" class="google-attribution" translate="no">Google Maps</span>
      <span v-else>카카오맵</span>
      <span v-if="result.fetched_at"> · 조회 {{ new Date(result.fetched_at).toLocaleString('ko-KR') }}</span>
    </p>
    <p v-if="result.notice" class="small">{{ result.notice }}</p>
    <p v-if="!result.results.length">검색 결과가 없어요. 검색어·도시를 바꾸거나 등록된 장소를 골라 주세요.</p>
    <article v-for="(place, index) in result.results" :key="place.id || index" class="search-place">
      <strong>{{ place.name }}</strong>
      <small class="d-block text-secondary">{{ place.address || [place.city_name, place.attribution].filter(Boolean).join(' · ') }}</small>
      <template v-if="result.source !== 'DB'">
        <a :href="place.map_url" target="_blank" rel="noopener noreferrer" class="d-inline-block mt-2">{{ result.source === 'KAKAO_LOCAL' ? '카카오맵에서 확인 ↗' : 'Google Maps에서 확인 ↗' }}</a>
        <ul v-if="place.attributions?.length" class="small mt-2 mb-0 ps-3" aria-label="장소 데이터 출처">
          <li v-for="(credit, number) in place.attributions" :key="number"><a v-if="credit.provider_uri" :href="credit.provider_uri" target="_blank" rel="noopener noreferrer">{{ credit.provider }}</a><span v-else>{{ credit.provider }}</span></li>
        </ul>
        <button v-if="registrationActions && place.source === 'GOOGLE_PLACES' && place.selectable" type="button" class="btn btn-guide-primary btn-sm d-block mt-2" :disabled="disabled" @click="emit('register', place)">선택해서 일정 등록</button>
        <template v-else-if="registrationActions && place.source === 'KAKAO_LOCAL'">
          <p class="small text-secondary mt-2 mb-1">{{ place.registration_unavailable_reason }}</p>
          <button type="button" class="btn btn-guide-outline btn-sm" :disabled="disabled" @click="emit('manual')">장소 연결 없이 일정 작성</button>
        </template>
      </template>
      <button v-else type="button" class="btn btn-guide-outline btn-sm mt-2" :disabled="disabled || (!selectedIds.includes(place.id) && full)" :aria-pressed="selectedIds.includes(place.id)" @click="emit('choose', place)">{{ selectedIds.includes(place.id) ? '선택 취소' : '이 장소 선택' }}</button>
    </article>
  </section>
</template>

<style scoped>
.place-search-results { display: block; background: var(--soft); overflow-wrap: anywhere; }
.search-place { border-top: 1px solid var(--line); padding-top: .75rem; margin-top: .75rem; }
.source-line { font-size: .8rem; color: var(--muted); }
.google-attribution { font-family: Roboto, Arial, sans-serif; font-style: normal; font-weight: 400; font-size: 14px; letter-spacing: normal; white-space: nowrap; color: #5e5e5e; }
</style>
