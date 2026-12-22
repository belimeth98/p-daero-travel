<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

// 좁은 화면에서는 그림을 그대로 줄이면 글씨가 읽히지 않아, 제목을 위로 올리고 그림만 다시 배치한다.
const query = window.matchMedia('(max-width: 700px)')
const compact = ref(query.matches)
const update = (event) => { compact.value = event.matches }
onMounted(() => query.addEventListener('change', update))
onBeforeUnmount(() => query.removeEventListener('change', update))
</script>
<template>
  <section class="cta" :class="{ compact }">
    <h2>지금, 나만의 여행을 시작해보세요!</h2>
    <svg class="cta-art" :viewBox="compact ? '0 0 400 170' : '0 0 1280 380'">
      <!-- 납작한 선은 객체 기준 필터 영역이 0이 되어 사라지므로 좌표 기준으로 지정한다. -->
      <filter id="pd-sketchline" filterUnits="userSpaceOnUse" x="0" y="0" width="1280" height="380">
        <feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="4" result="n" />
        <feDisplacementMap in="SourceGraphic" in2="n" scale="4" xChannelSelector="R" yChannelSelector="G" />
      </filter>
      <path class="cta-line" filter="url(#pd-sketchline)"
        :d="compact ? 'M8 146C100 143 150 149 220 146S340 143 392 146' : 'M93 300C330 294 445 306 680 300S990 295 1175 298'" />
      <g :transform="compact ? 'translate(16 70)' : 'translate(101 225)'" aria-hidden="true">
        <g filter="url(#pd-sketch)">
          <path d="M8 52V34Q8 26 18 25L42 22L58 6Q62 2 70 2H112Q120 2 125 8L140 24L162 28Q172 31 172 40V52Q172 57 166 57H14Q8 57 8 52Z" fill="#E4F0D0" stroke="#26313A" stroke-width="3" stroke-linejoin="round" />
          <path d="M62 10H88V24H49ZM96 10H112L126 24H96Z" fill="#A1B5D8" stroke="#26313A" stroke-width="2" />
          <rect x="66" y="-10" width="42" height="12" rx="3" fill="#738290" stroke="#26313A" stroke-width="2" />
        </g>
        <circle cx="46" cy="58" r="15" fill="#26313A" />
        <path d="M46 48V68M36 58H56" stroke="#CBD2DA" stroke-width="3" />
        <circle cx="136" cy="58" r="15" fill="#26313A" />
        <path d="M136 48V68M126 58H146" stroke="#CBD2DA" stroke-width="3" />
      </g>
      <RouterLink v-slot="{ href, navigate }" to="/trips/new" custom>
        <a class="cta-link" :href="href" @click="navigate">
          <path class="cta-line" filter="url(#pd-sketchline)" :d="compact ? 'M272 27V132' : 'M1079 139V282'" />
          <g :transform="compact ? 'translate(-836 -83)' : 'translate(-29 29)'">
            <g class="cta-sign">
              <path d="M1036 126H1200L1232 153L1200 180H1036Z" fill="#E4F0D0" stroke="#26313A" stroke-width="3" stroke-linejoin="round" filter="url(#pd-sketch)" />
              <circle cx="1050" cy="153" r="3" fill="#26313A" />
              <text x="1128" y="161" text-anchor="middle">여행 만들기</text>
            </g>
          </g>
        </a>
      </RouterLink>
    </svg>
  </section>
</template>
<style scoped>
/* 마지막 값은 footer의 위쪽 여백을 상쇄해 시안과 같은 간격을 만든다. */
.cta { position: relative; max-width: 1280px; margin: 0 auto -30px; container-type: inline-size; color: #111; }
.cta h2 { position: absolute; z-index: 1; top: 47.6%; left: 0; right: 0; margin: 0; transform: translateY(-50%); text-align: center; font-size: 3.28cqw; line-height: 1.2; white-space: nowrap; pointer-events: none; }
.cta-art { display: block; width: 100%; height: auto; }
.cta-link { text-decoration: none; }
.cta-line { fill: none; stroke: #26313a; stroke-width: 3; stroke-linecap: round; }
.cta-link text { fill: #111; font-family: 'SEBANG Gothic', Pretendard, sans-serif; font-size: 23px; }
.cta-sign { transform-box: fill-box; transform-origin: left center; transition: transform .3s cubic-bezier(.2,.8,.2,1); }
.cta-link:hover .cta-sign, .cta-link:focus-visible .cta-sign { transform: rotate(-4deg) translateX(6px); }
.cta.compact { margin-bottom: 0; padding-top: 56px; }
.cta.compact h2 { position: static; transform: none; padding: 0 16px 20px; font-size: 26px; white-space: normal; word-break: keep-all; }
@media (prefers-reduced-motion: reduce) {
  .cta-sign { transition: none; }
}
</style>
