<script setup>
import { computed } from 'vue'
import { roadModes, timetableModes } from '../api/transport.js'
import { amount } from '../api/viewHelpers.js'

const props = defineProps({
  result: { type: Object, required: true },
  embedded: Boolean,
})

const providerLabels = {
  KAKAO_MOBILITY: '카카오모빌리티', TMAP: '티맵', ODSAY: 'ODsay', TAGO: '국가대중교통정보(TAGO)',
  OPINET: '오피넷', MANUAL: '직접 입력', PDAERO: 'P대로',
}
const serviceLabels = { EXPRESS_BUS: '고속버스', INTERCITY_BUS: '시외버스', CITY_BUS: '시내버스' }
const timeLabels = { ESTIMATED: '예상', SCHEDULED: '시간표', REALTIME: '실시간' }
const costLabels = { FARE: '운임', TOLL: '통행료', FUEL: '연료비', PARKING: '주차비', TOTAL: '전체 비용' }
const priceLabels = { REFERENCE: '참고', ESTIMATE: '예상' }
const verificationLabels = {
  PARTIAL: '일부 정보 미확인', UNVERIFIED: '미검증', UNSUPPORTED: '미지원', WALK_ONLY: '도보만 조회됨',
}
const warningLabels = {
  CURRENT_ROAD_ESTIMATE: '자동차 예상 시간은 조회 시점의 교통 상황을 기준으로 해요.',
  TRANSIT_TIME_NOT_DATE_SPECIFIC: '대중교통 예상 시간에는 입력한 날짜의 운행 여부가 반영되지 않아요.',
  TAGO_INVALID_ROWS_SKIPPED: '시간을 확인할 수 없는 일부 운행편은 결과에서 제외됐어요.',
  TAGO_RESULTS_TRUNCATED: '조회 한도에 도달해 일부 운행편만 표시해요.',
  OPINET_PRICE_DATE_UNAVAILABLE: '오피넷 유가 기준일을 확인할 수 없어요.',
  FUEL_PRICE_UNAVAILABLE: '유가를 확인할 수 없어요.',
  CAR_TOTAL_UNAVAILABLE: '일부 자동차 경로의 전체 비용을 확인할 수 없어요.',
  UNSUPPORTED_MODE: '선택한 조건에서 조회할 수 없는 교통수단이 있어요.',
  UPSTREAM_TIMEOUT: '일부 교통편의 응답을 받는 데 시간이 오래 걸려요. 잠시 후 다시 조회해 주세요.',
  RATE_LIMITED: '조회 요청이 많아요. 잠시 후 다시 조회해 주세요.',
  NO_COMPATIBLE_ROUTES: '선택한 조건에 맞는 교통편을 찾지 못했어요.',
}
const reasonLabels = {
  WALK_ONLY: '요청한 대중교통 대신 도보 경로만 조회됐어요.',
  BUDGET_UNVERIFIED: '예산 상한을 충족하는지 확인할 수 없어요.',
  ARRIVAL_UNVERIFIED: '도착 마감 시간을 지킬 수 있는지 확인할 수 없어요.',
  ROUTE_UNVERIFIED: '경로를 확인할 수 없어요.',
  OPTION_EXPIRED: '후보의 유효 시간이 지났어요.',
  COMPARISON_UNAVAILABLE: '시간·일행 비용·환승 중 비교에 필요한 정보가 부족해요.',
  WAITING_BASIS_DIFFERS: '추천 후보와 대기 시간 포함 기준이 달라요.',
}

const clock = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
})
const distance = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 3 })
const warnings = computed(() => {
  const values = Array.isArray(props.result.warnings) ? props.result.warnings : []
  const messages = values.filter((value) => typeof value === 'string' && value.trim()).map((value) => {
    if (Object.hasOwn(warningLabels, value)) return warningLabels[value]
    return /^[A-Z0-9_]+$/.test(value) ? '일부 교통편 정보를 확인하지 못했어요.' : value
  })
  return [...new Set(messages)]
})

const groups = computed(() => {
  const { recommended, alternatives = [], options, unranked = [] } = props.result
  const featured = [recommended, ...alternatives].filter(Boolean)
  const featuredIds = new Set(featured.map((option) => option.option_id))
  const unrankedIds = new Set(unranked.map((option) => option.option_id))
  return [
    { label: '추천 교통편', options: recommended ? [recommended] : [] },
    { label: '대안 교통편', options: alternatives },
    { label: featured.length || unranked.length ? '기타 교통편' : '',
      options: options.filter((option) => !featuredIds.has(option.option_id) && !unrankedIds.has(option.option_id)) },
    { label: '비교 기준 미충족', options: unranked },
  ].filter((group) => group.options.length)
})

function showTime(value) {
  const timestamp = value ? Date.parse(value) : NaN
  return Number.isFinite(timestamp) ? clock.format(timestamp) : '미확인'
}

function showDuration(seconds) {
  if (seconds == null) return '미확인'
  const minutes = Math.ceil(seconds / 60)
  const hours = Math.floor(minutes / 60)
  return hours ? `${hours}시간 ${minutes % 60}분` : `${minutes}분`
}

function modeLabel(option) {
  return serviceLabels[option.transport_service_type] ?? roadModes[option.mode] ?? timetableModes[option.mode]?.label ?? '기타 교통편'
}

