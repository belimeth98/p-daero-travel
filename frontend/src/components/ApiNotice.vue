<script setup>
defineProps({ loading: Boolean, error: String, retryable: { type: Boolean, default: true } })
defineEmits(['retry'])
</script>
<template>
  <div v-if="loading" class="state-panel" role="status">
    정보를 불러오고 있어요…
  </div>
  <div v-else-if="error" class="notice-panel" role="alert">
    <span>{{ error }}</span
    ><button v-if="retryable" type="button" class="btn btn-outline-secondary btn-sm" @click="$emit('retry')">
      다시 시도
    </button>
  </div>
</template>
