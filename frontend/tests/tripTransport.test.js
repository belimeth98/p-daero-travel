import assert from 'node:assert/strict'
import test from 'node:test'
import { directionsUrl } from '../src/api/kakaoMap.js'
import { transportDuration, transportMode } from '../src/api/transport.js'
import { buildManualRoute, needsRoutePlanRefresh, tripRouteError } from '../src/api/tripTransport.js'

const responseError = (status, code) => ({ response: { status, data: { error: { code } } } })

test('변경된 여행은 최신 정보를 다시 불러온다', () => {
  assert.equal(needsRoutePlanRefresh(responseError(409, 'CONFLICT'), true), true)
  assert.equal(needsRoutePlanRefresh(responseError(404, 'NOT_FOUND')), true)
  assert.equal(needsRoutePlanRefresh(responseError(400, 'VALIDATION_ERROR'), true), false)
})

test('저장 응답이 유실되면 최신 상태를 확인한다', () => {
  const noResponse = { request: {} }
  assert.equal(needsRoutePlanRefresh(noResponse), false)
  assert.equal(needsRoutePlanRefresh(noResponse, true), true)
  assert.match(tripRouteError(noResponse, true), /저장 결과를 확인할 수 없어요/)
})

test('직접 입력한 교통편을 저장 형식으로 바꾼다', () => {
  const draft = { mode: 'TRANSIT', duration: 26, transfers: '', note: ' 202번 ' }
  assert.deepEqual(buildManualRoute(draft), { mode: 'TRANSIT', duration_min: 26, transfer_count: null, fare: null, note: '202번' })
  assert.equal(buildManualRoute({ ...draft, fare: 1500 }).fare, 1500)
  assert.throws(() => buildManualRoute({ ...draft, fare: -1 }), /교통비/)
  assert.equal(buildManualRoute({ ...draft, transfers: 0 }).transfer_count, 0)
  assert.throws(() => buildManualRoute({ ...draft, mode: '' }), /교통수단/)
  assert.throws(() => buildManualRoute({ ...draft, duration: 0 }), /소요 시간/)
  assert.throws(() => buildManualRoute({ ...draft, transfers: -1 }), /환승/)
})

test('카카오맵 길찾기 주소는 확인한 장소만 채우고 구분 문자를 뺀다', () => {
  const origin = { name: '오죽헌, 시립/박물관', latitude: 37.1, longitude: 128.2 }
  const destination = { name: '경포해변', latitude: 37.3, longitude: 128.4 }
  const both = directionsUrl(origin, destination)
  assert.equal(decodeURIComponent(both),
    'https://map.kakao.com/link/by/traffic/오죽헌  시립 박물관,37.1,128.2/경포해변,37.3,128.4')
  assert.match(directionsUrl(null, destination), /\/link\/to\//)
  assert.match(directionsUrl(origin), /\/link\/from\//)
  assert.equal(directionsUrl(), 'https://map.kakao.com/?target=traffic')
})

test('저장한 교통편의 수단과 시간을 표시한다', () => {
  assert.equal(transportMode({ mode: 'WALK' }), '도보')
  assert.equal(transportMode({ mode: 'BUS', transport_service_type: 'EXPRESS_BUS' }), '고속버스')
  assert.equal(transportDuration(3900), '1시간 5분')
})
