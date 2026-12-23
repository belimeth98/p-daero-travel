import { api } from './client.js'
import { chatError, newChatSession } from './assistant.js'
import { proposalError } from './tripProposals.js'
import { defaultEndTime, flightArrival, writeTrip } from './trips.js'

const sessionUrl = (id) => `ai/sessions/${id}/`

export const paceChipLabels = { RELAXED: '여유로운 일정', BALANCED: '균형 잡힌 일정', ACTIVE: '알찬 일정' }
export const mealLabels = { BREAKFAST: '아침', LUNCH: '점심', DINNER: '저녁' }

export async function listTripSessions(tripId, signal) {
  const { data } = await api.get('ai/sessions/', { params: { trip: tripId, page_size: 20 }, signal })
  return data.results
}

export function startTripSession(tripId) {
  return newChatSession(tripId)
}

export async function getConditions(sessionId, signal) {
  const { data } = await api.get(`${sessionUrl(sessionId)}conditions/`, { signal })
  return data
}

export async function saveConditions(sessionId, revision, changes) {
  const { data } = await writeTrip('patch', `${sessionUrl(sessionId)}conditions/`, {
    data: { expected_revision: revision, ...changes },
  })
  return data
}

export async function sendConsultMessage(sessionId, content, purpose = 'GENERATE') {
  const { data } = await writeTrip('post', `${sessionUrl(sessionId)}consult/`, { data: { content, purpose } })
  return data
}

export async function createDraft(sessionId, revision, planVersion, purpose = 'GENERATE', skipRecommendedPlaces = [], confirmedPlaces = []) {
  const { data } = await writeTrip('post', `${sessionUrl(sessionId)}draft/`, {
    version: planVersion, data: { expected_revision: revision, purpose,
      ...(skipRecommendedPlaces.length ? { skip_recommended_places: skipRecommendedPlaces } : {}),
      ...(confirmedPlaces.length ? { confirmed_places: confirmedPlaces } : {}) },
  })
  return data
}

// Saves reordered/retimed saved items directly. No AI call is made, so it cannot time out on the model.
export async function arrangeSchedule(sessionId, planVersion, edits) {
  const { data } = await writeTrip('post', `${sessionUrl(sessionId)}arrange/`, { version: planVersion, data: { edits } })
  return data
}

export function consultError(error, field = 'content') {
  const status = error.response?.status
  if (status === 409) return '다른 곳에서 상담 조건이나 여행이 바뀌었어요. 최신 내용을 불러온 뒤 다시 시도해 주세요.'
  if (status === 504) return 'AI 응답이 지연됐어요. 입력한 내용과 정해 둔 조건은 그대로예요. 다시 시도해 주세요.'
  if (status === 502) return 'AI 응답을 확인하지 못했어요. 정해 둔 조건은 그대로예요. 다시 시도해 주세요.'
  return chatError(error, field)
}

export function draftError(error) {
  if (error.response?.status === 503) return '관광지 정보를 확인하지 못했어요. 조건은 그대로예요. 잠시 후 다시 시도해 주세요.'
  const fields = error.response?.data?.error?.fields
  const message = fields?.trip
  if (error.response?.status === 400 && message) return Array.isArray(message) ? message.join(' ') : String(message)
  if (error.response?.status === 409 && error.response?.data?.error?.code === 'CONFLICT') {
    return '다른 곳에서 상담 조건이나 여행이 바뀌었어요. 최신 내용을 불러온 뒤 다시 시도해 주세요.'
  }
  return proposalError(error)
}

export function conditionFeedback(error) {
  if (error.response?.status !== 400) return ''
  const fields = error.response?.data?.error?.fields
  const message = fields?.conditions ?? fields?.notes
  return Array.isArray(message) ? message.filter(value => typeof value === 'string').join(' ') : typeof message === 'string' ? message : ''
}

