<script setup>
import { computed, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { illustrationKey } from '../api/illustration.js'

const props = defineProps({ place: { type: Object, required: true }, variant: { type: String, default: 'card' } })
const failed = ref(false)
// 공공누리 1·3유형(TourAPI)과 저작자 표시로 쓸 수 있는 Commons 라이선스만 표시한다.
const approved = computed(() => props.place.image_url && /^(Type[13]|CC0|Public domain|CC BY(-SA)? [1-4]\.\d)$/.test(props.place.image_license_code ?? ''))
const showImage = computed(() => approved.value && !failed.value)
// 변경금지(Type3)와 Commons 사진은 자르지 않고 전체를 보여 준다.
const unchanged = computed(() => /^(Type3|CC|Public)/.test(props.place.image_license_code ?? ''))
// 사진이 없는 장소에는 성격별·나라별 일러스트를 넣는다. 실제 장소 사진이 아니라고 표시한다.
const drawings = import.meta.glob('../assets/illustrations/*.svg', { eager: true, query: '?url', import: 'default' })
const illustration = computed(() => drawings[`../assets/illustrations/${illustrationKey(props.place)}.svg`])
watch(() => props.place.image_url, () => { failed.value = false })
</script>

<template>
  <figure class="destination-photo" :class="[{ 'destination-photo--unchanged': unchanged }, `destination-photo--${variant}`]">
    <div class="destination-photo__frame">
      <img v-if="showImage" :src="place.image_url" :alt="`${place.image_title || place.name} 대표 사진`"
        :loading="variant === 'card' ? 'lazy' : 'eager'" decoding="async" referrerpolicy="no-referrer"
        :style="{ objectFit: unchanged || variant === 'detail' ? 'contain' : 'cover' }" @error="failed = true">
      <template v-else-if="illustration">
        <img :src="illustration" :alt="`${place.name} 사진 대신 넣은 일러스트`" class="destination-photo__drawing">
        <span class="destination-photo__badge">일러스트</span>
      </template>
      <div v-else class="destination-photo__placeholder">
        <AppIcon :name="place.category_code === 'CULTURE' ? 'home' : 'pin'" :size="36" />
        <span>{{ failed ? '사진을 불러오지 못했어요' : '사진 준비 중' }}</span>
      </div>
    </div>
    <figcaption v-if="showImage" class="destination-photo__credit">
      <a :href="place.image_source_url" target="_blank" rel="noopener noreferrer">사진 제공 · {{ place.image_credit }}</a>
      <a :href="place.image_license_url" target="_blank" rel="noopener noreferrer">{{ place.image_license }}</a>
    </figcaption>
  </figure>
</template>

<style scoped>
.destination-photo { margin: 1rem 0 0; }
.destination-photo__drawing { object-fit: cover; }
.destination-photo__badge { position: absolute; right: .5rem; bottom: .5rem; padding: .15rem .45rem; border-radius: .4rem; background: rgba(255,255,255,.88); color: var(--muted); font-size: .7rem; }
.destination-photo__frame { position: relative; height: 190px; background: #edf2f6; border-radius: 12px; overflow: hidden; }
.destination-photo--unchanged .destination-photo__frame { border-radius: 0; overflow: visible; }
.destination-photo__frame img { display: block; width: 100%; height: 100%; }
.destination-photo__placeholder { display: flex; height: 100%; flex-direction: column; align-items: center; justify-content: center; gap: .6rem; color: #738290; font-size: .8rem; }
.destination-photo__credit { display: flex; flex-wrap: wrap; justify-content: space-between; gap: .25rem .75rem; padding-top: .5rem; font-size: .68rem; line-height: 1.5; }
.destination-photo__credit a { color: #64717c; text-underline-offset: 2px; }
.destination-photo--detail { margin-top: 1.5rem; }
.destination-photo--detail .destination-photo__frame { height: min(52vw, 440px); min-height: 220px; }
@media (max-width: 575px) { .destination-photo--detail .destination-photo__frame { height: 260px; } }
</style>
