import assert from 'node:assert/strict'
import test from 'node:test'
import { kakaoPlaceSearchLink } from '../src/api/placeLinks.js'
import { transportCost, transportDistance, transportDuration, transportMode, transportResultMessages } from '../src/api/transport.js'
import { buildSegmentOverrides, tripRouteError } from '../src/api/tripTransport.js'
import { draftRows } from '../src/api/tripConsult.js'

test('저장된 도시와 장소명만으로 인코딩된 카카오맵 검색 링크를 만든다', () => {
  const link = kakaoPlaceSearchLink('합성 해변/전망대', '강릉시')
  assert.equal(link, 'https://map.kakao.com/link/search/' + encodeURIComponent('강릉시 합성 해변/전망대'))
  assert.equal(kakaoPlaceSearchLink(null), '')
})

test('대중교통 시간·거리·수단·요금을 올바른 단위와 기준으로 표시한다', () => {
  assert.equal(transportDuration(1500), '25분')
  assert.equal(transportDistance(5321), '5.321 km')
  assert.equal(transportMode({ mode: 'TRANSIT' }), '대중교통')
  assert.match(transportCost({ amount: '1450', currency_code: 'KRW', cost_basis: 'PER_PERSON', price_kind: 'REFERENCE' }), /1인 기준.*참고/)
  assert.equal(transportCost({ amount: null, currency_code: 'KRW' }), '미확인')
  assert.notEqual(transportCost({ amount: '0', currency_code: 'KRW' }), '미확인')
})

test('카카오 대중교통 오류의 출처와 일정 화면 인증 오류를 구분해 안내한다', () => {
  assert.match(transportResultMessages({ provider_errors: [{ provider: 'KAKAO_TRANSIT', code: 'AUTH_ERROR' }] })[0], /카카오맵.*인증/)
  assert.match(tripRouteError({ response: { status: 503, data: { error: { code: 'TRANSPORT_AUTH_ERROR' } } } }), /인증/)
})

test('AI 초안의 직접 입력 장소는 검색 지역으로 사용할 도시 ID를 보존한다', () => {
  const rows = draftRows([], { changes: [{ action: 'ADD', day_index: 1, sort_order: 1,
    manual_place: { name: '합성 해변', city_id: 4 } }] })
  assert.equal(rows[0].cityId, 4)
})

test('택시만 허용한 여행도 주소 좌표로 교통편을 조회할 수 있다', () => {
  const draft = { mode: 'COORDINATE', origin: { name: '합성 출발', latitude: 37.5, longitude: 127 }, destination: { name: '합성 도착', latitude: 37.6, longitude: 127.1 } }
  assert.deepEqual(buildSegmentOverrides(draft, {}, ['TAXI']).allowed_modes, ['TAXI'])
})
