import { buildLocationPair, roadModes, travelModes, timetableModes } from './transport.js'
import { api } from './client.js'
import { tripError, writeTrip } from './trips.js'
import { allRows } from './viewHelpers.js'

export function activeItineraries(items) {
  return items.filter((item) => item.status !== 'CANCELLED').sort((a, b) => (
    a.day_index - b.day_index || a.sort_order - b.sort_order || a.id - b.id
  ))
}

export function buildSegmentOverrides(draft, from, allowedModes) {
  if (!draft.mode) return undefined

  const timetable = timetableModes[draft.mode]
  const modes = timetable ? [draft.mode] : Object.keys({ ...roadModes, ...travelModes })
  const allowed = modes.filter((mode) => !allowedModes.length || allowedModes.includes(mode))
  if (!allowed.length) throw new Error('여행에서 허용한 교통수단을 선택해 주세요.')

  const query = { ...buildLocationPair(draft, timetable), allowed_modes: allowed }
  if (timetable && !from.end_at) {
    if (!draft.departure) throw new Error('시간표를 조회할 출발 날짜와 시각을 입력해 주세요.')
    query.departure_at = `${draft.departure}+09:00`
  }
  return query
}

export async function readSegmentDistance(tripId, fromId, toId) {
  const { data } = await api.get(`trips/${tripId}/segment-distance/`, {
    params: { from_itinerary_id: fromId, to_itinerary_id: toId },
  })
  return { km: data?.distance_km ?? null, hiddenModes: Array.isArray(data?.hidden_modes) ? data.hidden_modes : [] }
}

export async function searchTripRoutes(tripId, version, data) {
  const response = await writeTrip('post', `trips/${tripId}/route-search/`, { version, data })
  if (!Array.isArray(response.data?.options)) throw new Error('교통편 응답을 확인하지 못했어요.')
  return response.data
}

export async function saveTripRoute(tripId, version, data, optionId) {
  const response = await writeTrip('put', `trips/${tripId}/route-segments/selection/`, {
    version, data: { ...data, option_id: optionId },
  })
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
    || (error.response?.status === 409 && error.response.data?.error?.code !== 'OPTION_CHANGED')
}

export function needsRoutePlanRefresh(error, saving = false) {
  return routePlanConflict(error) || error.response?.status === 404
    || (saving && !error.response && Boolean(error.request))
}

export function tripRouteError(error, saving = false) {
  const { status, data } = error.response ?? {}
  const code = data?.error?.code
  if (code === 'TRANSPORT_AUTH_ERROR') return '교통 서비스 인증에 문제가 있어요. 다른 교통수단으로 조회해 주세요.'
  if (code === 'OPTION_CHANGED') return '교통편이 변경됐거나 선택 시간이 지났어요. 다시 비교해 주세요.'
  if (status === 404) return '여행 또는 이동 구간을 확인할 수 없어요. 최신 정보를 불러와 주세요.'
  if (status === 403 && code === 'CSRF_FAILED') return '요청 인증이 만료됐어요. 잠시 후 다시 시도해 주세요.'
  if (saving && !error.response && error.request) return '저장 결과를 확인할 수 없어요. 최신 정보를 불러와 주세요.'
  if (status === 504) return saving
    ? '저장 전 교통편 재조회가 지연됐어요. 잠시 후 다시 저장해 주세요.'
    : '교통편 조회 응답이 지연됐어요. 잠시 후 다시 시도해 주세요.'
  if ([429, 502, 503].includes(status)) return saving
    ? '저장할 교통편 정보를 확인하지 못했어요. 잠시 후 다시 저장해 주세요.'
    : '일부 교통 서비스가 응답하지 않아요. 잠시 후 다시 시도해 주세요.'
  return error.response || error.request ? tripError(error) : error.message
}
