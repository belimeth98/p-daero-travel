<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

defineProps({ src: { type: String, required: true }, title: { type: String, required: true } })

// Kakao asks that nothing on its page is cut off, so a narrow space gets the link only.
const MINIMUM_WIDTH = 768
const root = ref(null)
const wide = ref(null) // unknown until measured
let observer

onMounted(() => {
  observer = new ResizeObserver(([entry]) => { wide.value = entry.contentRect.width >= MINIMUM_WIDTH })
  observer.observe(root.value)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div ref="root">
    <iframe v-if="wide" :src="src" :title="title" class="kakao-map-frame"></iframe>
    <p v-else-if="wide === false" class="small text-secondary">화면이 좁아 지도를 여기에 표시하지 않아요. 새 탭에서 열어 주세요.</p>
    <a :href="src" target="_blank" rel="noopener noreferrer" class="btn btn-outline-secondary btn-sm mt-2">
      카카오맵 새 탭에서 열기
    </a>
  </div>
</template>

<style scoped>
.kakao-map-frame {
  display: block;
  width: 100%;
  height: 40rem;
  border: 1px solid var(--line);
  border-radius: var(--radius);
}
</style>
