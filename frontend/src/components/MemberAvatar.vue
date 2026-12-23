<script setup>
import { computed, ref } from 'vue'
import defaultAvatar from '../assets/default-avatar.webp'

const props = defineProps({ src: { type: String, default: null }, size: { type: Number, default: 44 } })
const failedSource = ref(null)
const imageSource = computed(() => props.src && props.src !== failedSource.value ? props.src : defaultAvatar)
function fallback(event) {
  const source = event.currentTarget.getAttribute('src')
  if (source === props.src) failedSource.value = source
}
</script>

<template>
  <img :key="imageSource" :src="imageSource" class="member-avatar" alt="" aria-hidden="true"
    :width="size" :height="size" :style="{ width: `${size}px`, height: `${size}px`, flexBasis: `${size}px` }" loading="lazy" decoding="async" @error="fallback" />
</template>

<style scoped>
.member-avatar { flex-grow:0; flex-shrink:0; border-radius:50%; object-fit:cover }
</style>
