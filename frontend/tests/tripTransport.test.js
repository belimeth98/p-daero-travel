import assert from 'node:assert/strict'
import test from 'node:test'
import { directionsUrl } from '../src/api/kakaoMap.js'
import { api } from '../src/api/client.js'
import { googleDirectionsUrl, readSegmentDirections, segmentUsesGoogle } from '../src/api/tripDirections.js'
import { transportDuration, transportMode } from '../src/api/transport.js'
import { activeItineraries, buildManualRoute, needsRoutePlanRefresh, tripRouteError } from '../src/api/tripTransport.js'

const responseError = (status, code) => ({ response: { status, data: { error: { code } } } })

test('출국·입국 준비 항목은 관광지 간 길찾기 장소로 사용하지 않는다', () => {
  const items = [
    { id: 1, journey_boundary: 'OUTBOUND', day_index: 1, sort_order: 1 },
    { id: 2, day_index: 1, sort_order: 2 }, { id: 3, day_index: 1, sort_order: 3 },
    { id: 4, journey_boundary: 'INBOUND', day_index: 1, sort_order: 4 },
  ]
  assert.deepEqual(activeItineraries(items).map(item => item.id), [2, 3])
})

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

const mixedTrip = { id: 9, trip_type: 'DOMESTIC', cities: [
  { city_id: 1, country_code: 'KR', name_ko: '서울특별시' },
  { city_id: 2, country_code: 'AU', name_ko: '시드니' },
] }
const foreignFrom = { id: 10, city_id: 2, title: '합성 오페라 명소' }
const foreignTo = { id: 11, city_id: 2, title: '합성 박물관' }

test('교통편 지도는 각 구간의 국가로 결정해 해외는 구글맵·국내는 카카오맵을 쓴다', () => {
  assert.equal(segmentUsesGoogle(mixedTrip, foreignFrom, foreignTo), true)
  assert.equal(segmentUsesGoogle(mixedTrip, { city_id: 1 }, { city_id: 1 }), false)
  assert.equal(segmentUsesGoogle(mixedTrip, { city_id: 1 }, foreignTo), true)
  assert.equal(segmentUsesGoogle(mixedTrip, foreignFrom, { city_id: 1 }), true)
  assert.equal(segmentUsesGoogle(mixedTrip, {}, {}), true)
  assert.equal(segmentUsesGoogle({ cities: [mixedTrip.cities[0]] }, {}, {}), false)
})

test('구글맵 길찾기는 좌표 없이 저장된 장소명·도시·확인된 ID를 안전하게 전달한다', () => {
  const from = { ...foreignFrom, title: '합성 &destination=다른곳 / #1', google_place_id: 'synthetic-origin' }
  const to = { ...foreignTo, google_place_id: 'synthetic-destination' }
  const url = new URL(googleDirectionsUrl(mixedTrip, from, to))
  assert.equal(url.origin, 'https://www.google.com')
  assert.equal(url.pathname, '/maps/dir/')
  assert.equal(url.searchParams.get('api'), '1')
  assert.equal(url.searchParams.get('travelmode'), 'transit')
  assert.equal(url.searchParams.get('origin'), '합성 &destination=다른곳 / #1, 시드니, AU')
  assert.equal(url.searchParams.get('destination'), '합성 박물관, 시드니, AU')
  assert.equal(url.searchParams.get('origin_place_id'), 'synthetic-origin')
  assert.equal(url.searchParams.get('destination_place_id'), 'synthetic-destination')
  assert.equal(url.searchParams.size, 6)
  assert.equal(url.hash, '')
  const invalid = new URL(googleDirectionsUrl(mixedTrip,
    { ...from, google_place_id: 'bad&origin=x' }, { ...to, google_place_id: '../bad' }))
  assert.equal(invalid.searchParams.has('origin_place_id'), false)
  assert.equal(invalid.searchParams.has('destination_place_id'), false)
})

test('해외 교통편은 국내 위치 조회 API를 호출하지 않고 즉시 구글맵 길찾기를 준비한다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  let calls = 0
  api.defaults.adapter = async () => { calls++; throw new Error('Unexpected domestic lookup') }
  const result = await readSegmentDirections(mixedTrip, foreignFrom, foreignTo)
  assert.equal(calls, 0)
  assert.equal(result.provider, 'GOOGLE')
  assert.equal(new URL(result.url).searchParams.get('destination'), '합성 박물관, 시드니, AU')
  assert.equal(result.unfound, false)
})

test('국내 교통편은 기존 위치 조회와 카카오맵 출발·도착 좌표를 유지한다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const places = {
    origin: { name: '출발 장소', latitude: 37.1, longitude: 127.1 },
    destination: { name: '도착 장소', latitude: 37.2, longitude: 127.2 },
  }
  const calls = []
  api.defaults.adapter = async config => { calls.push(config); return { config, status: 200, data: places } }
  const result = await readSegmentDirections(mixedTrip,
    { id: 10, city_id: 1, title: '출발 장소' }, { id: 11, city_id: 1, title: '도착 장소' })
  assert.equal(calls.length, 1)
  assert.equal(calls[0].url, 'trips/9/segment-places/')
  assert.deepEqual(calls[0].params, { from_itinerary_id: 10, to_itinerary_id: 11 })
  assert.equal(result.provider, 'KAKAO')
  assert.equal(result.url, directionsUrl(places.origin, places.destination))
  assert.equal(result.unfound, false)
})

test('국내 위치 조회에 실패하면 기존 카카오맵 직접 검색으로 안내한다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  api.defaults.adapter = async () => { throw new Error('Synthetic unavailable') }
  const result = await readSegmentDirections({ id: 9, cities: [mixedTrip.cities[0]] },
    { id: 10, city_id: 1 }, { id: 11, city_id: 1 })
  assert.equal(result.provider, 'KAKAO')
  assert.equal(result.url, directionsUrl())
  assert.equal(result.unfound, true)
})
