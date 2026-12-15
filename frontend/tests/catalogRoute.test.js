import test from 'node:test'
import assert from 'node:assert/strict'
import { catalogQuery, catalogReturn } from '../src/api/catalogRoute.js'

test('검색어, 도시, 유형과 페이지를 상세에서 목록으로 복원한다', () => {
  const query = { country_code: 'KR', city_id: '11', category: 'CULTURE', search: '박물관', page: '2' }
  assert.deepEqual(catalogQuery('/destinations', { ...query, search: ' 박물관 ' }), query)
})

test('전체 국가와 기본 국가를 구분하고 전체 국가에서는 이전 도시를 제외한다', () => {
  assert.deepEqual(catalogQuery('/destinations', { country_code: '', city_id: '8' }), { country_code: '' })
  assert.deepEqual(catalogQuery('/destinations', {}), {})
})

test('추천 화면으로 로그인 복귀할 때 허용한 검색 조건만 사용한다', () => {
  const request = { next: '/recommendations', country_code: 'JP', search: '도쿄', page: '2', user: '1' }
  assert.deepEqual(catalogReturn(request), {
    path: '/recommendations', query: { country_code: 'JP', search: '도쿄' },
  })
})

test('찜은 페이지 외의 검색 조건을 전달하지 않는다', () => {
  assert.deepEqual(catalogReturn({ next: '/favorites', page: '2', country_code: 'JP' }),
    { path: '/favorites', query: { page: '2' } })
})

test('잘못된 목록 필터와 중복 쿼리를 제거하고 검색어 길이를 제한한다', () => {
  assert.deepEqual(catalogQuery('/destinations', {
    category: 'INVALID', city_id: '-1', country_code: '../', search: ['a', 'b'], page: '0',
  }), {})
  assert.equal(catalogQuery('/destinations', { search: '가'.repeat(201) }).search.length, 200)
})

test('로그인 복귀는 지정한 내부 경로에서만 가능하다', () => {
  assert.deepEqual(catalogReturn({ next: '/destinations/12' }), { path: '/destinations/12', query: {} })
  for (const next of ['//example.org', '/destinations/../other', '/favorites#test',
    'https://example.org', ['/favorites'], '/destinations/12?redirect=/', null]) {
    assert.equal(catalogReturn({ next }), null)
  }
})
