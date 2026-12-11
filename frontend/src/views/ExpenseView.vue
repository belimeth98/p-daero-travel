<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { api, initializeCsrf } from '../api/client'
import {
  amount,
  expenseCategories,
  allRows,
  decimalUnits,
  unitsDecimal,
  serviceMessage,
} from '../api/viewHelpers'
const route = useRoute(),
  trip = ref(null),
  summary = ref(null),
  expenses = ref([]),
  loading = ref(false),
  error = ref(''),
  saving = ref(false),
  category = ref(''),
  date = ref(''),
  formCategory = ref('FOOD'),
  label = ref(''),
  money = ref('')
const currency = computed(() => trip.value?.base_currency_code || 'KRW')
const unconverted = computed(() =>
  Array.isArray(summary.value?.unconverted_items)
    ? summary.value.unconverted_items.length
    : Number(summary.value?.unconverted_items || 0),
)
const usage = computed(() =>
  summary.value &&
  !unconverted.value &&
  Number(summary.value.budget) > 0 &&
  summary.value.actual_total != null
    ? (Number(summary.value.actual_total) / Number(summary.value.budget)) * 100
    : null,
)
const visible = computed(() =>
  expenses.value.filter(
    (e) => !category.value || e.category === category.value,
  ),
)
const chartColors = [
  'var(--primary)',
  'var(--secondary)',
  'var(--accent-2)',
  'var(--accent)',
  'var(--ink)',
  'var(--line)',
]
const breakdown = computed(() => {
  if (unconverted.value || !expenses.value.length) return []
  const totals = {}
  let total = 0n
  for (const item of expenses.value) {
    const value = decimalUnits(item.amount)
    if (item.currency_code !== currency.value || value == null) return []
    totals[item.category] = (totals[item.category] || 0n) + value
    total += value
  }
  if (total <= 0n || decimalUnits(summary.value?.actual_total) !== total)
    return []
  let offset = 0
  return Object.entries(totals)
    .filter(([, value]) => value > 0n)
    .map(([code, value], i) => {
      const percent = Number((value * 1000000n) / total) / 10000
      const segment = {
        code,
        label: expenseCategories[code] || code,
        value: unitsDecimal(value),
        percent,
        offset,
        color: chartColors[i % chartColors.length],
      }
      offset += percent
      return segment
    })
})
let requestId = 0
async function load() {
  const id = ++requestId
  loading.value = true
  error.value = ''
  trip.value = null
  summary.value = null
  expenses.value = []
  try {
    const [a, b, c] = await Promise.all([
      api.get(`trips/${route.params.id}/`),
      api.get(`trips/${route.params.id}/expense-summary/`),
      allRows(`trips/${route.params.id}/expenses/`),
    ])
    if (id !== requestId) return
    trip.value = a.data
    summary.value = b.data
    expenses.value = c
  } catch (e) {
    if (id === requestId) error.value = serviceMessage(e)
  } finally {
    if (id === requestId) loading.value = false
  }
}
async function add() {
  saving.value = true
  error.value = ''
  try {
    await initializeCsrf()
    await api.post(`trips/${route.params.id}/expenses/`, {
      label: label.value.trim(),
      category: formCategory.value,
      spent_on: date.value,
      amount: money.value,
      currency_code: currency.value,
    })
    label.value = ''
    money.value = ''
    await load()
  } catch (e) {
    error.value = serviceMessage(e)
  } finally {
    saving.value = false
  }
}
watch(() => route.params.id, load, { immediate: true })
</script>
<template>
  <div class="workspace shell">
    <aside class="panel">
      <h2 class="h5">{{ trip?.title || '여행 지출' }}</h2>
      <p class="small text-secondary">{{ trip?.start_date || '날짜 미정' }}</p>
      <hr />
      <nav aria-label="여행 메뉴">
        <RouterLink class="sidebar-link" :to="`/trips/${route.params.id}`"
          ><AppIcon name="calendar" />여행 일정</RouterLink
        ><RouterLink class="sidebar-link" to="/destinations"
          ><AppIcon name="pin" />관광지</RouterLink
        ><span class="sidebar-link selected"
          ><AppIcon name="wallet" />지출 및 예산</span
        >
        <hr />
        <RouterLink to="/trips" class="sidebar-link"
          >← 내 여행 목록으로</RouterLink
        >
      </nav>
    </aside>
    <section class="workspace-main">
      <header class="page-heading">
        <div>
          <h1>지출 및 예산 관리</h1>
          <p>여행 예산을 설정하고, 지출 내역을 기록·관리해보세요.</p>
        </div>
        <span class="btn btn-outline-secondary"
          ><AppIcon name="coins" />통화 : {{ currency }}</span
        >
      </header>
      <ApiNotice :loading="loading" :error="error" @retry="load" />
      <div class="stats-grid">
        <article class="stat-card secondary-tint">
          <AppIcon name="coins" :size="38" />
          <div>
            <p>총 예산</p>
            <strong>{{ amount(summary?.budget, currency) }}</strong>
          </div>
        </article>
        <article class="stat-card accent-tint">
          <AppIcon name="wallet" :size="38" />
          <div>
            <p>총 지출</p>
            <strong>{{ amount(summary?.actual_total, currency) }}</strong>
          </div>
        </article>
        <article class="stat-card secondary-tint">
          <AppIcon name="chart" :size="38" />
          <div>
            <p>남은 예산</p>
            <strong>{{ amount(summary?.remaining, currency) }}</strong>
          </div>
        </article>
        <article class="stat-card accent-tint">
          <AppIcon name="percent" :size="38" />
          <div>
            <p>사용률</p>
            <strong>{{ usage == null ? '—' : `${usage.toFixed(1)}%` }}</strong>
          </div>
        </article>
      </div>
      <p v-if="unconverted" class="notice-panel">
        미환산 지출이 있어 표시된 금액은 전체 확정 금액이 아닙니다.
      </p>
      <div class="budget-charts">
        <section class="panel">
          <h2>예산 사용 현황</h2>
          <div class="chart-empty">
            <div class="empty-donut">
              <svg viewBox="0 0 120 120" aria-hidden="true">
                <circle
                  cx="60"
                  cy="60"
                  r="45"
                  fill="none"
                  stroke="var(--soft)"
                  stroke-width="19"
                />
                <circle
                  v-for="part in breakdown"
                  :key="part.code"
                  cx="60"
                  cy="60"
                  r="45"
                  fill="none"
                  :stroke="part.color"
                  stroke-width="19"
                  pathLength="100"
                  :stroke-dasharray="`${part.percent} ${100 - part.percent}`"
                  :stroke-dashoffset="-part.offset"
                  transform="rotate(-90 60 60)"
                /></svg
              ><span
                >총 지출<br /><strong>{{
                  amount(summary?.actual_total, currency)
                }}</strong></span
              >
            </div>
            <ul v-if="breakdown.length" class="chart-legend">
              <li v-for="part in breakdown" :key="part.code">
                <span
                  class="legend-dot"
                  :style="{ background: part.color }"
                ></span
                ><span
                  >{{ part.label
                  }}<small>{{ amount(part.value, currency) }}</small></span
                >
              </li>
            </ul>
            <p v-else>아래 지출 내역에서<br />항목별 금액을 확인하세요.</p>
          </div>
        </section>
        <section class="panel">
          <h2>예산 대비 지출</h2>
          <div class="budget-progress">
            <p class="text-end">
              {{ amount(summary?.actual_total, currency) }} /
              {{ amount(summary?.budget, currency) }}
            </p>
            <div
              class="budget-track"
              role="progressbar"
              :aria-valuenow="usage == null ? undefined : Math.min(usage, 100)"
              aria-valuemin="0"
              aria-valuemax="100"
              aria-label="예산 사용률"
            >
              <span :style="{ width: `${Math.min(usage || 0, 100)}%` }"></span>
            </div>
            <p class="text-end mt-2">
              {{ usage == null ? '사용률 미확인' : `${usage.toFixed(1)}%` }}
            </p>
          </div>
          <p class="summary-note">실제 지출과 예상 비용은 따로 관리합니다.</p>
        </section>
      </div>
      <div class="expense-bottom">
        <section class="panel">
          <div class="section-heading">
            <h2>지출 내역</h2>
            <select
              v-model="category"
              class="form-select w-auto"
              aria-label="지출 유형 필터"
            >
              <option value="">전체 카테고리</option>
              <option
                v-for="(name, code) in expenseCategories"
                :key="code"
                :value="code"
              >
                {{ name }}
              </option>
            </select>
          </div>
          <div class="table-responsive">
            <table class="table">
              <thead>
                <tr>
                  <th>날짜</th>
                  <th>카테고리</th>
                  <th>내용</th>
                  <th class="money">금액</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in visible" :key="item.id">
                  <td>{{ item.spent_on }}</td>
                  <td>
                    {{ expenseCategories[item.category] || item.category }}
                  </td>
                  <td>{{ item.label }}</td>
                  <td class="money">
                    {{ amount(item.amount, item.currency_code) }}
                  </td>
                </tr>
                <tr v-if="!visible.length">
                  <td colspan="4" class="text-center text-secondary py-5">
                    표시할 지출 내역이 없어요.
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <section class="panel">
          <h2>지출 추가</h2>
          <form class="expense-form mt-4" @submit.prevent="add">
            <label
              >날짜<input
                v-model="date"
                type="date"
                required
                class="form-control mt-2" /></label
            ><label
              >카테고리<select v-model="formCategory" class="form-select mt-2">
                <option
                  v-for="(name, code) in expenseCategories"
                  :key="code"
                  :value="code"
                >
                  {{ name }}
                </option>
              </select></label
            ><label
              >내용<input
                v-model="label"
                required
                maxlength="150"
                class="form-control mt-2"
                placeholder="지출 내용을 입력해 주세요" /></label
            ><label
              >금액 ({{ currency }})<input
                v-model="money"
                type="text"
                inputmode="decimal"
                pattern="[0-9]+([.][0-9]{1,4})?"
                maxlength="23"
                required
                class="form-control mt-2"
                placeholder="0" /></label
            ><button class="btn btn-primary mt-2" :disabled="!trip || saving">
              {{ saving ? '저장 중…' : '추가하기' }}
            </button>
          </form>
        </section>
      </div>
    </section>
  </div>
</template>
