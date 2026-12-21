import assert from 'node:assert/strict'
import test from 'node:test'
import { transportResultMessages } from '../src/api/transport.js'

test('택시 예산 초과와 대중교통 인증 실패를 분리해서 안내한다', () => {
  const result = { warnings: ['AUTH_ERROR', 'BUDGET_LIMIT_EXCLUDED', 'CURRENT_ROAD_ESTIMATE'],
    provider_errors: [{ provider: 'ODSAY', code: 'AUTH_ERROR' }],
    excluded: [{ mode: 'TAXI', reason: 'BUDGET_EXCEEDED' }] }
  const messages = transportResultMessages(result)
  assert.equal(messages.length, 3)
  assert.match(messages[0], /대중교통 서비스 인증/)
  assert.match(messages[1], /택시 1건.*예산 상한 적용/)
  assert.match(messages[2], /조회 시점/)
  assert.equal(messages.filter(x => /인증/.test(x)).length, 1)
})

test('모르는 공급원 문구는 출력하지 않고 기존 응답도 처리한다', () => {
  assert.deepEqual(transportResultMessages({ warnings: [], provider_errors: [] }), [])
  const messages = transportResultMessages({ warnings: ['UPSTREAM_ERROR'],
    provider_errors: [{ provider: 'unsafe raw detail', code: 'unsafe error' }], excluded: [] })
  assert.equal(messages.length, 1)
  assert.equal(messages[0].includes('unsafe'), false)
})