function costText(cost, mode) {
  if (cost?.amount == null || !cost.currency_code) return '미확인'
  const scope = cost.cost_basis === 'PER_PERSON' ? '1인 기준'
    : cost.cost_basis === 'GROUP' ? (mode === 'CAR' ? '1대 기준' : '일행 전체') : null
  return [amount(cost.amount, cost.currency_code), scope, priceLabels[cost.price_kind]].filter(Boolean).join(' · ')
}
</script>

<template>
  <section :class="embedded ? 'mt-3' : 'panel mt-4'" aria-labelledby="transport-results">
    <div class="d-flex flex-wrap align-items-baseline gap-2 mb-3">
      <component :is="embedded ? 'h4' : 'h2'" id="transport-results" class="h5 mb-0">교통편 조회 결과</component>
      <span v-if="result.options.length" class="text-secondary small" role="status">{{ result.options.length }}건</span>
    </div>

    <ul v-if="warnings.length" class="alert alert-warning ps-5" aria-label="조회 안내">
      <li v-for="message in warnings" :key="message">{{ message }}</li>
    </ul>
    <p v-if="!result.options.length" class="mb-0" role="status">조건에 맞는 교통편이 없어요.</p>

    <div v-for="group in groups" :key="group.label" class="mb-3">
      <component :is="embedded ? 'h5' : 'h3'" v-if="group.label" class="h6">{{ group.label }}</component>
      <ul class="transport-results list-unstyled mb-0" :class="{ 'transport-results-embedded': embedded }">
      <li v-for="option in group.options" :key="option.option_id" class="transport-option">
        <div class="d-flex flex-wrap align-items-baseline gap-2 mb-2">
          <strong>{{ modeLabel(option) }}</strong>
          <span v-if="verificationLabels[option.verification_status]" class="small text-secondary">
            {{ verificationLabels[option.verification_status] }}
          </span>
        </div>
        <p class="fw-semibold mb-3">{{ option.origin?.name }} → {{ option.destination?.name }}</p>

        <dl class="option-details small mb-3">
          <dt>{{ timeLabels[option.time_type] ? `소요 시간 (${timeLabels[option.time_type]})` : '소요 시간' }}</dt>
          <dd>
            {{ showDuration(option.duration_sec) }}
            <template v-if="option.includes_waiting != null">
              · {{ option.includes_waiting ? '대기 포함' : '대기 제외' }}
            </template>
          </dd>
          <dt>거리</dt>
          <dd>{{ option.distance_m == null ? '미확인' : `${distance.format(option.distance_m / 1000)} km` }}</dd>
          <template v-if="option.transfer_count != null">
            <dt>환승</dt>
            <dd>{{ option.transfer_count }}회</dd>
          </template>
          <template v-if="option.schedule">
            <dt>출발 (한국 시간)</dt>
            <dd>{{ showTime(option.schedule.departure_at) }}</dd>
            <dt>도착 (한국 시간)</dt>
            <dd>{{ showTime(option.schedule.arrival_at) }}</dd>
            <template v-if="option.schedule.operator || option.schedule.service_number || option.schedule.service_class">
              <dt>운행편</dt>
              <dd>{{ [option.schedule.operator, option.schedule.service_number, option.schedule.service_class].filter(Boolean).join(' · ') }}</dd>
            </template>
          </template>
          <template v-if="option.total_cost || option.mode === 'CAR'">
            <dt>전체 비용</dt>
            <dd>{{ costText(option.total_cost, option.mode) }}</dd>
          </template>
          <template v-for="(cost, index) in option.costs" :key="`${cost.cost_type}-${index}`">
            <template v-if="cost.cost_type !== 'TOTAL' || !option.total_cost">
              <dt>{{ costLabels[cost.cost_type] ?? '비용' }}</dt>
              <dd>{{ costText(cost, option.mode) }}</dd>
            </template>
          </template>
          <template v-if="!option.total_cost && !option.costs?.length && option.mode !== 'CAR'">
            <dt>비용</dt>
            <dd>미확인</dd>
          </template>
        </dl>

        <p class="small text-secondary mb-1">
          출처 {{ providerLabels[option.provider] ?? '미확인' }} · 조회 {{ showTime(option.fetched_at) }}
        </p>
        <p v-if="option.fuel_estimate?.fuel_price" class="small text-secondary mb-0">
          유가 출처 {{ providerLabels[option.fuel_estimate.fuel_price.provider] ?? '미확인' }}
          <template v-if="option.fuel_estimate.fuel_price.price_date">
            · 기준일 {{ option.fuel_estimate.fuel_price.price_date }}
          </template>
        </p>
        <ul v-if="option.reasons?.length" class="small text-secondary mt-2 mb-0 ps-3">
          <li v-for="reason in option.reasons" :key="reason">{{ reasonLabels[reason] ?? '일부 비교 정보를 확인할 수 없어요.' }}</li>
        </ul>
      </li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.transport-results {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

.transport-results-embedded { grid-template-columns: minmax(0, 1fr); }

.transport-option {
  padding: 1rem;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  overflow-wrap: anywhere;
}

.option-details {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: .3rem 1rem;
}

.option-details dd { margin: 0; }

@media (max-width: 767.98px) {
  .transport-results { grid-template-columns: minmax(0, 1fr); }
}
</style>
