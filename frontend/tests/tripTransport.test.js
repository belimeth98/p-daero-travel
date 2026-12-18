import assert from 'node:assert/strict'
import test from 'node:test'
import { needsRoutePlanRefresh, tripRouteError } from '../src/api/tripTransport.js'
import { transportWarningMessages } from '../src/api/transport.js'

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

test('교통 공급원 경고는 등록한 안내를 표시하고 알 수 없는 응답은 하나의 안내로 표시한다', () => {
  assert.deepEqual(transportWarningMessages([
    'WALK_SEARCH_SUGGESTED', '합성 공급원 진단 내용', 'UNRECOGNIZED_CODE', 'toString',
    'WALK_SEARCH_SUGGESTED', null, ' ',
  ]), ['가까운 구간이에요. 도보 경로를 함께 조회해 보세요.', '일부 교통편 정보를 확인하지 못했어요.'])
  assert.deepEqual(transportWarningMessages(null), [])
})
