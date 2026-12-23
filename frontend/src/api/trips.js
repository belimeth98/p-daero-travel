import { api, initializeCsrf } from './client.js'
import { serviceMessage } from './viewHelpers.js'

export const tripStatuses = {
  DRAFT: '초안',
  PLANNED: '예정',
  IN_PROGRESS: '진행 중',
  COMPLETED: '완료',
  CANCELLED: '취소',
}

export const itineraryKinds = { VISIT: '방문', ACTIVITY: '활동', MOVE: '이동' }
export const itineraryStatuses = { PLANNED: '방문 예정', VISITED: '방문 완료', CANCELLED: '취소' }

/** A flight's row sits on its departure day, so the arrival is written next to it. */
export function flightArrival(item) {
  if (item.kind !== 'FLIGHT') return ''
  const time = item.local_end_time?.slice(0, 5)
  const day = item.end_day_index && item.end_day_index !== item.day_index ? `${item.end_day_index}일차 ` : ''
  return time ? `도착 ${day}${time}` : `${day}도착 시각 미입력`
}

export function isProtectedItinerary(item) {
  return !!item && (item.is_fixed || item.status === 'VISITED')
}

export function tripDestinationQuery(value) {
  return typeof value === 'string' && /^[1-9]\d{0,18}$/.test(value) ? { destination: value } : {}
}

export function tripPlaceEntry(query = {}) {
  const destination = tripDestinationQuery(query.destination)
  if (destination.destination) return destination
  if (query.place_entry !== 'manual') return {}
  const title = typeof query.place_title === 'string'
    ? query.place_title.replace(/\s+/g, ' ').trim().slice(0, 200) : ''
  return { place_entry: 'manual', ...(title ? { place_title: title } : {}) }
}

export function tripLoginTarget(route) {
  return { name: 'login', query: { next: route.path, ...tripPlaceEntry(route.query), ...tripPhaseQuery(route.query.phase) } }
}

export function tripPhaseQuery(value) {
  return typeof value === 'string' && ['before', 'during', 'after'].includes(value) ? { phase: value } : {}
}

export async function writeTrip(method, url, { version, data, params } = {}) {
  await initializeCsrf()
  if (version == null) return api.request({ method, url, data, params })

  if (method === 'delete') {
    return api.delete(url, { params, headers: { 'If-Match': String(version) } })
  }
  return api.request({ method, url, params, data: { ...data, expected_plan_version: version } })
}

function validationMessages(fields) {
  if (fields == null) return []
  if (typeof fields === 'object') return Object.values(fields).flatMap(validationMessages)
  return [String(fields)]
}

export function tripError(error) {
  if (error.response?.status === 409) return '다른 곳에서 여행 계획이 변경됐어요. 최신 정보를 불러온 뒤 다시 시도해 주세요.'
  const fields = error.response?.data?.error?.fields
  return validationMessages(fields).join(' ') || serviceMessage(error)
}

// A visit with only a start time lasts one hour (capped at the end of the day); the server applies the same rule.
// 일차 탭은 여행 일수만으로 정한다(14일 넘는 여행은 숫자 입력). 일정이 없는 일차도 탭은 남는다.
export function dayTabsFor(trip) {
  return trip && trip.duration_days >= 1 && trip.duration_days <= 14
    ? Array.from({ length: trip.duration_days }, (_, index) => index + 1) : []
}

export function defaultEndTime(start) {
  const match = /^(\d{2}):(\d{2})/.exec(start ?? '')
  if (!match) return null
  const minutes = Number(match[1]) * 60 + Number(match[2]) + 60
  if (minutes >= 24 * 60) return '23:59'
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}
