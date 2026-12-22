<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { matchingCities } from '../api/citySearch.js'

const props = defineProps({
  id: { type: String, default: 'city' },
  modelValue: { type: [String, Number], default: '' },
  cities: { type: Array, default: () => [] },
  disabled: Boolean,
  loading: Boolean,
  label: { type: String, default: undefined },
  // 빈 값을 고를 수 있는 항목 이름. 빈 문자열이면 항목을 숨긴다.
  allLabel: { type: String, default: '모든 도시' },
  placeholder: { type: String, default: '도시명 검색 (전체)' },
  // 입력을 바꾸면 이전 선택을 바로 해제해 다른 도시가 저장되지 않게 한다.
  clearOnType: Boolean,
})
const emit = defineEmits(['update:modelValue'])
const root = ref(null), input = ref(null), options = ref(null)
const text = ref(''), open = ref(false), searching = ref(false), active = ref(-1), error = ref('')
const selected = computed(() => props.cities.find(city => String(city.id) === String(props.modelValue)))
const selectedLabel = computed(() => selected.value?.name_ko || '')
const choices = computed(() => {
  const rows = matchingCities(props.cities, searching.value ? text.value : '')
  return !props.allLabel || (searching.value && text.value.trim()) ? rows : [{ id: '', name_ko: props.allLabel }, ...rows]
})
const pending = computed(() => !!text.value.trim() && text.value !== selectedLabel.value)
const listId = computed(() => `${props.id}-options`)
const optionId = index => `${props.id}-option-${index}`

function reset() {
  text.value = selectedLabel.value
  searching.value = false; open.value = false; active.value = -1; error.value = ''
}
// 입력 중에 스스로 선택을 해제한 경우에는 입력한 글자를 되돌리지 않는다.
let clearedByTyping = false
watch(() => props.modelValue, () => {
  if (clearedByTyping) clearedByTyping = false
  else reset()
})
watch([() => props.cities, () => props.disabled], reset, { immediate: true })

async function revealActive() {
  await nextTick()
  options.value?.querySelector(`[id="${optionId(active.value)}"]`)?.scrollIntoView({ block: 'nearest' })
}
function show() {
  if (props.disabled) return
  open.value = true
  active.value = Math.max(0, choices.value.findIndex(city => String(city.id) === String(props.modelValue)))
  revealActive()
}
function choose(city) {
  text.value = city.id === '' ? '' : city.name_ko
  searching.value = false; error.value = ''
  emit('update:modelValue', String(city.id))
  input.value?.focus()
  open.value = false; active.value = -1
}
function clear() { choose({ id: '', name_ko: '' }) }
function type(event) {
  text.value = event.target.value
  error.value = ''; searching.value = true; open.value = true; active.value = 0
  if ((props.clearOnType || !text.value.trim()) && String(props.modelValue) !== '') {
    clearedByTyping = true
    emit('update:modelValue', '')
  }
}
function validate() {
  if (props.disabled || !pending.value) return true
  error.value = '목록에서 도시를 선택하거나 입력을 지워 주세요.'
  input.value?.focus(); open.value = true
  return false
}
function keydown(event) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.key === 'Escape') {
    event.preventDefault(); event.stopPropagation(); reset()
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    if (!open.value) show()
    else if (choices.value.length) active.value = (active.value + (event.key === 'ArrowDown' ? 1 : -1) + choices.value.length) % choices.value.length
    revealActive()
  } else if (event.key === 'Enter' && open.value) {
    event.preventDefault(); event.stopPropagation()
    if (choices.value[active.value]) choose(choices.value[active.value])
    else validate()
  } else if (event.key === 'Tab') open.value = false
}
function outside(event) { if (!root.value?.contains(event.target)) open.value = false }
function focusout(event) { if (!root.value?.contains(event.relatedTarget)) open.value = false }
onMounted(() => document.addEventListener('pointerdown', outside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))
defineExpose({ reset, validate })
</script>

<template>
  <div ref="root" class="city-search" @focusout="focusout">
    <div class="city-search-control">
      <input :id="id" ref="input" class="form-control" :value="text" :disabled="disabled" maxlength="100" autocomplete="off"
        :placeholder="loading ? '도시 불러오는 중…' : placeholder" :aria-label="label" role="combobox" aria-autocomplete="list"
        :aria-expanded="open" :aria-controls="listId" :aria-activedescendant="open && choices[active] ? optionId(active) : undefined"
        :aria-invalid="!!error" :aria-describedby="error ? `${id}-error` : undefined"
        @focus="show" @input="type" @keydown="keydown">
      <div class="city-search-actions">
        <button v-if="text || modelValue" type="button" :disabled="disabled" aria-label="도시 선택 해제" @click="clear">×</button>
        <button type="button" :disabled="disabled" :aria-label="open ? '도시 목록 닫기' : '도시 목록 열기'" :aria-expanded="open" :aria-controls="listId" @click="open ? open = false : show()"><AppIcon name="down" :size="14" /></button>
      </div>
    </div>
    <div v-if="open && !disabled" class="city-search-popup">
      <p class="city-search-hint">{{ searching && text.trim() ? `${choices.length}개 도시` : '도시 이름을 입력해 빠르게 찾아보세요' }}</p>
      <div :id="listId" ref="options" class="city-search-options" role="listbox" aria-label="도시 검색 결과">
        <button v-for="(city, index) in choices" :id="optionId(index)" :key="city.id" type="button" role="option" tabindex="-1"
          :aria-selected="String(city.id) === String(modelValue)" :class="{ active: active === index }" @pointerdown.prevent @click="choose(city)">{{ city.name_ko }}</button>
      </div>
      <p v-if="!choices.length" class="city-search-empty" role="status">일치하는 도시가 없어요. 다른 이름으로 검색해 주세요.</p>
    </div>
    <p v-if="error" :id="`${id}-error`" class="small text-danger mt-1 mb-0" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.city-search { position: relative; min-width: 0; }
.city-search-control { position: relative; }
.city-search-control input { padding-right: 3.7rem; }
.city-search-actions { position: absolute; right: .4rem; top: 0; bottom: 0; display: flex; align-items: center; gap: .1rem; }
.city-search-actions button { display: grid; place-items: center; width: 1.4rem; height: 1.8rem; border: 0; padding: 0; background: transparent; color: var(--muted); border-radius: .3rem; }
.city-search-actions button:hover:not(:disabled) { background: var(--soft); }
.city-search-actions button:disabled { opacity: .5; }
.city-search-popup { position: absolute; top: calc(100% + .3rem); left: 0; min-width: 100%; width: max-content; max-width: min(23rem, 85vw); z-index: 30; border: 1px solid var(--line); border-radius: .7rem; background: var(--white); box-shadow: 0 8px 24px #24313c1a; overflow: hidden; }
.city-search-hint { padding: .7rem .85rem; margin: 0; font-size: .75rem; color: var(--muted); border-bottom: 1px solid var(--line); }
.city-search-options { max-height: 16rem; overflow-y: auto; overscroll-behavior: contain; }
.city-search-options button { display: block; width: 100%; border: 0; border-radius: 0; padding: .65rem .85rem; text-align: left; font-size: .9rem; background: var(--white); color: var(--ink); overflow-wrap: anywhere; }
.city-search-options button:hover, .city-search-options button.active { background: var(--soft); }
.city-search-options button[aria-selected='true'] { font-weight: 700; color: #3d5a1d; background: var(--accent); }
.city-search-empty { padding: .85rem; margin: 0; font-size: .85rem; color: var(--muted); max-width: 22rem; }
</style>
