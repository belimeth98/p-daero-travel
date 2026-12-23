<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

defineProps({ src: { type: String, required: true }, title: { type: String, required: true } })

// Kakao asks that nothing on its page is cut off. A slightly narrow space shows the whole
// desktop layout scaled down; a much narrower one gets the link only.
const PAGE_WIDTH = 768
const PAGE_HEIGHT = 640
const MINIMUM_WIDTH = 560
const root = ref(null)
const width = ref(null) // unknown until measured
const wide = computed(() => width.value === null ? null : width.value >= MINIMUM_WIDTH)
const scale = computed(() => Math.min(1, (width.value ?? PAGE_WIDTH) / PAGE_WIDTH))
const frameStyle = computed(() => scale.value < 1
  ? { width: `${PAGE_WIDTH}px`, transform: `scale(${scale.value})`, transformOrigin: 'top left' } : null)
let observer

onMounted(() => {
  observer = new ResizeObserver(([entry]) => { width.value = entry.contentRect.width })
  observer.observe(root.value)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div ref="root">
    <div v-if="wide" class="kakao-map-box" :style="{ height: `${PAGE_HEIGHT * scale}px` }">
      <iframe :src="src" :title="title" class="kakao-map-frame" :style="frameStyle"></iframe>
    </div>
    <p v-else-if="wide === false" class="small text-secondary">화면이 좁아 지도를 여기에 표시하지 않아요. 새 탭에서 열어 주세요.</p>
    <a :href="src" target="_blank" rel="noopener noreferrer" class="btn btn-outline-secondary btn-sm mt-2">
      카카오맵 새 탭에서 열기
    </a>
  </div>
</template>

<style scoped>
.kakao-map-box { overflow: hidden; }

.kakao-map-frame {
  display: block;
  width: 100%;
  height: 640px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
}
</style>
