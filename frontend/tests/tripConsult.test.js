import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from '../src/api/client.js'
import { placeCheckNotes, remainingRecommendations } from '../src/api/tripConsult.js'
import { defaultEndTime } from '../src/api/trips.js'
import { conditionFeedback, noMatchingPlacesFeedback } from '../src/api/tripConsult.js'
import {
  arrangeSchedule, conditionChips, consultError, consultPreview, createDraft, draftError, firstSelectable, getConditions,
  listTripSessions, saveConditions, scheduleView, sendConsultMessage, withoutChip,
} from '../src/api/tripConsult.js'

const conditions = {
  revision: 3, pace: 'RELAXED', walk_less: true, notes: ['오전은 천천히'],
  places: [
    { query: '해운대', name: '해운대 해수욕장', destination_id: 7, day_index: 2, meal: 'LUNCH' },
    { query: '없는 곳', name: null, destination_id: null, day_index: null, meal: null },
  ],
}

test('반영된 출국·입국은 시각 미정이어도 일정 맨 앞과 뒤에 표시한다', () => {
  const items = [
    { id: 1, title: '출국', kind: 'MOVE', journey_boundary: 'OUTBOUND', day_index: 1, sort_order: 1 },
    { id: 2, title: '관광지', kind: 'VISIT', day_index: 1, sort_order: 2, local_start_time: '10:00' },
    { id: 3, title: '입국', kind: 'MOVE', journey_boundary: 'INBOUND', day_index: 1, sort_order: 3 },
  ]
  const rows = scheduleView(items, null)[0].rows
  assert.deepEqual(rows.map(row => row.title), ['출국', '관광지', '입국'])
  assert.equal(rows[0].notPlace, true)
  assert.equal(rows[0].time, null)
})

test('다른 추천 후보는 저장·초안·필수 장소를 제외하며 새로 읽은 상담 조건으로 복원한다', () => {
  const state = { recommendation_candidates: [
    { query: '해변1', destination_id: null }, { query: '해변 2', destination_id: null },
    { query: '이름이 다른 카탈로그', destination_id: 9 }, { query: '해변3', destination_id: null },
    { query: '남은 해변', destination_id: null, type_label: '해변' },
  ], places: [{ query: '해변3' }] }
  const items = [{ title: '해변1', status: 'PLANNED' }]
  const candidate = { changes: [
    { action: 'ADD', manual_place: { name: '해변2' } }, { action: 'ADD', destination_id: 9 },
  ] }
  assert.deepEqual(remainingRecommendations(state, items, candidate), [state.recommendation_candidates[4]])
  assert.deepEqual(remainingRecommendations(JSON.parse(JSON.stringify(state)), items, candidate), [state.recommendation_candidates[4]])
  assert.deepEqual(remainingRecommendations(null), [])
  assert.match(placeCheckNotes([{ query: '남은 해변', status: 'alternative' }])[0], /다른 추천 후보/)
})

test('여행 조건 입력 안내만 대화 피드백으로 분류한다', () => {
  const failure = (status, fields) => ({ response: { status, data: { error: { fields } } } })
  assert.equal(conditionFeedback(failure(400, { conditions: ['조건을 알려 주세요.'] })), '조건을 알려 주세요.')
  assert.equal(conditionFeedback(failure(400, { notes: ['인사말은 조건이 아니에요.'] })), '인사말은 조건이 아니에요.')
  for (const error of [failure(502, { conditions: ['실패'] }), failure(504, {}),
    failure(400, { trip: ['날짜를 정해 주세요.'] }), {}]) {
    assert.equal(conditionFeedback(error), '')
  }
})

test('빈 관광지 초안은 조건 수정을 안내하고 일정 충돌·만료·서비스 오류와 구분한다', () => {
  const message = noMatchingPlacesFeedback({ status: 'REJECTED', candidates: [] })
  assert.match(message, /조건에 맞는 관광지를 찾지 못했어요/)
  assert.match(message, /조건을 수정/)
  for (const proposal of [null, { status: 'VALIDATED', candidates: [] }, { status: 'EXPIRED', candidates: [] },
    { status: 'REJECTED', candidates: [{ selectable: false, issues: ['TIME_OVERLAP'] }] },
    { status: 'REJECTED' }, { response: { status: 502 } }]) {
    assert.equal(noMatchingPlacesFeedback(proposal), '')
  }
})

