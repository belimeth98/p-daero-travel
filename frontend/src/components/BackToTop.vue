<script setup>
import { onBeforeUnmount, ref } from 'vue'
import normalCat from '../assets/illustrations/top-button-normal.png'
import hoverCat from '../assets/illustrations/top-button-hover.png'
import clickCat from '../assets/illustrations/top-button-click.png'

const isClicked = ref(false)
let clickTimer

onBeforeUnmount(() => window.clearTimeout(clickTimer))

function scrollToTop() {
  window.clearTimeout(clickTimer)
  isClicked.value = true
  clickTimer = window.setTimeout(() => {
    isClicked.value = false
  }, 800)
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  window.scrollTo({ top: 0, behavior: reduceMotion ? 'instant' : 'smooth' })
}
</script>

<template>
  <button
    type="button"
    class="back-to-top"
    :class="{ 'is-clicked': isClicked }"
    aria-label="맨 위로 이동"
    title="맨 위로 이동"
    @click="scrollToTop"
  >
    <!-- All states share a viewport around the artwork, excluding transparent padding. -->
    <svg class="back-to-top__normal" viewBox="258 122 687 1034" aria-hidden="true" focusable="false">
      <image :href="normalCat" width="1254" height="1254" />
    </svg>
    <svg class="back-to-top__hover" viewBox="258 122 687 1034" aria-hidden="true" focusable="false">
      <image :href="hoverCat" width="1254" height="1254" />
    </svg>
    <svg class="back-to-top__click" viewBox="258 122 687 1034" aria-hidden="true" focusable="false">
      <image :href="clickCat" width="1254" height="1254" />
    </svg>
  </button>
</template>

<style scoped>
.back-to-top {
  position: fixed;
  right: calc(30px + env(safe-area-inset-right, 0px));
  bottom: calc(30px + env(safe-area-inset-bottom, 0px));
  z-index: 40;
  width: 120px;
  height: 120px;
  display: grid;
  padding: 0;
  border: 0;
  border-radius: 16px;
  background: transparent;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}

.back-to-top svg {
  grid-area: 1 / 1;
  display: block;
  width: 100%;
  height: 100%;
  pointer-events: none;
  user-select: none;
  transition: opacity 150ms ease;
}

.back-to-top__hover,
.back-to-top__click {
  opacity: 0;
}

.back-to-top:focus-visible {
  outline: 3px solid var(--primary, #738290);
  outline-offset: 2px;
}

.back-to-top:focus-visible .back-to-top__normal {
  opacity: 0;
}

.back-to-top:focus-visible .back-to-top__hover {
  opacity: 1;
}

@media (hover: hover) {
  .back-to-top:hover .back-to-top__normal {
    opacity: 0;
  }

  .back-to-top:hover .back-to-top__hover {
    opacity: 1;
  }
}

.back-to-top:is(:active, .is-clicked) .back-to-top__normal,
.back-to-top:is(:active, .is-clicked) .back-to-top__hover {
  opacity: 0;
}

.back-to-top:is(:active, .is-clicked) .back-to-top__click {
  opacity: 1;
}

@media (max-width: 575px) {
  .back-to-top {
    width: 88px;
    height: 88px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .back-to-top svg {
    transition: none;
  }
}
</style>
