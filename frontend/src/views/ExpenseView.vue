<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { api } from '../api/client'
import { tripError, writeTrip } from '../api/trips'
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
const codes = ref([]), original = ref(''), manual = ref(''), editing = ref(null)
const start = ref(''), end = ref(''), applied = ref({}), filterError = ref('')
const filtered = computed(() => !!(applied.value.start_date || applied.value.end_date))
function applyPeriod(reset = false) {
  if (reset) start.value = end.value = ''
  if (start.value && end.value && start.value > end.value) {
    filterError.value = '종료일은 시작일과 같거나 이후여야 합니다.'
    return
  }
  filterError.value = ''
  applied.value = { start_date: start.value || undefined, end_date: end.value || undefined }
  load()
}
const reference = ref(null), checking = ref(false), note = ref(''), formError = ref('')
const path = computed(() => 'trips/' + route.params.id + '/expenses/')
const currency = computed(() => trip.value?.base_currency_code || 'KRW')
const unconverted = computed(() =>
  Array.isArray(summary.value?.unconverted_items)
    ? summary.value.unconverted_items.length
    : Number(summary.value?.unconverted_items || 0),
)
const usage = computed(() =>
  summary.value &&
  !filtered.value &&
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
    const value = decimalUnits(item.converted_amount)
    if (value == null) return []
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
    const [a, b, c, currencies] = await Promise.all([
      api.get(`trips/${route.params.id}/`),
      api.get(`trips/${route.params.id}/expense-summary/`, { params: applied.value }),
      allRows(path.value, { params: applied.value }),
      allRows('currencies/'),
    ])
    if (id !== requestId) return
    if (a.data.plan_version !== b.data.plan_version) {
      error.value = '여행 정보가 변경됐어요. 다시 불러와 주세요.'
      return
    }
    trip.value = a.data
    codes.value = currencies
    if (!original.value) original.value = currency.value
    summary.value = b.data
    expenses.value = c
  } catch (e) {
    if (id === requestId) error.value = serviceMessage(e)
  } finally {
    if (id === requestId) loading.value = false
  }
}
let lookup = 0
watch([original, date, currency], () => {
  lookup++
  reference.value = null
  checking.value = false
})
function edit(row = null) {
  editing.value = row?.id ?? null
  original.value = row?.currency_code || currency.value
  date.value = row?.spent_on || ''
  formCategory.value = row?.category || 'FOOD'
  label.value = row?.label || ''
  note.value = row?.note || ''
  money.value = row ? String(row.amount).replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '') : ''
  manual.value = row?.rate_source === 'MANUAL' ? row.exchange_rate : ''
  formError.value = ''
  reference.value = null
}
async function checkRate() {
  const token = ++lookup
  checking.value = true
  try {
    const { data } = await api.get('exchange-rates/', { params: {
      from_currency: original.value, to_currency: currency.value, requested_date: date.value || undefined,
    } })
    if (lookup === token) reference.value = data
  } catch (e) {
    if (lookup === token) reference.value = { message: tripError(e) }
  } finally {
    if (lookup === token) checking.value = false
  }
}
async function save(remove = null) {
  if (!trip.value || saving.value) return
  if (remove && !window.confirm('이 지출을 삭제할까요?')) return
  const id = remove?.id || editing.value
  const data = {
    label: label.value.trim(), category: formCategory.value, spent_on: date.value,
    amount: money.value, currency_code: original.value, note: note.value,
    manual_rate: original.value === currency.value ? null : manual.value.trim() || null,
  }
  saving.value = true
  formError.value = ''
  const current = path.value
  try {
    await writeTrip(remove ? 'delete' : id ? 'patch' : 'post', current + (id ? id + '/' : ''),
      { version: trip.value.plan_version, data })
    if (current !== path.value) return
    edit()
    await load()
  } catch (e) {
    if (current === path.value) {
      formError.value = tripError(e)
      if (e.response?.status === 409) error.value = formError.value
    }
  } finally {
    saving.value = false
  }
}
watch(() => route.params.id, () => {
  edit()
  original.value = ''
  category.value = ''
  applyPeriod(true)
}, { immediate: true })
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
        ><RouterLink class="sidebar-link" :to="`/trips/${route.params.id}/visits`"
          ><AppIcon name="pin" />방문 기록</RouterLink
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
      <form class="panel d-flex flex-wrap gap-3 align-items-end mb-3" @submit.prevent="applyPeriod()">
        <label>지출 시작일<input type="date" class="form-control mt-1" v-model="start" /></label>
        <label>지출 종료일<input type="date" class="form-control mt-1" v-model="end" /></label>
        <button class="btn btn-primary" :disabled="loading || saving">기간 적용</button>
        <button type="button" class="btn btn-outline-secondary" :disabled="loading || saving" @click="applyPeriod(true)">전체 기간</button>
        <span v-if="filterError" role="alert" class="text-danger">{{ filterError }}</span>
      </form>
      <p v-if="filtered" class="small text-secondary">
        {{ applied.start_date || '처음' }} ~ {{ applied.end_date || '마지막' }} 지출입니다.
        잔액과 사용률은 전체 기간에서 확인하세요.
      </p>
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
            <p>{{ unconverted ? '환산 완료분' : filtered ? '기간 지출' : '총 지출' }}</p>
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
        미환산 {{ unconverted }}건을 제외한 합계입니다. 지출 수정에서 환율을 입력할 수 있어요.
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
          <div v-if="!filtered" class="budget-progress">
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
          <p v-else class="text-secondary">선택 기간 지출 {{ amount(summary?.actual_total, currency) }}</p>
          <p class="summary-note">여행 전체 예상 교통비 {{ amount(summary?.estimated_total, currency) }}
            <span v-if="summary?.estimated_unknown_count"> · 미확인 {{ summary.estimated_unknown_count }}건 제외</span>
            <br />이동 구간 {{ amount(summary?.segment_estimated_total, currency) }}
            · 항공 {{ amount(summary?.flight_estimated_total, currency) }}
            <span v-if="summary?.flight_unknown_count"> (금액 미입력·외화 항공편 {{ summary.flight_unknown_count }}건 제외)</span>
          </p>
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
                  <th class="money">금액</th><th>관리</th>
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
                    <small v-if="item.currency_code !== currency" class="d-block text-secondary">
                      {{ item.converted_amount == null ? '미환산' : amount(item.converted_amount, currency) }}
                    </small>
                  </td>
                  <td>
                    <button class="btn btn-sm btn-outline-secondary" :disabled="saving" @click="edit(item)">수정</button>
                    <button class="btn btn-sm btn-outline-danger" :disabled="saving" @click="save(item)">삭제</button>
                  </td>
                </tr>
                <tr v-if="!visible.length">
                  <td colspan="5" class="text-center text-secondary py-5">
                    표시할 지출 내역이 없어요.
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <section class="panel">
          <h2>{{ editing ? '지출 수정' : '지출 추가' }}</h2>
          <p v-if="formError" class="notice-panel" role="alert">{{ formError }}</p>
          <form class="expense-form mt-4" @submit.prevent="save()">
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
              >원본 통화<select v-model="original" class="form-select mt-2" required @change="manual = ''">
                <option v-for="c in codes" :key="c.code" :value="c.code">{{ c.code }} · {{ c.name }}</option>
              </select></label>
            <label>금액 ({{ original }})<input
                v-model="money"
                type="text"
                inputmode="decimal"
                pattern="[0-9]+([.][0-9]{1,4})?"
                maxlength="23"
                required
                class="form-control mt-2"
                placeholder="0" /></label
            >
            <div v-if="original && original !== currency" class="d-grid gap-2">
              <label>직접 입력 환율 (1 {{ original }}당 {{ currency }})
                <input v-model="manual" inputmode="decimal" class="form-control mt-2" placeholder="비우면 미환산으로 저장" />
              </label>
              <button type="button" class="btn btn-outline-secondary" :disabled="checking || !date" @click="checkRate">
                {{ checking ? '조회 중…' : '지출일 참고 환율 보기' }}
              </button>
              <p v-if="reference" class="small mb-0" role="status">
                {{ reference.available ? 'Frankfurter · ' + reference.rate_date + ' · ' + reference.rate + ' ' + currency + ' (참고용, 자동 저장 안 됨)' : reference.message }}
              </p>
            </div>
            <label>메모<input v-model="note" class="form-control mt-2" maxlength="5000" /></label>
            <button class="btn btn-primary mt-2" :disabled="!trip || saving || !!error">
              {{ saving ? '저장 중…' : editing ? '수정 완료' : '추가하기' }}
            </button>
            <button v-if="editing" type="button" class="btn btn-outline-secondary" @click="edit()">취소</button>
          </form>
        </section>
      </div>
    </section>
  </div>
</template>
