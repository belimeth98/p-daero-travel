<script setup>
import AppIcon from './AppIcon.vue'

defineProps({
  label: { type: String, required: true },
  codeLabel: { type: String, default: '' },
})
const place = defineModel({ type: Object, required: true })
</script>

<template>
  <fieldset class="transport-location d-grid gap-3">
    <legend class="h5 d-flex align-items-center gap-2">
      <span class="icon-tile"><AppIcon name="pin" :size="20" /></span>
      {{ label }}
    </legend>
    <label class="d-grid gap-1">{{ label }} 이름
      <input v-model.trim="place.name" class="form-control" maxlength="150" required />
    </label>
    <label v-if="codeLabel" class="d-grid gap-1">{{ label }} TAGO {{ codeLabel }}
      <input v-model.trim="place.externalId" class="form-control" maxlength="50" required />
    </label>
    <div v-else class="row g-2">
      <label class="col-6">{{ label }} 위도
        <input v-model.number="place.latitude" class="form-control" type="number" step="any"
          min="-90" max="90" required />
      </label>
      <label class="col-6">{{ label }} 경도
        <input v-model.number="place.longitude" class="form-control" type="number" step="any"
          min="-180" max="180" required />
      </label>
    </div>
  </fieldset>
</template>

<style scoped>
.transport-location {
  min-width: 0;
  padding: 1rem;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--white);
}

.transport-location legend { margin-bottom: .75rem; }
.transport-location .icon-tile { width: 2.25rem; height: 2.25rem; }
</style>
