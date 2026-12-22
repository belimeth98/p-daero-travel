import test from 'node:test'
import assert from 'node:assert/strict'
import { externalPlaceSearch } from '../src/api/catalogFallback.js'
import { tripPlaceEntry, tripLoginTarget } from '../src/api/trips.js'

test('외부 지도는 고정된 제공자 URL을 사용하고 검색어를 URL 값으로 인코딩한다', () => {
  const term = '가상 식당 & 카페 #1'
  const domestic = externalPlaceSearch({ country: 'KR', city: '대전광역시', search: term })
  assert.equal(new URL(domestic.url).hostname, 'map.kakao.com')
  assert.equal(new URL(domestic.url).searchParams.get('q'), '대전광역시 ' + term)
  const overseas = externalPlaceSearch({ country: 'JP', search: '도쿄 공원' })
  assert.equal(new URL(overseas.url).hostname, 'www.google.com')
  assert.equal(new URL(overseas.url).searchParams.get('query'), '도쿄 공원')
  assert.equal(externalPlaceSearch({ search: '' }), null)
  assert.equal(externalPlaceSearch({ search: 'https://example.org/?secret=1' }).url.startsWith('https://map.kakao.com/?q='), true)
})

test('직접 입력은 명시적 진입만 허용하고 제목과 기존 관광지 진입을 보존한다', () => {
  assert.deepEqual(tripPlaceEntry({ place_entry: 'manual', place_title: '  합성\n장소  ' }),
    { place_entry: 'manual', place_title: '합성 장소' })
  assert.deepEqual(tripPlaceEntry({ place_entry: 'manual' }), { place_entry: 'manual' })
  assert.deepEqual(tripPlaceEntry({ place_title: '진입하지 않음' }), {})
  assert.deepEqual(tripPlaceEntry({ place_entry: ['manual'], place_title: '무시' }), {})
  assert.deepEqual(tripPlaceEntry({ place_entry: 'manual', place_title: ['a', 'b'] }), { place_entry: 'manual' })
  assert.equal(tripPlaceEntry({ place_entry: 'manual', place_title: '가'.repeat(201) }).place_title.length, 200)
  assert.deepEqual(tripPlaceEntry({ destination: '4', place_entry: 'manual', place_title: '무시' }), { destination: '4' })
})

test('로그인 뒤 직접 입력 목적을 복원하며 임의 쿼리는 전달하지 않는다', () => {
  assert.deepEqual(tripLoginTarget({ path: '/trips', query: {
    place_entry: 'manual', place_title: '합성 장소', redirect: 'https://example.org', user: '5', phase: 'before',
  } }), { name: 'login', query: { next: '/trips', place_entry: 'manual', place_title: '합성 장소', phase: 'before' } })
})
