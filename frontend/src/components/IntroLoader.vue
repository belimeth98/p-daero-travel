<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

// 홈에 처음 들어온 브라우저 세션에서만 한 번 보여주는 로딩 화면.
const SEEN_KEY = 'pdaero-intro'
const ROUTE = 'M240 620C380 700 460 500 640 560S900 640 1040 480'

function shouldShow() {
  if (window.location.pathname !== '/') return false
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return false
  try {
    return !sessionStorage.getItem(SEEN_KEY)
  } catch {
    return false
  }
}

const visible = ref(shouldShow())
const leaving = ref(false)
const percent = ref(0)
let counter
let timer

function finish() {
  clearInterval(counter)
  clearTimeout(timer)
  try {
    sessionStorage.setItem(SEEN_KEY, '1')
  } catch {
    // 저장이 막힌 브라우저에서는 다음 첫 진입에 다시 보인다.
  }
  leaving.value = true
  timer = setTimeout(() => (visible.value = false), 1000)
}

onMounted(() => {
  if (!visible.value) return
  counter = setInterval(() => {
    percent.value = Math.min(100, percent.value + 4)
    if (percent.value < 100) return
    clearInterval(counter)
    timer = setTimeout(finish, 350)
  }, 96)
})

onBeforeUnmount(() => {
  clearInterval(counter)
  clearTimeout(timer)
})
</script>

<template>
  <div v-if="visible" class="intro-loader" :class="{ leaving }" role="status" aria-label="P대로를 불러오는 중">
    <svg aria-hidden="true" viewBox="0 0 1280 800" preserveAspectRatio="xMidYMid meet">
      <g fill="none" stroke="#C2D8B9" stroke-width="2">
        <path d="M180 330Q330 120 560 220T900 190T1140 330" />
        <path d="M240 350Q380 180 570 265T880 245T1080 355" />
        <path d="M330 370Q440 250 590 310T850 300T990 380" />
      </g>
      <path :d="ROUTE" fill="none" stroke="#C2D8B9" stroke-width="8" stroke-linecap="round" />
      <path class="intro-draw" :d="ROUTE" pathLength="1000" stroke-dasharray="1000" fill="none" stroke="#44525F" stroke-width="8" stroke-linecap="round" />
      <circle cx="240" cy="620" r="13" fill="#FFFFFF" stroke="#44525F" stroke-width="5" />
      <circle cx="1040" cy="480" r="13" fill="#FFFFFF" stroke="#44525F" stroke-width="5" />
      <g class="intro-car" :style="{ offsetPath: `path('${ROUTE}')` }">
        <rect x="-30" y="-19" width="60" height="38" rx="12" fill="#A1B5D8" stroke="#26313A" stroke-width="3" />
        <rect x="4" y="-13" width="13" height="26" rx="5" fill="#FFFFFF" />
      </g>
      <text class="intro-count" x="640" y="340" text-anchor="middle">{{ percent }}</text>
      <text class="intro-label" x="640" y="385" text-anchor="middle">길을 그리고 있어요</text>
      <text class="intro-tip" x="640" y="750" text-anchor="middle">
        <tspan font-weight="700">알고 있었나요?</tspan> P대로는 일정을 바꾸기 전에 항상 먼저 물어봐요.
      </text>
    </svg>
    <button type="button" class="intro-skip" @click="finish">건너뛰기</button>
  </div>
</template>

<style scoped>
@property --intro-hole {
  syntax: '<length>';
  inherits: false;
  initial-value: 0px;
}
.intro-loader {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: #e4f0d0;
}
.intro-loader.leaving {
  --intro-hole: 150vmax;
  mask-image: radial-gradient(circle at 50% 60%, transparent var(--intro-hole), #000 var(--intro-hole));
  transition: --intro-hole 1s cubic-bezier(0.7, 0, 0.2, 1);
  pointer-events: none;
}
@starting-style {
  .intro-loader.leaving {
    --intro-hole: 0px;
  }
}
svg {
  display: block;
  width: 100%;
  height: 100%;
}
.intro-count {
  fill: #26313a;
  font: 700 104px 'SEBANG Gothic', Pretendard, sans-serif;
}
.intro-label {
  fill: #26313a;
  font: 700 16px Pretendard, sans-serif;
  letter-spacing: 0.14em;
}
.intro-tip {
  fill: #26313a;
  font-size: 17px;
}
.intro-draw {
  animation: intro-draw 2.4s ease-in-out both;
}
.intro-car {
  offset-rotate: auto;
  animation: intro-follow 2.4s ease-in-out both;
}
.intro-skip {
  position: absolute;
  right: 24px;
  top: 24px;
  border: 1px solid #44525f;
  border-radius: 999px;
  background: #fff;
  color: #26313a;
  padding: 8px 18px;
  font-weight: 700;
}
@keyframes intro-draw {
  from { stroke-dashoffset: 1000; }
  to { stroke-dashoffset: 0; }
}
@keyframes intro-follow {
  from { offset-distance: 0%; }
  to { offset-distance: 100%; }
}
</style>
