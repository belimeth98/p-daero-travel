<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import normalCat from '../assets/illustrations/top-button-normal.png'
import hoverCat from '../assets/illustrations/top-button-hover.png'
import clickCat from '../assets/illustrations/top-button-click.png'
import peekCat from '../assets/illustrations/top-button-peek.webp'

const isClicked = ref(false)
let clickTimer

const SHOW_AFTER = 300
const isVisible = ref(false)
function updateVisibility() {
  isVisible.value = window.scrollY >= SHOW_AFTER
}
onMounted(() => {
  updateVisibility()
  window.addEventListener('scroll', updateVisibility, { passive: true })
})
onBeforeUnmount(() => window.removeEventListener('scroll', updateVisibility))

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
  <!-- Decoration only: it peeks in until the top button takes its place. -->
  <img
    class="peek-cat"
    :class="{ 'is-hidden': isVisible }"
    :src="peekCat"
    width="336"
    height="317"
    alt=""
    aria-hidden="true"
    draggable="false"
  />
  <button
    type="button"
    class="back-to-top"
    :class="{ 'is-clicked': isClicked, 'is-visible': isVisible }"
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
.peek-cat {
  position: fixed;
  right: calc(20px + env(safe-area-inset-right, 0px));
  bottom: 0;
  z-index: 40;
  width: 64px;
  height: auto;
  pointer-events: none;
  user-select: none;
  transition: opacity 200ms ease;
}

.peek-cat.is-hidden {
  opacity: 0;
}

.back-to-top {
  position: fixed;
  right: calc(20px + env(safe-area-inset-right, 0px));
  bottom: calc(20px + env(safe-area-inset-bottom, 0px));
  z-index: 40;
  width: 112px;
  height: 112px;
  display: grid;
  padding: 0;
  border: 0;
  border-radius: 16px;
  background: transparent;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
  /* visibility keeps the hidden button out of clicks and keyboard focus. */
  opacity: 0;
  visibility: hidden;
  transition: opacity 200ms ease, visibility 0s linear 200ms;
}

.back-to-top.is-visible {
  opacity: 1;
  visibility: visible;
  transition: opacity 200ms ease;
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
  .peek-cat {
    right: calc(12px + env(safe-area-inset-right, 0px));
    width: 48px;
  }

  .back-to-top {
    right: calc(12px + env(safe-area-inset-right, 0px));
    bottom: calc(12px + env(safe-area-inset-bottom, 0px));
    width: 88px;
    height: 88px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .peek-cat,
  .back-to-top,
  .back-to-top.is-visible,
  .back-to-top svg {
    transition: none;
  }
}
</style>
