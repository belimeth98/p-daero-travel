import assert from 'node:assert/strict'
import test from 'node:test'
import { googlePlaceSearchLink, kakaoPinLink, kakaoPlaceIdLink, kakaoPlaceSearchLink, placeMapLabel, placeMapLink } from '../src/api/placeLinks.js'
import { draftRows, scheduleView } from '../src/api/tripConsult.js'

test('국내 장소는 기존 카카오맵 검색 링크를 유지한다', () => {
  const url = placeMapLink('합성 공원', 'KR', '대전광역시')
  assert.equal(url, kakaoPlaceSearchLink('합성 공원', '대전광역시'))
  assert.equal(new URL(url).origin, 'https://map.kakao.com')
  assert.equal(decodeURIComponent(new URL(url).pathname), '/link/search/대전광역시 합성 공원')
  assert.equal(placeMapLabel('KR'), '카카오맵')
})

test('해외 및 국가 미확인 장소는 원래 이름과 방문 도시로 구글맵을 연다', () => {
  for (const country of ['JP', 'AU', '', null]) {
    const url = new URL(placeMapLink('  합성 & 장소 #1?  ', country, '  시드니  '))
    assert.equal(url.origin, 'https://www.google.com')
    assert.equal(url.pathname, '/maps/search/')
    assert.equal(url.searchParams.get('api'), '1')
    assert.equal(url.searchParams.get('query'), '시드니 합성 & 장소 #1?')
    assert.equal(url.searchParams.size, 2)
    assert.equal(placeMapLabel(country), 'Google Maps')
  }
  assert.equal(new URL(googlePlaceSearchLink('합성 장소')).searchParams.get('query'), '합성 장소')
  for (const name of ['', '  ', null, 4]) assert.equal(googlePlaceSearchLink(name), '')
})

test('해외 수동 장소는 초안부터 저장 일정까지 지도 선택에 필요한 도시를 유지한다', () => {
  const candidate = { changes: [{ action: 'ADD', day_index: 1, sort_order: 1, start: '10:00', end: '11:00',
    manual_place: { name: '합성 장소', city_id: 7 } }] }
  assert.equal(draftRows([], candidate)[0].cityId, 7)
  assert.equal(scheduleView([], candidate)[0].rows[0].cityId, 7)
  const saved = [{ id: 9, title: '합성 장소', city_id: 7, day_index: 1, sort_order: 1, kind: 'VISIT', status: 'PLANNED' }]
  assert.equal(draftRows(saved, null)[0].cityId, 7)
  assert.equal(scheduleView(saved, null)[0].rows[0].cityId, 7)
})

test('좌표를 아는 국내 장소는 카카오맵 핀 링크로 연다', () => {
  const url = new URL(kakaoPinLink('합성, 공원', 36.1, 127.2))
  assert.equal(url.origin, 'https://map.kakao.com')
  assert.equal(decodeURIComponent(url.pathname), '/link/map/합성  공원,36.1,127.2')
})

test('저장한 카카오 장소 ID만 장소 링크로 만든다', () => {
  assert.equal(kakaoPlaceIdLink('1002'), 'https://map.kakao.com/link/map/1002')
  for (const id of [null, '', 'abc', '1/2']) assert.equal(kakaoPlaceIdLink(id), '')
})