// Chips mirror the server-confirmed conditions one to one, so removing a chip removes exactly that condition.
export function conditionChips(conditions) {
  if (!conditions) return []
  const chips = []
  if (conditions.walk_less) chips.push({ key: 'walk', label: '도보 적게', kind: 'walk' })
  if (conditions.pace) chips.push({ key: 'pace', label: paceChipLabels[conditions.pace], kind: 'pace' })
  const early = conditions.early_end_by ? `${conditions.early_end_by}까지 마무리` : '일찍 마무리'
  for (const day of conditions.early_end_days ?? []) chips.push({ key: `early-${day}`, label: `${day}일차 ${early}`, kind: 'early', day })
  for (const meal of conditions.meals ?? []) chips.push({ key: `meal-${meal}`, label: `${mealLabels[meal]} 식사`, kind: 'meal', meal })
  conditions.places.forEach((place, index) => {
    const parts = [place.day_index ? `${place.day_index}일차` : '', place.name || place.query, mealLabels[place.meal] || '']
    chips.push({ key: `place-${index}`, label: parts.filter(Boolean).join(' '), kind: 'place', index, unresolved: !place.destination_id })
  })
  const shown = new Set(chips.map((chip) => chip.label))
  // A note that only repeats a chip above (e.g. the pace label) would show the same condition twice.
  conditions.notes.forEach((note, index) => {
    if (!shown.has(note)) chips.push({ key: `note-${index}`, label: note, kind: 'note', index })
  })
  return chips
}

export function withoutChip(conditions, chip) {
  if (chip.kind === 'walk') return { walk_less: false }
  if (chip.kind === 'pace') return { pace: null }
  if (chip.kind === 'early') return { early_end_days: (conditions.early_end_days ?? []).filter((day) => day !== chip.day) }
  if (chip.kind === 'meal') return { meals: conditions.meals.filter((meal) => meal !== chip.meal) }
  if (chip.kind === 'place') return { places: conditions.places.filter((_, index) => index !== chip.index).map(placeInput) }
  return { notes: conditions.notes.filter((_, index) => index !== chip.index) }
}

export function placeInput(place) {
  return { query: place.query, day_index: place.day_index ?? null, meal: place.meal ?? null }
}

const hhmm = (value) => (value ? value.slice(0, 5) : null)

function ordered(rows) {
  const edge = row => row.journeyBoundary === 'OUTBOUND' ? -1 : row.journeyBoundary === 'INBOUND' ? 1 : 0
  return rows.sort((a, b) => a.day - b.day || edge(a) - edge(b) || (a.time ?? '99:99').localeCompare(b.time ?? '99:99') || a.order - b.order)
}

function group(rows) {
  const days = new Map()
  for (const row of ordered(rows)) {
    if (!days.has(row.day)) days.set(row.day, [])
    days.get(row.day).push(row)
  }
  return [...days].map(([day, entries]) => ({ day, rows: entries }))
}

// Day-by-day view of the schedule. A pending candidate is overlaid on the saved itinerary and every
// affected row says what changes; an approved or absent draft shows the saved itinerary as it is.
// 장소 미리보기에 필요한 값. 항공·이동 일정은 장소가 아니어서 강조하지 않는다.
const placeFields = (item) => ({
  ...(item.kind === 'FLIGHT' ? { isFlight: true } : {}),
  ...(item.journey_boundary ? { journeyBoundary: item.journey_boundary } : {}),
  ...(item.city_id ? { cityId: item.city_id } : {}),
  ...(item.google_place_id ? { googlePlaceId: item.google_place_id } : {}),
  ...(item.destination_id ? { destinationId: item.destination_id } : {}),
  ...(['FLIGHT', 'MOVE'].includes(item.kind) ? { notPlace: true } : {}),
})

