import { buildLocationPair, roadModes, timetableModes } from './transport.js'
import { tripError, writeTrip } from './trips.js'

export function activeItineraries(items) {
  return items.filter((item) => item.status !== 'CANCELLED').sort((a, b) => (
    a.day_index - b.day_index || a.sort_order - b.sort_order || a.id - b.id
  ))
}

export function buildSegmentOverrides(draft, from, allowedModes) {
  if (!draft.mode) return undefined

  const timetable = timetableModes[draft.mode]
  const modes = timetable ? [draft.mode] : Object.keys(roadModes)
  const allowed = modes.filter((mode) => !allowedModes.length || allowedModes.includes(mode))
  if (!allowed.length) throw new Error('여행에서 허용한 교통수단을 선택해 주세요.')

  const query = { ...buildLocationPair(draft, timetable), allowed_modes: allowed }
  if (timetable && !from.end_at) {
    if (!draft.departure) throw new Error('시간표를 조회할 출발 날짜와 시각을 입력해 주세요.')
    query.departure_at = `${draft.departure}+09:00`
  }
  return query
}

export async function searchTripRoutes(tripId, version, data) {
  const response = await writeTrip('post', `trips/${tripId}/route-search/`, { version, data })
  if (!Array.isArray(response.data?.options)) throw new Error('교통편 응답을 확인하지 못했어요.')
  return response.data
}

export function tripRouteError(error) {
  const status = error.response?.status
  if (status === 504) return '교통편 조회 응답이 지연됐어요. 잠시 후 다시 시도해 주세요.'
  if ([429, 502, 503].includes(status)) return '일부 교통 서비스가 응답하지 않아요. 잠시 후 다시 시도해 주세요.'
  return error.response || error.request ? tripError(error) : error.message
}
