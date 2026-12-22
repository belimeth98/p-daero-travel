import assert from 'node:assert/strict'
import test from 'node:test'
import { travelValidationMessage, conflictLabels } from '../src/api/scheduleValidation.js'
import { proposalError } from '../src/api/tripProposals.js'
import { draftRows } from '../src/api/tripConsult.js'

test('이동 불가능·조회 실패·미확인은 각각 다른 안내를 제공한다', () => {
  assert.match(travelValidationMessage({ status: 'INFEASIBLE' }), /부족/)
  assert.match(travelValidationMessage({ status: 'INFEASIBLE', reason: 'MISSED_DEPARTURE' }), /출발 시각/)
  assert.match(travelValidationMessage({ status: 'LOOKUP_FAILED' }), /조회 실패/)
  assert.match(travelValidationMessage({ status: 'UNVERIFIED', reason: 'LOCATION_UNVERIFIED' }), /정확한 장소/)
  assert.match(travelValidationMessage({ status: 'UNVERIFIED', reason: 'TIME_MISSING' }), /시각/)
  assert.equal(conflictLabels.TRAVEL_TIME_INFEASIBLE, '이동시간 부족')
  assert.match(proposalError({ response: { status: 400, data: { error: { code: 'SCHEDULE_VALIDATION_FAILED' } } } }), /이동시간.*수정/)
})

test('AI 편집 목록에서 고정·방문 완료·지난 일정은 보호한다', () => {
  const base = { id: 1, kind: 'VISIT', status: 'PLANNED', day_index: 1, sort_order: 1,
    local_start_time: '10:00', local_end_time: '11:00', start_at: '2000-01-01T00:00:00Z' }
  assert.equal(draftRows([base], null)[0].movable, false)
  assert.equal(draftRows([{ ...base, start_at: '2100-01-01T00:00:00Z' }], null)[0].movable, true)
  assert.equal(draftRows([{ ...base, start_at: null, is_fixed: true }], null)[0].movable, false)
  assert.equal(draftRows([{ ...base, start_at: null, status: 'VISITED' }], null)[0].movable, false)
})
