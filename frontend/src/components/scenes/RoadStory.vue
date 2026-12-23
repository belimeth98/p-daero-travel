<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

const roadPath = 'M60 210 C200 40 300 60 400 160 S620 270 720 140 S940 40 1040 130'
const roadWidth = 30
const carStart = 0.22
const art = ref(null)
const road = ref(null)
const car = ref(null)
let cleanup

onMounted(() => {
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
  const path = road.value
  const length = path.getTotalLength()
  const startDistance = length * carStart
  const roadTop = path.getBBox().y - roadWidth / 2
  const finish = path.getPointAtLength(length)
  const viewHeight = art.value.viewBox.baseVal.height
  let frame = 0
  let lastDistance

  function updateCar() {
    frame = 0
    const { top, height } = art.value.getBoundingClientRect()
    const scale = height / viewHeight
    const startTop = window.innerHeight - roadTop * scale
    const artTop = Math.max(-height, Math.min(startTop, top))
    // Keep the final stop visible at arrival. The car then leaves with the artwork.
    const arrivalTop = 56 - finish.y * scale
    const progress = motion.matches ? 0 : Math.min(1, (startTop - artTop) / (startTop - arrivalTop))
    const distance = startDistance + progress * (length - startDistance)
    if (distance === lastDistance) return
    lastDistance = distance

    const point = path.getPointAtLength(distance)
    const before = path.getPointAtLength(Math.max(0, distance - 1))
    const after = path.getPointAtLength(Math.min(length, distance + 1))
    const angle = Math.atan2(after.y - before.y, after.x - before.x) * 180 / Math.PI
    car.value.setAttribute('transform', `translate(${point.x} ${point.y}) rotate(${angle})`)
  }

  function scheduleUpdate() {
    if (!frame) frame = window.requestAnimationFrame(updateCar)
  }

  window.addEventListener('scroll', scheduleUpdate, { passive: true })
  window.addEventListener('resize', scheduleUpdate)
  motion.addEventListener('change', scheduleUpdate)
  updateCar()

  cleanup = () => {
    window.removeEventListener('scroll', scheduleUpdate)
    window.removeEventListener('resize', scheduleUpdate)
    motion.removeEventListener('change', scheduleUpdate)
    window.cancelAnimationFrame(frame)
  }
})

onBeforeUnmount(() => cleanup?.())
</script>

<template>
<svg ref="art" role="img" aria-label="둘러보기, 초안 작성, AI 일정, 기록 순서의 여행 길" viewBox="0 0 1100 300" class="pd-road-art">
<path ref="road" :d="roadPath" fill="none" stroke="#738290" :stroke-width="roadWidth" stroke-linecap="round">
</path>
<path :d="roadPath" fill="none" stroke="#FFFFFF" stroke-width="3" stroke-dasharray="12 14">
</path>
<g filter="url(#pd-sketch)">
<path d="M150 250V196M145 213L150 203L155 214M141 224L150 214L159 225M136 234L150 224L164 235M132 245L150 235L168 246M178 258V218M175 232L178 222L181 233M171 240L178 230L185 241M168 248L178 238L188 249M164 256L178 246L192 257M520 110V62M516 78L520 68L524 79M512 87L520 77L528 88M508 97L520 87L532 98M504 106L520 96L536 107M548 118V84M545 97L548 87L551 98M542 104L548 94L554 105M539 110L548 100L557 111M536 117L548 107L560 118M860 268V212M855 229L860 219L865 230M850 240L860 230L870 241M846 252L860 242L874 253M841 263L860 253L879 264M890 272V232M887 246L890 236L893 247M883 254L890 244L897 255M880 262L890 252L900 263M876 270L890 260L904 271M980 280V244M977 257L980 247L983 258M974 264L980 254L986 265M971 272L980 262L989 273M968 279L980 269L992 280" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M250 250l40 -46l26 28l22 -20l44 38M802 187l36 -40l24 26l20 -18l38 32" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
<g font-family="SEBANG Gothic, Pretendard, sans-serif" font-size="22" fill="#26313A" text-anchor="middle">
<circle cx="60" cy="210" r="22" fill="#E4F0D0" stroke="#44525F" stroke-width="4">
</circle>
<text x="72" y="262">① 둘러보기</text>
<circle cx="400" cy="160" r="22" fill="#E4F0D0" stroke="#44525F" stroke-width="4">
</circle>
<text x="410" y="87">② 초안 작성</text>
<circle cx="720" cy="140" r="22" fill="#E4F0D0" stroke="#44525F" stroke-width="4">
</circle>
<text x="737" y="228">③ AI 일정</text>
<circle cx="1040" cy="130" r="22" fill="#E4F0D0" stroke="#44525F" stroke-width="4">
</circle>
<text x="1028" y="184">④ 기록·공유</text>
</g>
<g ref="car" class="pd-follow" aria-hidden="true">
<rect x="-26" y="-15" width="52" height="30" rx="10" fill="#A1B5D8" stroke="#26313A" stroke-width="3">
</rect>
<rect x="2" y="-10" width="12" height="20" rx="4" fill="#FFFFFF">
</rect>
</g>
</svg>
</template>
