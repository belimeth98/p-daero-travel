<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { searchTransportLocations } from '../api/transport.js'
import { editAddress, isAddressSelected, selectAddress } from '../api/transportAddress.js'

defineProps({
  label: { type: String, required: true },
  // 시간표에서는 주소 대신 역·터미널 이름을 앞세우고, 연결된 뒤의 주소 요약은 숨긴다.
  stop: Boolean,
  hideSummary: Boolean,
})
const place = defineModel({ type: Object, required: true })
const route = useRoute()
const results = ref([])
const pending = ref(false)
const message = ref('')
const error = ref('')
const loginRequired = ref(false)
const hasMore = ref(false)
const selected = computed(() => isAddressSelected(place.value))
let request = null
let serial = 0

function invalidate() {
  serial++
  request?.abort()
  request = null
  pending.value = false
  results.value = []
  message.value = ''
  error.value = ''
  loginRequired.value = false
  hasMore.value = false
}
const query = computed({
  get: () => place.value.searchText ?? place.value.address ?? place.value.name ?? '',
  set: (value) => { invalidate(); place.value = editAddress(place.value, value) },
})

async function search() {
  const text = query.value.trim()
  if (text.length < 2) { error.value = '주소나 장소명을 두 글자 이상 입력해 주세요.'; return }
  invalidate()
  const id = serial
  const controller = new AbortController()
  request = controller
  pending.value = true
  try {
    const data = await searchTransportLocations(text, controller.signal)
    if (id !== serial || controller.signal.aborted) return
    results.value = data.results
    hasMore.value = data.has_more
    message.value = data.results.length ? '아래에서 정확한 주소를 선택해 주세요.' : '검색 결과가 없어요. 도로명과 건물번호 또는 더 자세한 장소명을 입력해 주세요.'
  } catch (e) {
    if (id !== serial || controller.signal.aborted) return
    const status = e.response?.status
    loginRequired.value = status === 401
    error.value = status === 401 ? '주소 검색은 로그인 후 사용할 수 있어요.'
      : status === 429 ? '검색 요청이 많아요. 잠시 후 다시 검색해 주세요.'
      : status === 504 ? '주소 검색이 지연되고 있어요. 다시 검색해 주세요.'
      : '주소를 검색하지 못했어요. 잠시 후 다시 시도해 주세요.'
  } finally {
    if (id === serial) pending.value = false
  }
}
function choose(result) {
  try {
    const next = selectAddress(place.value, result)
    invalidate()
    place.value = next
  } catch (e) { error.value = e.message }
}
onBeforeUnmount(invalidate)
</script>

<template>
  <div class="d-grid gap-2 address-search" :aria-busy="pending">
    <label class="d-grid gap-1">
      {{ label }} {{ stop ? '역·터미널 이름 또는 주소' : '주소' }}
      <input v-model="query" class="form-control" maxlength="200" required autocomplete="off"
        :placeholder="stop ? '역·터미널·공항 이름 또는 주소' : '도로명·지번 주소 또는 장소명'" @keydown.enter.prevent="search" />
    </label>
    <button type="button" class="btn btn-outline-secondary" :disabled="pending || query.trim().length < 2" @click="search">
      {{ pending ? '검색 중…' : `${label} ${stop ? '' : '주소 '}검색` }}
    </button>
    <p v-if="message" class="small text-secondary mb-0" role="status">{{ message }}</p>
    <ul v-if="results.length" class="list-unstyled d-grid gap-2 mb-0" :aria-label="`${label} 주소 검색 결과`">
      <li v-for="(result, index) in results" :key="index">
        <button type="button" class="address-result btn btn-outline-secondary w-100 text-start" @click="choose(result)">
          <strong class="d-block">{{ result.name }}</strong>
          <span v-if="result.address && result.address !== result.name" class="small d-block">{{ result.address }}</span>
          <span class="small text-secondary">이 주소 선택</span>
        </button>
      </li>
    </ul>
    <p v-if="hasMore" class="small text-secondary mb-0">결과가 더 있어요. 지역명과 건물번호를 추가하면 더 정확하게 찾을 수 있어요.</p>
    <div v-if="selected && !hideSummary" class="selected-address" role="status">
      <strong class="d-block">{{ place.addressName || place.name }}</strong>
      <span v-if="place.address !== (place.addressName || place.name)" class="d-block small">{{ place.address }}</span>
      <span class="small">이 주소로 교통편을 조회해요.</span>
    </div>
    <p v-if="selected || results.length" class="small text-secondary mb-0">주소 검색 제공: Kakao</p>
    <p v-if="error" class="small text-danger mb-0" role="alert">{{ error }}</p>
    <RouterLink v-if="loginRequired" :to="{ name: 'login', query: { next: route.path } }" class="btn btn-outline-secondary">로그인</RouterLink>
  </div>
</template>

<style scoped>
.address-search { min-width: 0; }
.address-result, .selected-address { overflow-wrap: anywhere; }
.selected-address { padding: .75rem; background: var(--accent); border-radius: .5rem; }
</style>
