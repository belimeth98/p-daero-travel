import assert from 'node:assert/strict'
import test from 'node:test'
import { airportOptions, flightSearchUrl, overseasCities } from '../src/api/flightSearch.js'

test('해외 방문 도시만 방문 순서로 고른다', () => {
  const trip = { cities: [
    { name_ko: '오사카', country_code: 'JP', visit_order: 2 },
    { name_ko: '부산광역시', country_code: 'KR', visit_order: 3 },
    { name_ko: '도쿄', country_code: 'JP', visit_order: 1 },
  ] }
  assert.deepEqual(overseasCities(trip).map(city => city.name_ko), ['도쿄', '오사카'])
})

test('도시의 공항을 안내하고 모르는 도시는 이름으로 검색한다', () => {
  assert.deepEqual(airportOptions([{ name_ko: '도쿄' }]).map(([code]) => code), ['NRT', 'HND'])
  assert.deepEqual(airportOptions([{ name_ko: '삿포로' }]), [['삿포로 공항', '삿포로']])
})

test('편도와 왕복 검색 주소를 만든다', () => {
  const query = url => new URL(url).searchParams.get('q')
  assert.equal(query(flightSearchUrl('ICN', 'NRT', '2027-01-05')), 'Flights from ICN to NRT on 2027-01-05 one way')
  assert.equal(query(flightSearchUrl('ICN', 'NRT', '2027-01-05', '2027-01-08')),
    'Flights from ICN to NRT on 2027-01-05 through 2027-01-08')
  assert.equal(query(flightSearchUrl('ICN', 'NRT', null)), 'Flights from ICN to NRT')
  assert.equal(flightSearchUrl('ICN', '', '2027-01-05'), '')
})
