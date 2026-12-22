import assert from 'node:assert/strict'
import test from 'node:test'
import { transportResultMessages } from '../src/api/transport.js'

test('모르는 공급원 문구는 출력하지 않고 기존 응답도 처리한다', () => {
  assert.deepEqual(transportResultMessages({ warnings: [], provider_errors: [] }), [])
  const messages = transportResultMessages({ warnings: ['UPSTREAM_ERROR'],
    provider_errors: [{ provider: 'unsafe raw detail', code: 'unsafe error' }], excluded: [] })
  assert.equal(messages.length, 1)
  assert.equal(messages[0].includes('unsafe'), false)
})
