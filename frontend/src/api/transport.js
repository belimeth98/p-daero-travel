import { api, initializeCsrf } from './client.js'
import { amount } from './viewHelpers.js'

export const roadModes = { CAR: '자동차', WALK: '도보', TRANSIT: '대중교통' }
export const fuelTypes = {
  GASOLINE: '보통휘발유',
  PREMIUM_GASOLINE: '고급휘발유',
  DIESEL: '경유',
  LPG: 'LPG',
}
export const defaultFuel = { type: 'GASOLINE', efficiency: '12', unitPrice: '' }
export const timetableModes = {
  RAIL: { label: '열차', locationType: 'STATION', codeLabel: '역 코드' },
  BUS: { label: '버스', locationType: 'TERMINAL', codeLabel: '터미널 코드' },
  FLIGHT: { label: '국내항공', locationType: 'AIRPORT', codeLabel: '공항 코드' },
}

const serviceLabels = { EXPRESS_BUS: '고속버스', INTERCITY_BUS: '시외버스', CITY_BUS: '시내버스' }
const priceLabels = { REFERENCE: '참고', ESTIMATE: '예상' }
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
  WALK_SEARCH_SUGGESTED: '가까운 구간이에요. 도보 경로를 함께 조회해 보세요.',
  AUTH_ERROR: '일부 교통 서비스를 이용할 수 없어요.',
}
const unknownWarning = '일부 교통편 정보를 확인하지 못했어요.'
const koreanClock = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
})
const distance = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 3 })

export function transportWarningMessages(values) {
  if (!Array.isArray(values)) return []
  const messages = values.filter((value) => typeof value === 'string' && value.trim()).map((value) => (
    Object.hasOwn(warningLabels, value) ? warningLabels[value] : unknownWarning
  ))
  return [...new Set(messages)]
}

export function transportTime(value) {
  const timestamp = value ? Date.parse(value) : NaN
  return Number.isFinite(timestamp) ? koreanClock.format(timestamp) : '미확인'
}

export function transportDuration(seconds) {
  if (seconds == null) return '미확인'
  const minutes = Math.ceil(seconds / 60)
  const hours = Math.floor(minutes / 60)
  return hours ? `${hours}시간 ${minutes % 60}분` : `${minutes}분`
}

export function transportDistance(meters) {
  return meters == null ? '미확인' : `${distance.format(meters / 1000)} km`
}

export function transportMode(option) {
  return serviceLabels[option.transport_service_type] ?? roadModes[option.mode] ?? timetableModes[option.mode]?.label ?? '기타 교통편'
}

export function transportCost(cost, mode) {
  if (cost?.amount == null || !cost.currency_code) return '미확인'
  const scope = cost.cost_basis === 'PER_PERSON' ? '1인 기준'
    : cost.cost_basis === 'GROUP' ? (mode === 'CAR' ? '1대 기준' : '일행 전체') : null
  return [amount(cost.amount, cost.currency_code), scope, priceLabels[cost.price_kind]].filter(Boolean).join(' · ')
}

function makeLocation(input, label, timetable) {
  const name = input.name.trim()
  if (!name) throw new Error(`${label} 이름을 입력해 주세요.`)
  const place = { name }
  if (timetable) {
    const externalId = input.externalId.trim()
    if (!/^[A-Za-z0-9_-]{1,50}$/.test(externalId)) {
      throw new Error(`${label}의 TAGO ${timetable.codeLabel}를 확인해 주세요.`)
    }
    return { ...place, location_type: timetable.locationType, provider: 'TAGO', external_id: externalId }
  }

  const { latitude, longitude } = input
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)
    || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
    throw new Error(`${label}의 위도와 경도를 확인해 주세요.`)
  }
  return { ...place, location_type: 'COORDINATE', coordinate: { latitude, longitude } }
}

function fuelConditions({ type, efficiency, unitPrice }) {
  const positiveDecimal = (value) => /^\d+(?:\.\d+)?$/.test(value) && /[1-9]/.test(value)
  if (!Object.hasOwn(fuelTypes, type)) throw new Error('유종을 선택해 주세요.')
  if (!positiveDecimal(efficiency)) throw new Error('연비는 0보다 큰 숫자로 입력해 주세요.')
  if (unitPrice && !positiveDecimal(unitPrice)) throw new Error('직접 입력하는 유가는 0보다 커야 해요.')

  return {
    fuel_type: type,
    efficiency_km_per_l: efficiency,
    manual_fuel_price: unitPrice
      ? { provider: 'MANUAL', fuel_type: type, unit_price: unitPrice, currency_code: 'KRW' }
      : null,
  }
}

export function buildLocationPair(draft, timetable) {
  const origin = makeLocation(draft.origin, '출발지', timetable)
  const destination = makeLocation(draft.destination, '도착지', timetable)
  const samePlace = timetable
    ? origin.external_id === destination.external_id
    : origin.coordinate.latitude === destination.coordinate.latitude && origin.coordinate.longitude === destination.coordinate.longitude
  if (samePlace) throw new Error('출발지와 도착지를 서로 다르게 입력해 주세요.')
  return { origin, destination }
}

export function buildTransportQuery(draft) {
  const timetable = draft.kind === 'timetable' ? timetableModes[draft.timetableMode] : null
  const modes = timetable ? [draft.timetableMode] : [...new Set(draft.roadModes)]
  if (!modes.length) throw new Error('이용할 교통수단을 한 가지 이상 선택해 주세요.')

  const { origin, destination } = buildLocationPair(draft, timetable)
  if (timetable && !draft.departure) throw new Error('시간표를 조회할 출발 날짜와 시각을 입력해 주세요.')
  if (draft.departure && draft.arrival && draft.arrival < draft.departure) {
    throw new Error('도착 마감은 출발 시각과 같거나 그 이후여야 해요.')
  }
  if (!Number.isInteger(draft.party) || draft.party < 1) {
    throw new Error('인원을 한 명 이상 입력해 주세요.')
  }
  const budget = draft.budget.trim()
  if (budget && !/^\d+(?:\.\d{1,4})?$/.test(budget)) throw new Error('예산을 숫자로 확인해 주세요.')

  const locale = { country_code: 'KR', timezone: 'Asia/Seoul' }
  return {
    origin: { ...origin, ...locale },
    destination: { ...destination, ...locale },
    departure_at: draft.departure ? `${draft.departure}+09:00` : null,
    arrival_deadline: draft.arrival ? `${draft.arrival}+09:00` : null,
    party_size: draft.party,
    base_currency_code: 'KRW',
    allowed_modes: modes,
    budget: budget || null,
    budget_is_hard_limit: !!budget && draft.hardLimit,
    ...(modes.includes('CAR') ? fuelConditions(draft.fuel) : {}),
  }
}

export async function searchTransport(query) {
  await initializeCsrf()
  const { data } = await api.post('transport/search/', query)
  if (!Array.isArray(data?.options)) throw new Error('교통편 응답 형식을 확인하지 못했어요.')
  return data
}
