import { api } from './client.js'
import { tripError, writeTrip } from './trips.js'
import { allRows } from './viewHelpers.js'

export function activeItineraries(items) {
  return items.filter((item) => item.status !== 'CANCELLED' && !item.journey_boundary).sort((a, b) => (
    a.day_index - b.day_index || a.sort_order - b.sort_order || a.id - b.id
  ))
}

export async function readSegmentPlaces(tripId, fromId, toId) {
  const { data } = await api.get(`trips/${tripId}/segment-places/`, {
    params: { from_itinerary_id: fromId, to_itinerary_id: toId },
  })
  return { origin: data?.origin ?? null, destination: data?.destination ?? null }
}

export function buildManualRoute(draft) {
  const duration = Number(draft.duration)
  if (!draft.mode) throw new Error('교통수단을 선택해 주세요.')
  if (!Number.isInteger(duration) || duration < 1) throw new Error('소요 시간을 분 단위 숫자로 입력해 주세요.')
  const transfers = draft.transfers === '' ? null : Number(draft.transfers)
  if (transfers !== null && (!Number.isInteger(transfers) || transfers < 0)) {
    throw new Error('환승 횟수를 확인해 주세요.')
  }
  const fare = String(draft.fare ?? '').trim() === '' ? null : Number(draft.fare)
  if (fare !== null && (!Number.isFinite(fare) || fare < 0)) throw new Error('교통비를 확인해 주세요.')
  return { mode: draft.mode, duration_min: duration, transfer_count: transfers, fare, note: draft.note.trim() }
}

export async function saveTripRoute(tripId, version, data) {
  const response = await writeTrip('put', `trips/${tripId}/route-segments/selection/`, { version, data })
  return response.data
}

export function verifyRouteVersion(response, version) {
  if (response.plan_version !== version) {
    const error = new Error('다른 곳에서 여행 계획이 변경됐어요. 최신 정보를 불러와 주세요.')
    error.code = 'PLAN_VERSION_CHANGED'
    throw error
  }
}

export function readTripSegments(tripId, version) {
  return allRows(`trips/${tripId}/route-segments/`, {
    validatePage: (data) => verifyRouteVersion(data, version),
  })
}

export function routePlanConflict(error) {
  return error.code === 'PLAN_VERSION_CHANGED'
    || error.response?.status === 409
}

export function needsRoutePlanRefresh(error, saving = false) {
  return routePlanConflict(error) || error.response?.status === 404
    || (saving && !error.response && Boolean(error.request))
}

export function tripRouteError(error, saving = false) {
  const { status, data } = error.response ?? {}
  if (status === 404) return '여행 또는 이동 구간을 확인할 수 없어요. 최신 정보를 불러와 주세요.'
  if (status === 403 && data?.error?.code === 'CSRF_FAILED') return '요청 인증이 만료됐어요. 잠시 후 다시 시도해 주세요.'
  if (saving && !error.response && error.request) return '저장 결과를 확인할 수 없어요. 최신 정보를 불러와 주세요.'
  return error.response || error.request ? tripError(error) : error.message
}
