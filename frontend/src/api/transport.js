import { api, initializeCsrf } from './client.js'
import { amount } from './viewHelpers.js'
import { isAddressSelected } from './transportAddress.js'

export const roadModes = { CAR: '자동차', WALK: '도보', TRANSIT: '대중교통' }
export const travelModes = { TAXI: '택시', WALK: '도보', TRANSIT: '대중교통' }
export const timetableModes = {
  RAIL: { label: '열차', locationType: 'STATION', codeLabel: '역 코드', lookupMode: 'RAIL' },
  BUS: { label: '버스', locationType: 'TERMINAL', codeLabel: '터미널 코드', lookupMode: 'BUS' },
  FLIGHT: { label: '국내항공', locationType: 'AIRPORT', codeLabel: '공항 코드', lookupMode: 'FLIGHT' },
}

const serviceLabels = { EXPRESS_BUS: '고속버스', INTERCITY_BUS: '시외버스', CITY_BUS: '시내버스' }
const priceLabels = { REFERENCE: '참고', ESTIMATE: '예상' }
const warningLabels = {
  CURRENT_ROAD_ESTIMATE: '택시·자동차 예상 시간은 조회 시점의 교통 상황을 기준으로 해요.',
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
  UPSTREAM_ERROR: '일부 교통 서비스의 응답을 받지 못했어요.',
  INVALID_RESPONSE: '일부 교통 서비스의 응답을 확인하지 못했어요.',
  BUDGET_LIMIT_EXCLUDED: '예산 상한을 넘는 교통편은 결과에서 제외했어요.',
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

export function transportResultMessages(result) {
  const errors = Array.isArray(result.provider_errors) ? result.provider_errors : []
  const excluded = Array.isArray(result.excluded) ? result.excluded : []
  const covered = new Set()
  const messages = []
  const providers = { KAKAO_TRANSIT: '대중교통(카카오맵)', ODSAY: '대중교통', KAKAO_TAXI: '택시', KAKAO_MOBILITY: '자동차',
    TMAP: '도보', TAGO_TRAIN: '열차', TAGO_EXPRESS_BUS: '고속버스', TAGO_INTERCITY_BUS: '시외버스', TAGO_DOMESTIC_FLIGHT: '국내항공' }
  const errorDescriptions = {
    AUTH_ERROR: '서비스 인증에 문제가 있어 경로를 불러오지 못했어요.',
    RATE_LIMITED: '서비스 호출 한도에 도달해 경로를 불러오지 못했어요.',
    UPSTREAM_TIMEOUT: '서비스 응답이 지연돼 경로를 불러오지 못했어요.',
    UPSTREAM_ERROR: '서비스 연결에 실패해 경로를 불러오지 못했어요.',
    INVALID_RESPONSE: '서비스 응답을 확인하지 못해 경로를 표시하지 못했어요.',
  }
  for (const error of errors) {
    if (!Object.hasOwn(providers, error.provider) || !Object.hasOwn(errorDescriptions, error.code)) continue
    messages.push(`${providers[error.provider]} ${errorDescriptions[error.code]}`)
    covered.add(error.code)
  }
  const budgetModes = new Map()
  for (const item of excluded) {
    if (item.reason !== 'BUDGET_EXCEEDED' || !Object.hasOwn({ ...roadModes, ...travelModes, ...timetableModes }, item.mode)) continue
    const label = transportMode({ mode: item.mode })
    budgetModes.set(label, (budgetModes.get(label) ?? 0) + 1)
  }
  for (const [mode, count] of budgetModes) {
    messages.push(`예산 상한을 넘는 ${mode} ${count}건을 제외했어요. 예산을 늘리거나 ‘예산 상한 적용’을 해제하면 확인할 수 있어요.`)
  }
  if (budgetModes.size) covered.add('BUDGET_LIMIT_EXCLUDED')
  if (messages.length) covered.add('NO_COMPATIBLE_ROUTES')
  messages.push(...transportWarningMessages((result.warnings ?? []).filter(code => !covered.has(code))))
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
  return serviceLabels[option.transport_service_type] ?? travelModes[option.mode] ?? roadModes[option.mode] ?? timetableModes[option.mode]?.label ?? '기타 교통편'
}

export function transportCost(cost, mode) {
  if (cost?.amount == null || !cost.currency_code) return '미확인'
  const scope = cost.cost_basis === 'PER_PERSON' ? '1인 기준'
    : cost.cost_basis === 'GROUP' ? (['CAR', 'TAXI'].includes(mode) ? '1대 기준' : '일행 전체') : null
  return [amount(cost.amount, cost.currency_code), scope, priceLabels[cost.price_kind]].filter(Boolean).join(' · ')
}

function makeLocation(input, label, timetable) {
  const name = (timetable ? input.name : input.addressName || input.name).trim()
  if (!name) throw new Error(timetable ? `${label} 이름을 입력해 주세요.` : `${label} 주소를 검색하고 결과에서 선택해 주세요.`)
  const place = { name }
  if (timetable) {
    if (typeof input.searchText === 'string' && (!isAddressSelected(input) || input.timetableMode !== timetable.lookupMode)) {
      throw new Error(`${label} 주소를 선택하고 연결된 역·터미널·공항을 확인해 주세요.`)
    }
    const externalId = input.externalId.trim()
    if (!/^[A-Za-z0-9_-]{1,50}$/.test(externalId)) {
      throw new Error(`${label}의 TAGO ${timetable.codeLabel}를 확인해 주세요.`)
    }
    return { ...place, location_type: timetable.locationType, provider: input.tagoProvider || 'TAGO', external_id: externalId }
  }

  const { latitude, longitude } = input
  if (typeof input.searchText === 'string' && !isAddressSelected(input)) {
    throw new Error(`${label} 주소를 검색하고 결과에서 선택해 주세요.`)
  }
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)
    || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
    throw new Error(`${label} 주소를 검색하고 결과에서 선택해 주세요.`)
  }
  return { ...place, ...(input.address ? { address: input.address } : {}),
    location_type: 'COORDINATE', coordinate: { latitude, longitude } }
}