export function scheduleView(items, candidate, names = {}, changedIds = []) {
  const active = items.filter((item) => item.status !== 'CANCELLED')
  const rows = new Map(active.map((item) => [item.id, {
    key: `item-${item.id}`, day: item.day_index, order: item.sort_order, time: hhmm(item.local_start_time),
    title: item.title || `일정 ${item.id}`, change: changedIds.includes(item.id) ? 'SAVED' : null,
    ...placeFields(item),
    ...(item.kind === 'FLIGHT' ? { arrival: flightArrival(item) } : {}),
  }]))
  const added = []
  for (const [index, change] of (candidate?.changes ?? []).entries()) {
    if (change.action === 'ADD') {
      added.push({
        key: `add-${index}`, day: change.day_index, order: change.sort_order, time: hhmm(change.start), change: 'ADD',
        title: change.manual_place?.name ?? names[change.destination_id] ?? `관광지 ${change.destination_id}`,
        unverified: Boolean(change.manual_place) && !change.manual_place?.google_place_id && !change.manual_place?.kakao_place_id,
        kakaoPlaceId: change.manual_place?.kakao_place_id ?? null,
        cityId: change.manual_place?.city_id ?? null,
        googlePlaceId: change.manual_place?.google_place_id ?? null, destinationId: change.destination_id ?? null,
      })
      continue
    }
    const current = rows.get(change.itinerary_id)
    if (!current) continue
    if (change.action === 'REMOVE') rows.set(change.itinerary_id, { ...current, change: 'REMOVE' })
    else {
      rows.set(change.itinerary_id, {
        ...current, day: change.day_index, order: change.sort_order, time: hhmm(change.start), change: 'MOVE',
        from: `${current.day}일차${current.time ? ` ${current.time}` : ''}`,
      })
    }
  }
  return group([...rows.values(), ...added])
}

export const changeLabels = { ADD: '새 일정', MOVE: '이동', REMOVE: '삭제', SAVED: '반영됨' }

export function firstSelectable(proposal) {
  return proposal?.candidates.find((candidate) => candidate.selectable)?.key ?? ''
}

export function noMatchingPlacesFeedback(proposal) {
  if (proposal?.status !== 'REJECTED' || !Array.isArray(proposal.candidates) || proposal.candidates.length) return ''
  return '조건에 맞는 관광지를 찾지 못했어요. 여행 지역이나 방문하고 싶은 장소 등의 조건을 수정한 뒤 다시 초안을 만들어 주세요.'
}

export function consultPreview(proposal) {
  if (!proposal) return { label: '초안 전', tone: 'idle' }
  return {
    VALIDATED: { label: '반영 전', tone: 'pending' },
    APPROVED: { label: '반영 완료', tone: 'done' },
    REJECTED: { label: '승인 불가', tone: 'blocked' },
    EXPIRED: { label: '만료', tone: 'blocked' },
    CANCELLED: { label: '취소됨', tone: 'blocked' },
  }[proposal.status] ?? { label: '확인 필요', tone: 'blocked' }
}

const checkLabels = {
  alternative: '같은 유형 반복이나 남은 시간을 고려해 다른 추천 후보로 남겼어요',
  copied: '상담에 나온 이름 그대로 초안에 담았어요. 지도에 연결되지 않은 곳은 위치가, 모든 곳은 운영시간이 미확인이에요',
  deferred: '이번 초안의 여행 기간·장소 수에 맞춰 일부 장소는 다음 조정으로 남겼어요',
  added: '카카오맵에서 확인해 초안에 넣었어요',
  exists: '이미 일정에 있어서 다시 넣지 않았어요',
  not_found: '카카오맵에서 찾지 못해 초안에서 제외했어요',
  unavailable: '카카오맵 확인이 지연돼 초안에서 제외했어요. 다시 만들면 한 번 더 확인해요',
  unsupported: '이 여행 도시는 장소 확인을 지원하지 않아 제외했어요',
  skipped: '한 번에 넣을 수 있는 장소 수를 넘어 제외했어요',
  catalog: '등록된 관광지를 초안에 연결했어요',
  excluded: '선택에 따라 이 추천은 제외했어요',
  ambiguous: '동일한 이름의 장소가 여러 곳이라 확인이 필요해요',
  name_confirmation: '검색된 장소의 이름 표기가 달라 확인이 필요해요',
  wrong_city: '여행 도시의 장소인지 확인하지 못했어요',
  limit: '한 번에 확인할 수 있는 장소 수를 넘었어요. 일부 추천을 제외한 뒤 다시 검색해 주세요',
}

const placeIdentity = value => String(value ?? '').normalize('NFKD').toLowerCase().replace(/\p{M}/gu, '').replace(/[^\p{L}\p{N}]/gu, '')

