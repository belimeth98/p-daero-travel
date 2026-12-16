<script setup>
import { ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api } from '../api/client'
import { requestMessage, setFavorite } from '../api/destinations'
import { catalogQuery } from '../api/catalogRoute'
const route = useRoute()
const loginRequired = ref(false)
const place = ref(null), loading = ref(false), error = ref(''), actionError = ref(''), pending = ref(false)
let requestId = 0
async function load() {
  const id = ++requestId
  loginRequired.value = false
  loading.value = true; error.value = ''; place.value = null; actionError.value = ''
  try {
    const { data } = await api.get(`destinations/${route.params.id}/`)
    if (id === requestId) place.value = data
  } catch (failure) { if (id === requestId) error.value = requestMessage(failure) }
  finally { if (id === requestId) loading.value = false }
}
async function toggle() {
  const current = place.value
  pending.value = true; actionError.value = ''
  try { await setFavorite(current.id, !current.is_favorite); current.is_favorite = !current.is_favorite }
  catch (failure) {
    if (place.value !== current) return
    loginRequired.value = failure.response?.status === 401
    actionError.value = requestMessage(failure)
  }
  finally { pending.value = false }
}
watch(() => route.params.id, load, { immediate: true })
</script>

<template>
  <section class="container py-5">
    <RouterLink :to="{ path: '/destinations', query: catalogQuery('/destinations', route.query) }" class="text-secondary">← 관광지 둘러보기</RouterLink>
    <div v-if="loading" class="state-panel mt-4" role="status">장소를 불러오고 있어요…</div>
    <div v-else-if="error" class="state-panel mt-4" role="alert"><p>{{ error }}</p><button class="btn btn-outline-secondary" @click="load">다시 시도</button></div>
    <article v-else-if="place" class="place-card detail-card mt-4">
      <p class="eyebrow">{{ place.city_name || '다음 여행지' }}</p><h1>{{ place.name }}</h1>
      <p class="text-secondary mt-3">{{ place.address || '주소 정보가 없어요.' }}</p>
      <dl class="row mt-4"><dt class="col-sm-3">위치 좌표</dt><dd class="col-sm-9">{{ place.latitude && place.longitude ? `${place.latitude}, ${place.longitude}` : '정보 없음' }}</dd><dt class="col-sm-3">자료 출처</dt><dd class="col-sm-9"><a :href="place.source_url" target="_blank" rel="noopener noreferrer">{{ place.attribution }}</a></dd><dt class="col-sm-3">정보 확인일</dt><dd class="col-sm-9">{{ place.fetched_at ? new Date(place.fetched_at).toLocaleDateString('ko-KR') : '확인일 정보 없음' }}</dd></dl>
      <p class="small text-secondary">운영시간과 이용 요금은 방문 전에 해당 시설의 공식 안내를 확인해 주세요.</p>
      <p v-if="actionError" class="text-danger" role="alert">{{ actionError }}
        <RouterLink v-if="loginRequired" :to="{ name: 'login', query: { next: route.path } }">로그인</RouterLink>
      </p>
      <div class="d-flex flex-wrap gap-2">
        <button class="btn btn-pdaero" :disabled="pending" :aria-pressed="!!place.is_favorite" @click="toggle">{{ place.is_favorite ? '찜 해제' : '이 장소 찜하기' }}</button>
        <RouterLink v-if="place.city_id" class="btn btn-guide-outline" :to="{ name: 'trips', query: { destination: place.id } }">내 여행 일정에 추가</RouterLink>
      </div>
    </article>
  </section>
</template>
