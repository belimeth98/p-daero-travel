<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { RouterLink } from 'vue-router'
import DestinationImage from './DestinationImage.vue'
import { api } from '../api/client.js'
import { placeMapLabel, placeMapLink } from '../api/placeLinks.js'

const props = defineProps({ sessionId: { type: Number, default: null }, name: { type: String, required: true }, destinationId: { type: Number, default: null }, countryCode: { type: String, default: '' }, cityName: { type: String, default: '' } })

// 목록에 있는 장소는 상세 API를, 그 밖의 이름은 상담 미리보기 API를 쓴다.
async function fetchPreview() {
  if (!props.destinationId) return (await api.get(`ai/sessions/${props.sessionId}/place-preview/`, { params: { name: props.name } })).data
  const { data: place } = await api.get(`destinations/${props.destinationId}/`)
  if (!place.image_url) {
    const photo = await api.get(`destinations/${props.destinationId}/photo/`).then((response) => response.data).catch(() => null)
    if (photo?.image_url) Object.assign(place, photo)
  }
  const text = (place.description ?? '').replace(/\s+/g, ' ').trim()
  return { ...place, found: true, destination_id: place.id, description: text.length > 160 ? `${text.slice(0, 160)}…` : text }
}
const open = ref(false), data = ref(null), failed = ref(false), position = ref({})
const mapCountry = computed(() => data.value?.country_code || props.countryCode)
const mapLink = computed(() => placeMapLink(props.name, mapCountry.value, data.value?.city_name || props.cityName))
const mapLabel = computed(() => placeMapLabel(mapCountry.value))
const needsMap = computed(() => failed.value || (data.value && (!data.value.destination_id || !data.value.description || !data.value.image_url)))
const word = ref(null), card = ref(null)
let timer = 0, loading = false
const id = `place-mention-${Math.random().toString(36).slice(2, 9)}`

// 카드는 대화창의 스크롤 영역에 잘리지 않도록 화면 좌표에 띄운다.
function place() {
  const box = word.value?.getBoundingClientRect()
  if (!box) return
  const width = Math.min(280, window.innerWidth - 16)
  const height = card.value?.offsetHeight ?? 260
  const below = box.bottom + 6
  const top = below + height > window.innerHeight && box.top - height - 6 > 0 ? box.top - height - 6 : below
  position.value = { top: `${Math.max(8, top)}px`, left: `${Math.min(Math.max(8, box.left), window.innerWidth - width - 8)}px`, width: `${width}px` }
}
async function show() {
  clearTimeout(timer)
  if (!open.value) {
    open.value = true
    window.addEventListener('scroll', close, true)
    window.addEventListener('keydown', onKey)
  }
  await nextTick(); place()
  if (data.value || loading) return
  loading = true; failed.value = false
  try {
    data.value = await fetchPreview()
  } catch {
    failed.value = true
  } finally {
    loading = false
    await nextTick(); place()
  }
}
function close(event) {
  if (event?.type === 'scroll' && card.value?.contains(event.target)) return
  clearTimeout(timer)
  open.value = false
  window.removeEventListener('scroll', close, true)
  window.removeEventListener('keydown', onKey)
}
const onKey = (event) => { if (event.key === 'Escape') close() }
// 글자에서 카드로 마우스를 옮길 시간을 준다.
const later = () => { clearTimeout(timer); timer = setTimeout(close, 200) }
onBeforeUnmount(() => close())
</script>

<template><button ref="word" type="button" class="place-mention" :aria-expanded="open" :aria-describedby="open ? id : undefined" @mouseenter="show" @mouseleave="later" @focus="show" @blur="later" @click="show">{{ name }}</button><Teleport to="body"><div v-if="open" :id="id" ref="card" class="place-card-pop" role="tooltip" :style="position" @mouseenter="show" @mouseleave="later" @focusin="show" @focusout="later">
  <strong>{{ name }}</strong>
  <p v-if="failed" class="pop-text">정보를 불러오지 못했어요.</p>
  <p v-else-if="!data" class="pop-text">불러오는 중…</p>
  <template v-else-if="data.found">
    <DestinationImage :place="data" />
    <p class="pop-text">{{ data.description || '등록된 설명이 없어요.' }}</p>
    <small v-if="data.description && data.description_license" class="pop-source"><a :href="data.description_source_url" target="_blank" rel="noopener noreferrer">{{ data.description_attribution }}</a> · <a :href="data.description_license_url" target="_blank" rel="noopener noreferrer">{{ data.description_license }}</a></small>
    <RouterLink v-if="data.destination_id" :to="{ name: 'destination-detail', params: { id: data.destination_id } }" @click="close()">자세히 보기</RouterLink>
    <small v-else class="pop-source">설명 제공 · 한국관광공사 TourAPI</small>
  </template>
  <p v-else class="pop-text">이 장소의 설명과 사진을 찾지 못했어요.</p>
  <a v-if="needsMap && mapLink" :href="mapLink" target="_blank" rel="noopener noreferrer">{{ mapLabel }}에서 찾기 ↗</a>
</div></Teleport></template>

<style scoped>
.place-mention { display: inline; padding: 0 .15rem; border: 0; border-bottom: 2px solid #7bb04d; border-radius: .2rem; background: #e4f0d0; color: inherit; font: inherit; font-weight: 700; cursor: help; white-space: normal; text-align: left; }
.place-mention:hover, .place-mention:focus-visible, .place-mention[aria-expanded='true'] { background: #cfe5ac; }
.place-card-pop { position: fixed; z-index: 1080; max-height: calc(100vh - 16px); overflow-y: auto; padding: .8rem; border: 1px solid var(--line); border-radius: .8rem; background: var(--white); box-shadow: 0 12px 28px rgb(38 49 58 / 18%); font-size: .85rem; white-space: normal; }
.place-card-pop > a { display: block; margin-top: .4rem; }
.place-card-pop :deep(.destination-photo) { margin-top: .5rem; }
.place-card-pop :deep(.destination-photo__frame) { height: 150px; }
.pop-text { margin: .5rem 0; line-height: 1.55; }
.pop-source { display: block; color: var(--muted); }
</style>
