<script setup>
import { ref, watch } from 'vue'
import { confirmState, settleConfirm } from '../api/confirm.js'

const dialog = ref(null)
watch(() => confirmState.open, (open) => {
  if (open && !dialog.value?.open) dialog.value?.showModal()
  if (!open && dialog.value?.open) dialog.value.close()
})
</script>

<template>
  <dialog ref="dialog" class="confirm-dialog" aria-labelledby="confirm-message" @cancel.prevent="settleConfirm(false)">
    <p id="confirm-message" class="mb-3">{{ confirmState.message }}</p>
    <div class="d-flex justify-content-end gap-2">
      <button type="button" class="btn btn-outline-secondary" @click="settleConfirm(false)">취소</button>
      <button type="button" class="btn btn-outline-danger" @click="settleConfirm(true)">{{ confirmState.confirmLabel }}</button>
    </div>
  </dialog>
</template>

<style scoped>
.confirm-dialog {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  max-width: min(420px, calc(100vw - 32px));
}
.confirm-dialog::backdrop {
  background: rgba(0, 0, 0, 0.35);
}
</style>
