import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from '../src/api/client.js'
import { saveConditions, editError } from '../src/api/tripConsult.js'
import { proposalNotes } from '../src/api/tripProposals.js'
import { conflictLabels } from '../src/api/scheduleValidation.js'

test('공항 여유 시간 설정은 0분을 포함해 조건 버전과 함께 저장 요청에 유지한다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const calls = []
  api.defaults.adapter = async config => { calls.push(config); return { config, status: 200, data: {} } }
  await saveConditions(5, 2, { arrival_buffer_minutes: 0, departure_buffer_minutes: 180 })
  const request = calls.find(call => call.method === 'patch')
  assert.deepEqual(JSON.parse(request.data), { expected_revision: 2, arrival_buffer_minutes: 0, departure_buffer_minutes: 180 })
})

test('공항 여유 시간 부족은 수정 오류·초안 안내·저장 일정 검증에 같은 의미로 표시한다', () => {
  const error = { response: { status: 400, data: { error: { fields: { edits: ['INSUFFICIENT_AIRPORT_BUFFER'] } } } } }
  assert.match(editError(error), /공항.*여유 시간/)
  assert.match(proposalNotes(['INSUFFICIENT_AIRPORT_BUFFER']).join(' '), /공항.*여유 시간/)
  assert.match(conflictLabels.INSUFFICIENT_AIRPORT_BUFFER, /공항.*여유 시간/)
})
