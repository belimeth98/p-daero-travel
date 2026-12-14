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
const koreanClock = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
})
const distance = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 3 })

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
