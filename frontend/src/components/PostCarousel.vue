<script setup>
import { ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  images: { type: Array, required: true },
  title: { type: String, default: '' },
})
const index = ref(0)
const direction = ref('next')
const failed = ref(new Set())
watch(() => props.images, () => {
  index.value = 0
  failed.value = new Set()
})

function move(step) {
  if (props.images.length < 2) return
  direction.value = step > 0 ? 'next' : 'prev'
  index.value = (index.value + step + props.images.length) % props.images.length
}
</script>

<template>
  <section class="carousel-frame" aria-roledescription="carousel" aria-label="게시글 사진"
    :tabindex="images.length > 1 ? 0 : undefined"
    @keydown.left.prevent="move(-1)" @keydown.right.prevent="move(1)">
    <div class="stage">
      <!-- Every photo stays mounted: they are served no-store, so a new element would load again mid-slide. -->
      <Transition v-for="(image, position) in images" :key="image.id" :name="`slide-${direction}`">
        <div v-show="position === index" class="slide">
          <p v-if="failed.has(image.id)" class="text-secondary m-0" role="alert">사진을 불러오지 못했어요.</p>
          <img v-else :src="image.url" :alt="`${title} 사진 ${position + 1}`" @error="failed.add(image.id)" />
        </div>
      </Transition>
      <template v-if="images.length > 1">
        <button type="button" class="arrow arrow-prev" aria-label="이전 사진" @click="move(-1)">
          <AppIcon name="chevron" :size="36" />
        </button>
        <button type="button" class="arrow arrow-next" aria-label="다음 사진" @click="move(1)">
          <AppIcon name="chevron" :size="36" />
        </button>
      </template>
    </div>
    <div v-if="images.length > 1" class="dots">
      <span v-for="(image, position) in images" :key="image.id" class="dot"
        :class="{ current: position === index }" aria-hidden="true"></span>
      <span class="visually-hidden" aria-live="polite">{{ images.length }}장 중 {{ index + 1 }}번째 사진</span>
    </div>
  </section>
</template>

<style scoped>
.carousel-frame { margin-bottom: 8px; }
.stage { position: relative; aspect-ratio: 4 / 3; max-height: 520px; width: 100%; overflow: hidden; border-radius: 14px; background: #f3f4f6; }
.slide { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }
.slide img { width: 100%; height: 100%; object-fit: contain; }
.arrow { position: absolute; top: 50%; transform: translateY(-50%); z-index: 1; display: flex; align-items: center; justify-content: center; width: 44px; height: 64px; padding: 0; border: 0; border-radius: 10px; background: transparent; color: #fff; cursor: pointer; }
/* The shadow keeps the white chevrons visible on bright photos and the letterbox. */
.arrow svg { stroke-width: 2.4; filter: drop-shadow(0 0 3px rgb(0 0 0 / 65%)); }
.arrow:focus-visible { outline: 3px solid #fff; box-shadow: 0 0 0 5px rgb(0 0 0 / 55%); }
.arrow-prev { left: 8px; }
.arrow-prev svg { transform: rotate(180deg); }
.arrow-next { right: 8px; }
.dots { display: flex; justify-content: center; gap: 8px; margin-top: 12px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #cfd5da; transition: background-color .2s ease; }
.dot.current { background: var(--primary, #738290); }
.slide-next-enter-active, .slide-next-leave-active,
.slide-prev-enter-active, .slide-prev-leave-active { transition: transform .35s ease; }
.slide-next-enter-from, .slide-prev-leave-to { transform: translateX(100%); }
.slide-prev-enter-from, .slide-next-leave-to { transform: translateX(-100%); }
@media (prefers-reduced-motion: reduce) {
  .slide-next-enter-active, .slide-next-leave-active,
  .slide-prev-enter-active, .slide-prev-leave-active { transition: none; }
}
</style>
