<script setup>
import { computed, ref } from 'vue'
import defaultAvatar from '../assets/default-avatar.svg'

const props = defineProps({ src: { type: String, default: null } })
const failedSource = ref(null)
const imageSource = computed(() => props.src && props.src !== failedSource.value ? props.src : defaultAvatar)
function fallback(event) {
  const source = event.currentTarget.getAttribute('src')
  if (source === props.src) failedSource.value = source
}
</script>

<template>
  <img :key="imageSource" :src="imageSource" class="member-avatar" alt="" aria-hidden="true"
    width="44" height="44" loading="lazy" decoding="async" @error="fallback" />
</template>

<style scoped>
.member-avatar { width:44px; height:44px; flex:0 0 44px; border-radius:50%; object-fit:cover; background:#eef2e8 }
</style>