export function remainingRecommendations(conditions, items = [], candidate = null) {
  const names = new Set(), ids = new Set()
  for (const item of items.filter(item => item.status !== 'CANCELLED')) {
    names.add(placeIdentity(item.title))
    if (item.destination_id) ids.add(item.destination_id)
  }
  for (const change of candidate?.changes ?? []) {
    if (change.action !== 'ADD') continue
    if (change.destination_id) ids.add(change.destination_id)
    if (change.manual_place) names.add(placeIdentity(change.manual_place.name))
  }
  for (const place of conditions?.places ?? []) {
    names.add(placeIdentity(place.query))
    if (place.destination_id) ids.add(place.destination_id)
  }
  return (conditions?.recommendation_candidates ?? []).filter(place =>
    !names.has(placeIdentity(place.query)) && (!place.destination_id || !ids.has(place.destination_id)))
}

// One line per place that was not in the catalog, telling whether the live map check put it in the draft.
export function placeCheckNotes(checks = []) {
  return checks.map(({ query, status, provider, city_provisional, city_name }) => `${query}: ${provider === 'GOOGLE_PLACES' && status === 'added'
    ? 'Google Maps에서 확인해 같은 장소를 초안에 연결했어요' : checkLabels[status] ?? checkLabels.not_found}${city_provisional ? ` · 일정 도시는 ${city_name}(임시)이에요` : ''}`)
}

export function placeResolutionIssues(error) {
  if (error.response?.data?.error?.code !== 'PLACE_RESOLUTION_FAILED') return []
  const checks = error.response?.data?.error?.fields?.place_checks
  return Array.isArray(checks) ? checks.filter(row => typeof row?.query === 'string' && typeof row?.status === 'string') : []
}

export function googlePlaceLink(name, identifier) {
  if (typeof identifier !== 'string' || !/^[A-Za-z0-9_-]{1,255}$/.test(identifier)) return ''
  return 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(name || '장소')
    + '&query_place_id=' + encodeURIComponent(identifier)
}

// --- Editable draft -------------------------------------------------------------------------------
// The draft is shown as one working list. Reordering and time changes stay in the browser until the
// user approves; the server then validates exactly the values that were sent.

