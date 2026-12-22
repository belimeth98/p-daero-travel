<script setup>
import { computed, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  images: { type: Array, required: true },
  title: { type: String, default: '' },
})
const index = ref(0)
const current = computed(() => props.images[index.value])
const failed = ref(false)
watch(current, () => { failed.value = false })
watch(() => props.images, () => { index.value = 0 })

function move(step) {
  index.value = (index.value + step + props.images.length) % props.images.length
}
</script>

<template>
  <section class="carousel-frame" aria-roledescription="carousel" aria-label="게시글 사진"
    :tabindex="images.length > 1 ? 0 : undefined"
    @keydown.left.prevent="move(-1)" @keydown.right.prevent="move(1)">
    <div class="stage">
      <p v-if="failed" class="text-secondary m-0" role="alert">사진을 불러오지 못했어요.</p>
      <img v-else :src="current.url" :alt="`${title} 사진 ${index + 1}`" @error="failed = true" />
    </div>
    <div v-if="images.length > 1" class="controls">
      <button type="button" class="btn btn-outline-secondary btn-sm" aria-label="이전 사진" @click="move(-1)">
        <AppIcon name="chevron" :size="18" class="back" />
      </button>
      <span aria-live="polite">{{ index + 1 }} / {{ images.length }}</span>
      <button type="button" class="btn btn-outline-secondary btn-sm" aria-label="다음 사진" @click="move(1)">
        <AppIcon name="chevron" :size="18" />
      </button>
    </div>
  </section>
</template>

<style scoped>
.carousel-frame { margin-bottom: 8px; }
.stage { display: flex; align-items: center; justify-content: center; aspect-ratio: 4 / 3; max-height: 520px; width: 100%; overflow: hidden; border-radius: 14px; background: #f3f4f6; }
.stage img { width: 100%; height: 100%; object-fit: contain; }
.controls { display: flex; justify-content: center; align-items: center; gap: 16px; margin-top: 10px; }
.back { transform: rotate(180deg); }
</style>
