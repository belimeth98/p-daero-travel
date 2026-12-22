<script setup>
defineProps({ spin: Boolean })
</script>
<template>
  <g>
    <g filter="url(#pd-sketch)">
    <path d="M10 83V50L48 45L78 18L140 16L171 48L212 55L215 85Q215 87 212 87H13Q10 87 10 85Z" fill="#E4F0D0" stroke="#26313A" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>
    <path d="M66 45L81 25L103 26L102 46ZM113 26L137 24L157 45L114 47Z" fill="#A1B5D8" stroke="#26313A" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <path d="M82 41L92 31M130 40L139 31" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round" fill="none"/>
    <path d="M108 48L106 85M90 57L101 56M145 56L156 55" fill="none" stroke="#26313A" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <path d="M203 62H213V72H203Z" fill="#FFFFFF" stroke="#26313A" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <path d="M11 56h6v11h-6z" fill="#738290" stroke="#26313A" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    </g><circle cx="54" cy="86" r="17" fill="#26313A"/>
    <g :class="{ 'pd-wheel': spin }">
      <circle cx="54" cy="86" r="11" fill="#CBD2DA" />
      <path d="M54 86L54.0 76.0 M54 86L63.5 82.9 M54 86L59.9 94.1 M54 86L48.1 94.1 M54 86L44.5 82.9" stroke="#26313A" stroke-width="2.6" stroke-linecap="round" />
      <circle cx="54" cy="86" r="3.4" fill="#26313A" />
    </g>
    <circle cx="170" cy="86" r="17" fill="#26313A"/>
    <g :class="{ 'pd-wheel': spin }">
      <circle cx="170" cy="86" r="11" fill="#CBD2DA" />
      <path d="M170 86L170.0 76.0 M170 86L179.5 82.9 M170 86L175.9 94.1 M170 86L164.1 94.1 M170 86L160.5 82.9" stroke="#26313A" stroke-width="2.6" stroke-linecap="round" />
      <circle cx="170" cy="86" r="3.4" fill="#26313A" />
    </g>
  </g>
</template>
