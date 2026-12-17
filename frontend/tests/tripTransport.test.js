import assert from 'node:assert/strict'
import test from 'node:test'
import { needsRoutePlanRefresh, tripRouteError } from '../src/api/tripTransport.js'

const responseError = (status, code) => ({ response: { status, data: { error: { code } } } })

test('만료한 교통편과 변경된 여행을 구분한다', () => {
  assert.equal(needsRoutePlanRefresh(responseError(409, 'OPTION_CHANGED'), true), false)
  assert.equal(needsRoutePlanRefresh(responseError(409, 'CONFLICT'), true), true)
  assert.equal(needsRoutePlanRefresh(responseError(404, 'NOT_FOUND')), true)
})

test('저장 응답이 유실되면 최신 상태를 확인하고 공급원 지연은 저장을 다시 시도할 수 있다', () => {
  const noResponse = { request: {} }
  const timeout = responseError(504, 'UPSTREAM_TIMEOUT')
  assert.equal(needsRoutePlanRefresh(noResponse), false)
  assert.equal(needsRoutePlanRefresh(noResponse, true), true)
  assert.equal(needsRoutePlanRefresh(timeout, true), false)
  assert.match(tripRouteError(noResponse, true), /저장 결과를 확인할 수 없어요/)
  assert.match(tripRouteError(timeout, true), /다시 저장해 주세요/)
  assert.match(tripRouteError(timeout), /교통편 조회 응답/)
})