const minutes = (value) => (value ? Number(value.slice(0, 2)) * 60 + Number(value.slice(3, 5)) : null)
const clock = (total) => `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
const movable = (item) => !item.is_fixed && item.status === 'PLANNED' && item.kind !== 'FLIGHT'
  && (!item.start_at || Date.parse(item.start_at) >= Date.now())

export function draftRows(items, candidate, names = {}) {
  const rows = new Map(items.filter((item) => item.status !== 'CANCELLED').map((item) => {
    const row = {
      key: `item-${item.id}`, source: { itemId: item.id }, day: item.day_index, order: item.sort_order,
      start: hhmm(item.local_start_time), end: hhmm(item.local_end_time), title: item.title || `일정 ${item.id}`,
      change: null, movable: movable(item), removed: false, ...placeFields(item),
    }
    return [item.id, { ...row, original: { day: row.day, order: row.order, start: row.start, end: row.end } }]
  }))
  const added = []
  for (const [index, change] of (candidate?.changes ?? []).entries()) {
    const values = { day: change.day_index, order: change.sort_order, start: hhmm(change.start), end: hhmm(change.end) }
    if (change.action === 'ADD') {
      added.push({
        key: `add-${index}`, source: { index }, ...values, original: values, change: 'ADD', movable: true, removed: false,
        title: change.manual_place?.name ?? names[change.destination_id] ?? `관광지 ${change.destination_id}`,
        unverified: Boolean(change.manual_place) && !change.manual_place?.google_place_id && !change.manual_place?.kakao_place_id,
        kakaoPlaceId: change.manual_place?.kakao_place_id ?? null,
        googlePlaceId: change.manual_place?.google_place_id ?? null,
        cityId: change.manual_place?.city_id ?? null, destinationId: change.destination_id ?? null,
      })
      continue
    }
    const current = rows.get(change.itinerary_id)
    if (!current) continue
    if (change.action === 'REMOVE') rows.set(change.itinerary_id, { ...current, change: 'REMOVE', removed: true, source: { ...current.source, index } })
    else {
      rows.set(change.itinerary_id, {
        ...current, ...values, original: values, change: 'MOVE', source: { ...current.source, index },
        from: `${current.day}일차${current.start ? ` ${current.start}` : ''}`,
      })
    }
  }
  return [...rows.values(), ...added]
}

const live = (rows) => rows.filter((row) => !row.removed)
const sortRows = (rows) => [...rows].sort((a, b) => a.day - b.day || a.order - b.order)

export function groupRows(rows, names = {}) {
  const days = new Map()
  const flightDays = new Set(rows.filter(row => row.isFlight).map(row => row.day))
  const ordered = [...rows].sort((a, b) => a.day - b.day || (flightDays.has(a.day)
    ? (a.start ?? '99:99').localeCompare(b.start ?? '99:99') : 0) || a.order - b.order)
  for (const row of ordered) {
    if (!days.has(row.day)) days.set(row.day, [])
    days.get(row.day).push({ ...row, time: row.start, title: (row.destinationId && names[row.destinationId]) || row.title })
  }
  return [...days].map(([day, list]) => ({ day, rows: list }))
}

// The arrows also cross into the neighbouring day. The visit keeps its start time when that slot is free,
// and otherwise takes the first free slot of the day from 09:00.
function moveToDay(rows, row, day) {
  if (!row.start) return retimeRow(rows, row.key, { day })
  const length = row.end ? minutes(row.end) - minutes(row.start) : 60
  const busy = live(rows).filter((entry) => entry.day === day && entry.start)
    .map((entry) => [minutes(entry.start), entry.end ? minutes(entry.end) : minutes(entry.start) + 60])
  const later = [minutes('09:00'), ...busy.map(([, end]) => end)].filter((time) => time >= minutes('09:00')).sort((a, b) => a - b)
  const start = [minutes(row.start), ...later]
    .find((time) => time + length < 1440 && busy.every(([from, to]) => time + length <= from || time >= to))
  if (start === undefined) return { rows, blocked: `${day}일차에는 넣을 빈 시간이 없어요.` }
  return retimeRow(rows, row.key, { day, start: clock(start), end: clock(start + length) })
}

export function moveRow(rows, key, direction, lastDay = 0) {
  const row = rows.find((entry) => entry.key === key)
  if (!row || row.removed || !row.movable) return { rows }
  const list = sortRows(live(rows).filter((entry) => entry.day === row.day))
  const at = list.findIndex((entry) => entry.key === key)
  const other = list[at + direction]
  if (!other) {
    const day = row.day + direction
    return day >= 1 && day <= lastDay ? moveToDay(rows, row, day) : { rows }
  }
  if (!other.movable) return { rows, blocked: '고정된 일정과는 순서를 바꿀 수 없어요.' }
  // Only the two rows involved change; every other item keeps its saved order and times.
  // The two rows trade places and trade start times, each keeping its own length.
  const lengthOf = (entry) => (entry.start && entry.end ? minutes(entry.end) - minutes(entry.start) : null)
  const retime = (entry, from) => {
    if (!entry.start || !from.start) return { start: entry.start, end: entry.end }
    const length = lengthOf(entry)
    return { start: from.start, end: length !== null && minutes(from.start) + length < 1440 ? clock(minutes(from.start) + length) : entry.end }
  }
  const next = rows.map((entry) => {
    if (entry.key === row.key) return { ...entry, ...retime(row, other), order: other.order }
    if (entry.key === other.key) return { ...entry, ...retime(other, row), order: row.order }
    return entry
  })
  return { rows: next }
}

// Day and times for one row. A start without an end falls back to the one-hour default; clearing the
// start clears the whole time so the item is simply unscheduled for that day.
export function retimeRow(rows, key, { day, start, end }) {
  const row = rows.find((entry) => entry.key === key)
  if (!row || !row.movable) return { rows }
  const target = Number(day ?? row.day)
  const nextStart = start === undefined ? row.start : start || null
  let nextEnd = end === undefined ? row.end : end || null
  if (!nextStart) nextEnd = null
  else if (!nextEnd || minutes(nextEnd) <= minutes(nextStart)) nextEnd = defaultEndTime(nextStart)
  const last = Math.max(0, ...live(rows).filter((entry) => entry.day === target && entry.key !== key).map((entry) => entry.order))
  const next = rows.map((entry) => (entry.key !== key ? entry : {
    ...entry, day: target, start: nextStart, end: nextEnd, order: target === entry.day ? entry.order : last + 1,
  }))
  return { rows: sortByTime(next, target) }
}

// Timed items of a day end up in ascending time order. They only trade the slots timed items already hold,
// so untimed items stay where they are; if that would move a fixed item the day is left as it is.
function sortByTime(rows, day) {
  const inDay = sortRows(live(rows).filter((row) => row.day === day))
  const timed = inDay.filter((row) => row.start)
  const slots = timed.map((row) => row.order)
  const ordered = [...timed].sort((a, b) => minutes(a.start) - minutes(b.start) || a.order - b.order)
  const assigned = new Map(ordered.map((row, index) => [row.key, slots[index]]))
  if (ordered.some((row) => !row.movable && assigned.get(row.key) !== row.order)) return rows
  return rows.map((row) => (assigned.has(row.key) ? { ...row, order: assigned.get(row.key) } : row))
}

// 사용자가 뺀 일정은 저장 전까지 목록에 남겨 되돌릴 수 있게 한다.
export function toggleRemove(rows, key) {
  return rows.map((row) => {
    if (row.key !== key) return row
    if (row.userRemoved) {
      const { userRemoved, previousChange, ...rest } = row
      return { ...rest, removed: false, change: previousChange }
    }
    if (row.removed || !row.movable) return row
    return { ...row, removed: true, userRemoved: true, previousChange: row.change, change: 'REMOVE' }
  })
}

export function buildEdits(rows) {
  const edits = []
  for (const row of rows.filter((entry) => entry.userRemoved)) {
    edits.push({ ...(row.source.index !== undefined ? { index: row.source.index } : { itinerary_id: row.source.itemId }), remove: true })
  }
  for (const row of live(rows)) {
    const { original } = row
    if (row.day === original.day && row.order === original.order && row.start === original.start && row.end === original.end) continue
    edits.push({
      ...(row.source.index !== undefined ? { index: row.source.index } : { itinerary_id: row.source.itemId }),
      day_index: row.day, sort_order: row.order, start: row.start, end: row.end,
    })
  }
  return edits
}

export function editError(error) {
  const detail = error.response?.data?.error?.fields?.edits
  if (error.response?.status !== 400 || !detail) return null
  const codes = (Array.isArray(detail) ? detail : [detail]).map(String)
  return `수정한 일정을 저장하지 못했어요. ${codes.map((code) => editMessages[code] ?? '일정 조건을 다시 확인해 주세요.').join(' ')}`
}

const editMessages = {
  INSUFFICIENT_AIRPORT_BUFFER: '공항 이동·수속 여유 시간이 부족해요. 관광 시간이나 공항 여유 시간 설정을 바꿔 주세요.',
  OUTSIDE_FLIGHT_STAY: '항공편의 현지 도착 전이나 출발 후에는 관광 일정을 넣을 수 없어요.',
  FLIGHT_TIME_REQUIRED: '항공편이 있는 날은 관광 시작·종료 시각을 정해 주세요.',
  TIME_OVERLAP: '다른 일정과 시간이 겹쳐요.',
  INVALID_ITINERARY_TIME_OR_LOCATION: '시간이 올바르지 않아요.',
  DUPLICATE_SLOT: '같은 일차의 순서가 겹쳐요.',
  ITINERARY_PROTECTED: '고정된 일정은 옮길 수 없어요.',
  PACE_LIMIT_EXCEEDED: '하루에 넣을 수 있는 장소 수를 넘었어요.',
  ITINERARY_HAS_RECORDS: '방문 기록이나 지출이 연결된 일정은 뺄 수 없어요.',
  DAY_OUTSIDE_REQUEST: '여행 기간 밖의 일차예요.',
  BEFORE_ALLOWED_TIME: '이미 지난 시각이에요.',
}
