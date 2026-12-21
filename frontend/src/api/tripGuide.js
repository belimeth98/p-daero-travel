import { api } from './client.js'
import { writeTrip } from './trips.js'

const root = (id) => `trips/${id}/guide/`
export const paceLabels = { RELAXED: '여유롭게', BALANCED: '균형 있게', ACTIVE: '알차게 둘러보기' }
export const categoryLabels = { ATTRACTION: '산책·관광', CULTURE: '문화·전시', LEISURE: '활동·레포츠', FOOD: '음식·거리 구경' }
export const phaseLabels = { before: '여행 전', during: '여행 중', after: '여행 후' }

export function localTripDate(trip, now = new Date()) {
  const zone = trip.cities?.[0]?.timezone || 'Asia/Seoul'
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now)
  const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]))
  return `${values.year}-${values.month}-${values.day}`
}

export function tripDay(trip, now = new Date()) {
  if (!trip.start_date) return null
  return Math.floor((Date.parse(localTripDate(trip, now)) - Date.parse(trip.start_date)) / 86400000) + 1
}

export function suggestedPhase(trip, now = new Date()) {
  if (trip.status === 'COMPLETED') return 'after'
  if (trip.status === 'IN_PROGRESS') return 'during'
  if (!trip.start_date || ['DRAFT', 'CANCELLED'].includes(trip.status)) return 'before'
  const day = tripDay(trip, now)
  return day < 1 ? 'before' : day > trip.duration_days ? 'after' : 'during'
}

export function phaseFromQuery(value) {
  return Object.hasOwn(phaseLabels, value) ? value : null
}

export async function getGuide(id, signal) {
  return (await api.get(root(id), { signal })).data
}

export async function saveGuide(id, state) {
  return (await writeTrip('patch', root(id), { data: {
    expected_revision: state.revision, purpose: state.purpose, step: state.step,
    answers: state.answers, skipped_steps: state.skipped_steps, paused: state.paused, finished: state.finished,
  } })).data
}

export async function getGuidePlaces(id, category, signal, query = '') {
  return (await api.get(`${root(id)}places/`, { params: { ...(category ? { category } : {}), ...(query ? { q: query } : {}) }, signal })).data.results
}

export async function recommendGuide(id, revision, note) {
  return (await writeTrip('post', `${root(id)}recommendations/`, { data: { expected_revision: revision, note } })).data
}

export async function searchGuidePlaces(id, revision, query, cityId) {
  return (await writeTrip('post', `${root(id)}place-search/`, { data: { expected_revision: revision, query, ...(cityId != null ? { city_id: cityId } : {}) } })).data
}

export async function registerExternalPlace(id, version, input) {
  const fields = ['google_place_id', 'city_id', 'day_index', 'local_start_time', 'local_end_time',
    'start_utc_offset_minutes', 'end_utc_offset_minutes', 'confirm_location']
  const data = Object.fromEntries(fields.filter(key => Object.hasOwn(input, key)).map(key => [key, input[key]]))
  return (await writeTrip('post', `trips/${id}/external-place-itineraries/`, { version, data })).data
}

export async function getExternalPlace(id, itemId, signal) {
  return (await api.get(`trips/${id}/itineraries/${itemId}/external-place/`, { signal })).data
}

export async function proposeGuide(id, revision, version, delay = 0) {
  return (await writeTrip('post', `${root(id)}proposals/`, { version,
    data: { expected_revision: revision, delay_minutes: delay },
  })).data
}
