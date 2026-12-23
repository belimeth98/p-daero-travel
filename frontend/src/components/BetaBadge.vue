<script setup>
// 완성되지 않은 시범 기능에 붙이는 표시. 해외 관련 기능에 쓴다.
defineProps({ label: { type: String, default: '해외 기능은 아직 완성되지 않은 시범 기능이에요.' } })
</script>

<template>
  <span class="beta-badge" :title="label"><span aria-hidden="true">Beta</span><span class="visually-hidden">베타 · {{ label }}</span></span>
</template>

<style scoped>
.beta-badge {
  display: inline-flex;
  align-items: center;
  margin-inline-start: .4rem;
  padding: .05rem .5rem;
  border: 1px solid #d97706;
  border-radius: 999px;
  background: #fff7e6;
  color: #92400e;
  font-size: .72rem;
  font-weight: 700;
  line-height: 1.5;
  letter-spacing: .02em;
  vertical-align: middle;
  white-space: nowrap;
}
</style>