test('확인한 조건을 칩으로 보여주고 해당 조건만 뺀다', () => {
  const chips = conditionChips(conditions)
  assert.deepEqual(chips.map((chip) => chip.label), ['도보 적게', '여유로운 일정', '2일차 해운대 해수욕장 점심', '없는 곳', '오전은 천천히'])
  assert.equal(chips[3].unresolved, true)
  assert.deepEqual(withoutChip(conditions, chips[0]), { walk_less: false })
  assert.deepEqual(withoutChip(conditions, chips[1]), { pace: null })
  assert.deepEqual(withoutChip(conditions, chips[2]), { places: [{ query: '없는 곳', day_index: null, meal: null }] })
  assert.deepEqual(withoutChip(conditions, chips[4]), { notes: [] })
  assert.deepEqual(conditionChips({ ...conditions, notes: ['여유로운 일정', '도보 적게'] }).filter((chip) => chip.kind === 'note'), [])
  assert.deepEqual(conditionChips(null), [])
})

const items = [
  { id: 1, day_index: 1, sort_order: 1, local_start_time: '14:00:00', title: '부산역 도착', status: 'PLANNED' },
  { id: 2, day_index: 1, sort_order: 2, local_start_time: '16:00:00', title: '광안리 산책', status: 'PLANNED' },
  { id: 3, day_index: 3, sort_order: 1, local_start_time: '10:30:00', title: '부산역 이동', status: 'PLANNED' },
  { id: 4, day_index: 2, sort_order: 1, local_start_time: '09:00:00', title: '취소된 일정', status: 'CANCELLED' },
]

test('초안은 저장된 일정 위에 추가·이동·삭제를 표시하고 저장된 일정은 그대로 둔다', () => {
  const candidate = { changes: [
    { action: 'ADD', destination_id: 7, day_index: 2, sort_order: 1, start: '12:00:00', end: '13:00:00' },
    { action: 'MOVE', itinerary_id: 2, day_index: 2, sort_order: 2, start: '14:00:00', end: '15:00:00' },
    { action: 'REMOVE', itinerary_id: 3 },
    { action: 'ADD', manual_place: { name: '직접 후보' }, day_index: 3, sort_order: 2, start: '11:00', end: '12:00' },
  ] }
  const days = scheduleView(items, candidate, { 7: '해운대 점심' })
  assert.deepEqual(days.map((day) => day.day), [1, 2, 3])
  assert.deepEqual(days[1].rows.map((row) => [row.time, row.title, row.change]), [
    ['12:00', '해운대 점심', 'ADD'], ['14:00', '광안리 산책', 'MOVE'],
  ])
  assert.equal(days[1].rows[1].from, '1일차 16:00')
  assert.deepEqual(days[2].rows.map((row) => [row.title, row.change]), [['부산역 이동', 'REMOVE'], ['직접 후보', 'ADD']])
  assert.equal(days[2].rows[1].unverified, true)
  assert.equal(items[1].day_index, 1)
  assert.equal(days.flatMap((day) => day.rows).some((row) => row.title === '취소된 일정'), false)
})

test('초안이 없거나 승인된 뒤에는 저장된 일정을 그대로 보여준다', () => {
  assert.deepEqual(scheduleView(items, null)[0].rows.map((row) => row.change), [null, null])
  const approved = scheduleView(items, null, {}, [2])
  assert.equal(approved[0].rows[1].change, 'SAVED')
  assert.deepEqual(scheduleView([], null), [])
})

test('초안 상태 표시와 첫 승인 가능 후보', () => {
  assert.equal(consultPreview(null).label, '초안 전')
  assert.equal(consultPreview({ status: 'VALIDATED' }).label, '반영 전')
  assert.equal(consultPreview({ status: 'APPROVED' }).tone, 'done')
  assert.equal(firstSelectable({ candidates: [{ key: '1', selectable: false }, { key: '2', selectable: true }] }), '2')
  assert.equal(firstSelectable(null), '')
})

