<script setup>
import AppIcon from './AppIcon.vue'
import TransportAddressSearch from './TransportAddressSearch.vue'
import TransportTimetableLocation from './TransportTimetableLocation.vue'

defineProps({
  label: { type: String, required: true },
  codeLabel: { type: String, default: '' },
  timetableMode: { type: String, default: '' },
})
const place = defineModel({ type: Object, required: true })
</script>

<template>
  <fieldset class="transport-location d-grid gap-3">
    <legend class="h5 d-flex align-items-center gap-2">
      <span class="icon-tile"><AppIcon name="pin" :size="20" /></span>
      {{ label }}
    </legend>
    <TransportTimetableLocation v-if="codeLabel" v-model="place" :label="label" :mode="timetableMode" :code-label="codeLabel" />
    <TransportAddressSearch v-else v-model="place" :label="label" />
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
