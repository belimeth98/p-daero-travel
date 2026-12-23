export const modeLabels = {
  TRANSIT: '대중교통', CAR: '자동차', TAXI: '택시', WALK: '도보', FLIGHT: '항공', OTHER: '기타',
}

// Rail, bus, subway and tram are offered as one choice. Older saved values still carry their own codes.
export function unifiedMode(mode) {
  return ['RAIL', 'BUS', 'SUBWAY', 'TRAM'].includes(mode) ? 'TRANSIT' : mode
}

// Routes saved before manual entry may carry a service type.
const serviceLabels = { EXPRESS_BUS: '고속버스', INTERCITY_BUS: '시외버스', CITY_BUS: '시내버스' }
const distance = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 3 })

export function transportDuration(seconds) {
  if (seconds == null) return '미확인'
  const minutes = Math.ceil(seconds / 60)
  const hours = Math.floor(minutes / 60)
  return hours ? `${hours}시간 ${minutes % 60}분` : `${minutes}분`
}

export function transportDistance(meters) {
  return meters == null ? '미확인' : `${distance.format(meters / 1000)} km`
}

export function transportMode(segment) {
  return serviceLabels[segment.transport_service_type] ?? modeLabels[unifiedMode(segment.mode)] ?? '기타 교통편'
}