test('상담 API는 CSRF를 거쳐 조건 버전과 계획 버전을 함께 보낸다', async (context) => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const calls = []
  api.defaults.adapter = async (config) => {
    calls.push({ method: config.method, url: config.url, data: config.data && JSON.parse(config.data), params: config.params })
    return { config, status: 200, data: { results: [{ id: 5 }] } }
  }
  assert.deepEqual(await listTripSessions(9), [{ id: 5 }])
  await getConditions(5)
  await saveConditions(5, 3, { pace: null })
  await sendConsultMessage(5, '안녕')
  await createDraft(5, 4, 8)
  await sendConsultMessage(5, '밀렸어요', 'REPLAN')
  await createDraft(5, 4, 8, 'REPLAN')
  await arrangeSchedule(5, 8, [{ itinerary_id: 3, day_index: 1, sort_order: 2, start: '10:00', end: '11:00' }])
  const writes = calls.filter((call) => call.method !== 'get' || call.url.startsWith('ai/'))
  assert.deepEqual(calls.find((call) => call.url === 'ai/sessions/').params, { trip: 9, page_size: 20 })
  assert.deepEqual(writes.find((call) => call.url.endsWith('conditions/') && call.method === 'patch').data, { expected_revision: 3, pace: null })
  assert.deepEqual(writes.find((call) => call.url.endsWith('consult/')).data, { content: '안녕', purpose: 'GENERATE' })
  assert.deepEqual(writes.find((call) => call.url.endsWith('draft/')).data, { expected_revision: 4, purpose: 'GENERATE', expected_plan_version: 8 })
  assert.equal(writes.filter((call) => call.url.endsWith('consult/'))[1].data.purpose, 'REPLAN')
  assert.equal(writes.filter((call) => call.url.endsWith('draft/'))[1].data.purpose, 'REPLAN')
  const arranged = writes.find((call) => call.url.endsWith('arrange/')).data
  assert.equal(arranged.expected_plan_version, 8)
  assert.equal(arranged.edits[0].itinerary_id, 3)
})

test('실패 안내는 입력과 조건이 유지됨을 알려준다', () => {
  const failure = (status, data = {}) => ({ response: { status, data } })
  assert.match(consultError(failure(504)), /그대로/)
  assert.match(consultError(failure(502)), /그대로/)
  assert.match(consultError(failure(409)), /최신/)
  assert.match(draftError(failure(400, { error: { fields: { trip: ['여행 날짜를 먼저 정하면 일정 초안을 만들 수 있어요.'] } } })), /날짜/)
  assert.match(draftError(failure(409, { error: { code: 'CONFLICT' } })), /최신/)
  assert.match(draftError(failure(504)), /시간이 초과/)
  assert.match(draftError(failure(503)), /관광지 정보를 확인하지 못했어요/)
  assert.equal(conditionFeedback(failure(503)), '')
})

test('시작 시각만 있으면 종료는 1시간 뒤이고 하루를 넘기지 않는다', () => {
  assert.equal(defaultEndTime('10:00'), '11:00')
  assert.equal(defaultEndTime('09:30:00'), '10:30')
  assert.equal(defaultEndTime('23:30'), '23:59')
  assert.equal(defaultEndTime(''), null)
  assert.equal(defaultEndTime(null), null)
})

test('카카오맵 확인 결과를 장소별 문장으로 보여 준다', () => {
  const notes = placeCheckNotes([{ query: '금진항', status: 'added' }, { query: '없는곳', status: 'not_found' }])
  assert.match(notes[0], /^금진항: 카카오맵에서 확인해/)
  assert.match(notes[1], /^없는곳: 카카오맵에서 찾지 못해/)
  assert.deepEqual(placeCheckNotes(), [])
})

import { buildEdits, draftRows, groupRows, moveRow, retimeRow, editError, toggleRemove } from '../src/api/tripConsult.js'

test('귀국일 초안은 기존 항공편 앞의 관광을 시간 순서로 보여 주고 조회만으로 수정 요청을 만들지 않는다', () => {
  const items = [{ id: 7, title: 'NRT → ICN', kind: 'FLIGHT', is_fixed: true,
    day_index: 3, sort_order: 1, local_start_time: '11:00', local_end_time: '13:30' }]
  const candidate = { changes: [{ action: 'ADD', manual_place: { name: '도쿄 전망대' },
    day_index: 3, sort_order: 2, start: '09:00', end: '10:00' }] }
  const rows = draftRows(items, candidate)
  assert.deepEqual(groupRows(rows)[0].rows.map(row => row.title), ['도쿄 전망대', 'NRT → ICN'])
  assert.deepEqual(buildEdits(rows), [])
  assert.equal(items[0].sort_order, 1)
})

const savedItems = [
  { id: 1, title: '기존 산책', day_index: 1, sort_order: 1, local_start_time: '09:00:00', local_end_time: '10:00:00', status: 'PLANNED', kind: 'VISIT' },
  { id: 2, title: '고정 약속', day_index: 1, sort_order: 2, local_start_time: '18:00:00', local_end_time: '19:00:00', status: 'PLANNED', kind: 'VISIT', is_fixed: true },
]
const draft = { changes: [
  { action: 'ADD', manual_place: { name: '금진항' }, day_index: 1, sort_order: 3, start: '11:00:00', end: '12:00:00' },
  { action: 'ADD', destination_id: 7, day_index: 2, sort_order: 1, start: '10:00:00', end: '11:30:00' },
] }
const names = { 7: '헌화로' }