export function buildLocationPair(draft, timetable) {
  const origin = makeLocation(draft.origin, '출발지', timetable)
  const destination = makeLocation(draft.destination, '도착지', timetable)
  if (timetable && origin.provider !== destination.provider) {
    throw new Error('출발지와 도착지에서 같은 종류의 역·터미널·공항을 선택해 주세요. 고속버스와 시외버스는 구분돼요.')
  }
  const samePlace = timetable
    ? origin.external_id === destination.external_id
    : origin.coordinate.latitude === destination.coordinate.latitude && origin.coordinate.longitude === destination.coordinate.longitude
  if (samePlace) throw new Error('출발지와 도착지를 서로 다르게 입력해 주세요.')
  return { origin, destination }
}

// datetime-local 입력과 같은 형식의 한국 시각
export function koreanNow(now = new Date()) {
  return new Date(now.getTime() + 9 * 60 * 60 * 1000).toISOString().slice(0, 16)
}

export function buildTransportQuery(draft, now = new Date()) {
  const timetable = draft.kind === 'timetable' ? timetableModes[draft.timetableMode] : null
  const modes = timetable ? [draft.timetableMode] : [...new Set(draft.roadModes)]
  if (!modes.length) throw new Error('이용할 교통수단을 한 가지 이상 선택해 주세요.')

  const { origin, destination } = buildLocationPair(draft, timetable)
  const departure = draft.departNow ? koreanNow(now) : draft.departure
  if (timetable && !departure) throw new Error('시간표를 조회할 출발 날짜와 시각을 입력해 주세요.')
  if (!Number.isInteger(draft.party) || draft.party < 1) {
    throw new Error('인원을 한 명 이상 입력해 주세요.')
  }
  const budget = draft.budget.trim()
  if (budget && !/^\d+(?:\.\d{1,4})?$/.test(budget)) throw new Error('예산을 숫자로 확인해 주세요.')

  const locale = { country_code: 'KR', timezone: 'Asia/Seoul' }
  return {
    origin: { ...origin, ...locale },
    destination: { ...destination, ...locale },
    departure_at: departure ? `${departure}+09:00` : null,
    party_size: draft.party,
    base_currency_code: 'KRW',
    allowed_modes: modes,
    budget: budget || null,
    budget_is_hard_limit: !!budget && draft.hardLimit,
  }
}

export async function searchTransport(query) {
  await initializeCsrf()
  const { data } = await api.post('transport/search/', query)
  if (!Array.isArray(data?.options)) throw new Error('교통편 응답 형식을 확인하지 못했어요.')
  return data
}

export async function searchTransportLocations(query, signal) {
  await initializeCsrf()
  if (signal?.aborted) throw new DOMException('검색이 취소됐어요.', 'AbortError')
  const { data } = await api.post('transport/locations/search/', { query }, { signal })
  if (!Array.isArray(data?.results)) throw new Error('주소 검색 결과를 확인하지 못했어요.')
  return data
}

export async function searchTimetableStops(mode, coordinate, signal) {
  await initializeCsrf()
  if (signal?.aborted) throw new DOMException('검색이 취소됐어요.', 'AbortError')
  const { data } = await api.post('transport/stops/search/', { mode, coordinate }, { signal })
  if (!Array.isArray(data?.results)) throw new Error('역 검색 결과를 확인하지 못했어요.')
  return data
}
