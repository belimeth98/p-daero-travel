<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { getExternalPlace } from '../api/tripGuide.js'
import PlaceSearchResults from './PlaceSearchResults.vue'

const props = defineProps({ tripId: { type: Number, required: true }, itemId: { type: Number, required: true }, preview: Object, disabled: Boolean })
const emit = defineEmits(['loaded', 'busy', 'session-expired'])
const result = ref(props.preview || null), busy = ref(false), error = ref('')
let disposed = false
const request = new AbortController()
onBeforeUnmount(() => { disposed = true; request.abort(); emit('busy', false) })
watch(() => props.preview, value => { result.value = value || null; error.value = '' })
async function load() {
  if (busy.value || props.disabled) return
  busy.value = true; error.value = ''; result.value = null
  emit('loaded', { itemId: props.itemId, preview: null }); emit('busy', true)
  try {
    const data = await getExternalPlace(props.tripId, props.itemId, request.signal)
    if (disposed) return
    result.value = data
    emit('loaded', { itemId: props.itemId, preview: data })
  } catch (issue) {
    if (disposed) return
    if (issue.response?.status === 401) emit('session-expired')
    else error.value = issue.response?.data?.error?.message || '장소 정보를 불러오지 못했어요. 연결한 ID와 일정은 유지돼요.'
  } finally { if (!disposed) { busy.value = false; emit('busy', false) } }
}
</script>

<template>
  <section class="my-3" aria-label="일정에 연결된 Google 장소">
    <p class="small text-secondary">Google 장소가 연결되어 있어요. 이름·주소는 요청할 때 다시 조회해요.</p>
    <PlaceSearchResults v-if="result" :result="result" :selected-ids="[]" :registration-actions="false" />
    <p v-if="error" class="text-danger" role="alert">{{ error }}</p>
    <button type="button" class="btn btn-guide-outline btn-sm" :disabled="busy || disabled" @click="load">{{ busy ? '장소 조회 중…' : result ? '장소 정보 다시 조회' : '연결한 장소 정보 조회' }}</button>
  </section>
</template>