test('초안 목록은 기존 일정과 추가 일정을 일차·순서대로 묶는다', () => {
  const days = groupRows(draftRows(savedItems, draft, {}), names)
  assert.deepEqual(days.map((d) => d.rows.map((r) => r.title)), [['기존 산책', '고정 약속', '금진항'], ['헌화로']])
  assert.equal(days[0].rows[2].time, '11:00')
})

test('순서를 바꾸면 두 일정이 자리와 시작 시각을 맞바꾸고 각자의 길이를 유지한다', () => {
  const rows = draftRows([{ ...savedItems[0] }], { changes: [draft.changes[0], { ...draft.changes[0], manual_place: { name: '다른곳' }, sort_order: 4, start: '13:00:00', end: '15:00:00' }] }, {})
  const moved = moveRow(rows, 'add-1', -1)
  const sorted = groupRows(moved.rows)[0].rows
  assert.deepEqual(sorted.map((r) => [r.title, r.start, r.end, r.order]), [
    ['기존 산책', '09:00', '10:00', 1], ['다른곳', '11:00', '13:00', 3], ['금진항', '13:00', '14:00', 4],
  ])
})

test('고정된 일정과는 순서를 바꾸거나 그 순서를 밀어낼 수 없다', () => {
  const rows = draftRows(savedItems, draft, {})
  const blocked = moveRow(rows, 'add-0', -1)
  assert.match(blocked.blocked, /고정/)
  assert.equal(blocked.rows, rows)
  const pushed = retimeRow(rows, 'add-0', { day: 1 })
  assert.deepEqual(buildEdits(pushed.rows), [])
})

test('시작 시각만 넣으면 종료는 1시간 뒤이고, 비우면 시간 미정이 된다', () => {
  const rows = draftRows(savedItems, draft, {})
  const timed = retimeRow(rows, 'add-1', { start: '14:30', end: '' }).rows.find((r) => r.key === 'add-1')
  assert.deepEqual([timed.start, timed.end], ['14:30', '15:30'])
  const cleared = retimeRow(rows, 'add-1', { start: '' }).rows.find((r) => r.key === 'add-1')
  assert.deepEqual([cleared.start, cleared.end], [null, null])
})

test('수정한 항목만 서버에 보내고 기존 일정은 itinerary_id로 보낸다', () => {
  const rows = draftRows(savedItems, draft, {})
  assert.deepEqual(buildEdits(rows), [])
  const edited = retimeRow(rows, 'add-0', { day: 2, start: '12:00' })
  assert.deepEqual(buildEdits(edited.rows), [{ index: 0, day_index: 2, sort_order: 2, start: '12:00', end: '13:00' }])
  const loose = retimeRow(rows, 'item-1', { day: 2 })
  assert.equal(loose.blocked, undefined)
  const edits = buildEdits(loose.rows)
  assert.ok(edits.some((edit) => edit.itinerary_id === 1 && edit.day_index === 2))
})

test('수정 거부 사유를 장소 이름 없이 안내한다', () => {
  const error = { response: { status: 400, data: { error: { fields: { edits: ['TIME_OVERLAP'] } } } } }
  assert.match(editError(error), /겹쳐요/)
  assert.equal(editError({ response: { status: 409, data: {} } }), null)
})

test('시간을 정하면 그 일차의 시간 있는 일정이 오름차순으로 정렬된다', () => {
  const items = [
    { id: 1, title: 'A', day_index: 1, sort_order: 1, local_start_time: '09:00:00', local_end_time: '10:00:00', status: 'PLANNED', kind: 'VISIT' },
    { id: 2, title: '시간 미정', day_index: 1, sort_order: 2, local_start_time: null, local_end_time: null, status: 'PLANNED', kind: 'VISIT' },
    { id: 3, title: 'C', day_index: 1, sort_order: 3, local_start_time: '15:00:00', local_end_time: '16:00:00', status: 'PLANNED', kind: 'VISIT' },
    { id: 4, title: 'D', day_index: 1, sort_order: 4, local_start_time: '18:00:00', local_end_time: '19:00:00', status: 'PLANNED', kind: 'VISIT' },
  ]
  const rows = draftRows(items, null)
  const titles = (list) => groupRows(list)[0].rows.map((row) => row.title)
  const moved = retimeRow(rows, 'item-4', { start: '07:30' }).rows
  assert.deepEqual(titles(moved), ['D', '시간 미정', 'A', 'C'])
  const filled = retimeRow(rows, 'item-2', { start: '12:00' }).rows
  assert.deepEqual(titles(filled), ['A', '시간 미정', 'C', 'D'].map((t) => (t === '시간 미정' ? '시간 미정' : t)))
  assert.deepEqual(groupRows(filled)[0].rows.map((row) => row.time), ['09:00', '12:00', '15:00', '18:00'])
})

