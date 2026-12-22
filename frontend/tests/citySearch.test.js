import assert from 'node:assert/strict'
import test from 'node:test'
import { matchingCities } from '../src/api/citySearch.js'

const cities = [
  { id: 1, name_ko: '경기도 안산시', name_local: 'Ansan', admin_area: '경기도' },
  { id: 2, name_ko: '경기도 안성시', name_local: 'Anseong', admin_area: '경기도' },
  { id: 3, name_ko: '서울특별시', name_local: 'Seoul', admin_area: '' },
  { id: 4, name_ko: '오사카', name_local: '大阪市', admin_area: '大阪府' },
]

test('도시 약칭·행정구역·공백 유무로 찾고 원래 ID와 전체 이름을 유지한다', () => {
  for (const query of ['안산', '경기 안산', '경기도안산', '경기도 안산시']) {
    assert.deepEqual(matchingCities(cities, query), [cities[0]])
    assert.equal(matchingCities(cities, query)[0], cities[0])
  }
  assert.deepEqual(matchingCities(cities, '경기'), cities.slice(0, 2))
})

test('영문 대소문자·전각·분해 한글과 현지 도시명을 검색한다', () => {
  for (const query of ['ANSAN', 'Ａｎｓａｎ', '안산'.normalize('NFD')]) assert.deepEqual(matchingCities(cities, query), [cities[0]])
  assert.deepEqual(matchingCities(cities, '大阪'), [cities[3]])
  assert.deepEqual(matchingCities(cities, '  seoul  '), [cities[2]])
})

test('빈 검색은 전체, 없는 도시는 빈 결과이며 원본 목록을 수정하지 않는다', () => {
  const before = structuredClone(cities)
  assert.equal(matchingCities(cities, '  '), cities)
  assert.deepEqual(matchingCities(cities, '없는도시'), [])
  assert.deepEqual(matchingCities([], '서울'), [])
  assert.deepEqual(cities, before)
})
