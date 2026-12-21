import { api } from './client.js'
import { chatError, newChatSession } from './assistant.js'
import { proposalError } from './tripProposals.js'
import { writeTrip } from './trips.js'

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

export async function sendConsultMessage(sessionId, content) {
  const { data } = await writeTrip('post', `${sessionUrl(sessionId)}consult/`, { data: { content } })
  return data
}

export async function createDraft(sessionId, revision, planVersion) {
  const { data } = await writeTrip('post', `${sessionUrl(sessionId)}draft/`, {
    version: planVersion, data: { expected_revision: revision },
  })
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
  const fields = error.response?.data?.error?.fields
  const message = fields?.trip
  if (error.response?.status === 400 && message) return Array.isArray(message) ? message.join(' ') : String(message)
  if (error.response?.status === 409 && error.response?.data?.error?.code === 'CONFLICT') {
    return '다른 곳에서 상담 조건이나 여행이 바뀌었어요. 최신 내용을 불러온 뒤 다시 시도해 주세요.'
  }
  return proposalError(error)
}

// Chips mirror the server-confirmed conditions one to one, so removing a chip removes exactly that condition.
export function conditionChips(conditions) {
  if (!conditions) return []
  const chips = []
  if (conditions.walk_less) chips.push({ key: 'walk', label: '도보 적게', kind: 'walk' })
  if (conditions.pace) chips.push({ key: 'pace', label: paceChipLabels[conditions.pace], kind: 'pace' })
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
  if (chip.kind === 'place') return { places: conditions.places.filter((_, index) => index !== chip.index).map(placeInput) }
  return { notes: conditions.notes.filter((_, index) => index !== chip.index) }
}

export function placeInput(place) {
  return { query: place.query, day_index: place.day_index ?? null, meal: place.meal ?? null }
}

const hhmm = (value) => (value ? value.slice(0, 5) : null)

function ordered(rows) {
  return rows.sort((a, b) => a.day - b.day || (a.time ?? '99:99').localeCompare(b.time ?? '99:99') || a.order - b.order)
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
export function scheduleView(items, candidate, names = {}, changedIds = []) {
  const active = items.filter((item) => item.status !== 'CANCELLED')
  const rows = new Map(active.map((item) => [item.id, {
    key: `item-${item.id}`, day: item.day_index, order: item.sort_order, time: hhmm(item.local_start_time),
    title: item.title || `일정 ${item.id}`, change: changedIds.includes(item.id) ? 'SAVED' : null,
  }]))
  const added = []
  for (const [index, change] of (candidate?.changes ?? []).entries()) {
    if (change.action === 'ADD') {
      added.push({
        key: `add-${index}`, day: change.day_index, order: change.sort_order, time: hhmm(change.start), change: 'ADD',
        title: change.manual_place?.name ?? names[change.destination_id] ?? `관광지 ${change.destination_id}`,
        unverified: Boolean(change.manual_place),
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

export const changeLabels = { ADD: '추가', MOVE: '이동', REMOVE: '삭제', SAVED: '반영됨' }

export function firstSelectable(proposal) {
  return proposal?.candidates.find((candidate) => candidate.selectable)?.key ?? ''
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