test('고정된 일정의 순서가 달라지게 되면 자동 정렬하지 않는다', () => {
  const items = [
    { id: 1, title: '고정', day_index: 1, sort_order: 1, local_start_time: '18:00:00', local_end_time: '19:00:00', status: 'PLANNED', kind: 'VISIT', is_fixed: true },
    { id: 2, title: '자유', day_index: 1, sort_order: 2, local_start_time: '20:00:00', local_end_time: '21:00:00', status: 'PLANNED', kind: 'VISIT' },
  ]
  const result = retimeRow(draftRows(items, null), 'item-2', { start: '08:00' })
  assert.deepEqual(groupRows(result.rows)[0].rows.map((row) => row.title), ['고정', '자유'])
})

test('초안에서 뺀 일정은 삭제 요청이 되고 되돌릴 수 있다', () => {
  const rows = draftRows([], { changes: [{ action: 'ADD', destination_id: 7, day_index: 1, sort_order: 1, start: '10:00', end: '11:00' }] })
  const removed = toggleRemove(rows, rows[0].key)
  assert.deepEqual(buildEdits(removed), [{ index: 0, remove: true }])
  assert.deepEqual(buildEdits(toggleRemove(removed, rows[0].key)), [])
})

test('일찍 마무리하는 일차는 조건 칩으로 보이고 칩을 빼면 그 일차만 해제된다', async () => {
  const { conditionChips, withoutChip } = await import('../src/api/tripConsult.js')
  const conditions = { walk_less: false, pace: null, places: [], notes: [], early_end_days: [2, 3], early_end_by: '15:00' }
  const chips = conditionChips(conditions)
  assert.deepEqual(chips.map((chip) => chip.label), ['2일차 15:00까지 마무리', '3일차 15:00까지 마무리'])
  assert.deepEqual(withoutChip(conditions, chips[0]), { early_end_days: [3] })
})

test('운영 시간·이동 시간 미확인 경고는 한 줄로 합치고 새 경고는 안내 문구를 가진다', async () => {
  const { proposalNotes } = await import('../src/api/tripProposals.js')
  const merged = proposalNotes(['OPENING_HOURS_UNVERIFIED', 'TRAVEL_TIME_UNVERIFIED', 'EARLY_END_NOT_MET'])
  assert.equal(merged.length, 2)
  assert.match(merged[0], /운영 시간.*이동 시간/)
  assert.match(merged[1], /일찍 마무리/)
  assert.match(proposalNotes(['FAR_APART_SAME_DAY'])[0], /멀리/)
  assert.match(proposalNotes(['TRAVEL_TIME_UNVERIFIED'])[0], /이동 시간/)
})

test('일차 탭은 여행 일수와 항상 같고 일정이 없는 일차도 남는다', async () => {
  const { dayTabsFor } = await import('../src/api/trips.js')
  assert.deepEqual(dayTabsFor({ duration_days: 4, itineraries: [] }), [1, 2, 3, 4])
  assert.deepEqual(dayTabsFor({ duration_days: 14 }).length, 14)
  assert.deepEqual(dayTabsFor({ duration_days: 15 }), [])
  assert.deepEqual(dayTabsFor(null), [])
})

test('하루의 끝에서 화살표를 누르면 옆 일차의 빈 시간으로 옮긴다', () => {
  const visit = (id, day, order, start, end) => ({ id, title: `장소${id}`, kind: 'PLACE', status: 'PLANNED',
    day_index: day, sort_order: order, local_start_time: start, local_end_time: end })
  const rows = draftRows([visit(1, 1, 1, '09:00', '10:00'), visit(2, 1, 2, '10:30', '11:30'), visit(3, 2, 1, '09:00', '10:00')], null)
  const where = (result, key) => result.rows.filter((r) => r.key === key).map((r) => [r.day, r.start, r.end])[0]
  assert.deepEqual(where(moveRow(rows, 'item-3', -1, 2), 'item-3'), [1, '11:30', '12:30'])
  assert.deepEqual(where(moveRow(rows, 'item-2', 1, 2), 'item-2'), [2, '10:30', '11:30'])
  assert.equal(moveRow(rows, 'item-1', -1, 2).rows, rows)
  assert.equal(moveRow(rows, 'item-3', 1, 2).rows, rows)
})
