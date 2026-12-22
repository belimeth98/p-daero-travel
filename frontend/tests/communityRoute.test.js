import test from 'node:test'
import assert from 'node:assert/strict'
import { communityQuery, writeBoard } from '../src/api/communityRoute.js'

test('작성자와 게시판 검색 조건 및 페이지를 유지한다', () => {
  const query = { author_id: '10', page: '2', ordering: 'oldest', board_type: 'REVIEW', search: '바다' }
  assert.deepEqual(communityQuery({ ...query, search: ' 바다 ', unknown: 'a' }), query)
})

test('내 글과 팔로잉은 구분하며 false 문자열을 선택 상태로 쓰지 않는다', () => {
  assert.deepEqual(communityQuery({ mine: 'false', following: 'true' }), { following: 'true' })
  assert.deepEqual(communityQuery({ mine: 'true', following: 'true' }), { mine: 'true' })
  assert.deepEqual(communityQuery({ mine: 'false', following: 'false' }), {})
})

test('코스는 지역과 인기순만 추가로 전달하고 게시판 전용 조건을 제거한다', () => {
  const query = { country_code: 'JP', city_id: '5', ordering: 'popular', mine: 'true', board_type: 'FREE' }
  assert.deepEqual(communityQuery(query, true), { country_code: 'JP', city_id: '5', ordering: 'popular' })
  assert.deepEqual(communityQuery(query), { mine: 'true', board_type: 'FREE' })
})

test('비정상 페이지, 중복 검색어와 임의 이동 경로를 제거한다', () => {
  assert.deepEqual(communityQuery({ page: '-1', author_id: 'a', search: ['a','b'], next: '//example.org' }), {})
})

test('글쓰기는 들어온 게시판만 고정하고 전체 목록에서는 고정하지 않는다', () => {
  assert.equal(writeBoard('REVIEW'), 'REVIEW')
  assert.equal(writeBoard('FREE'), 'FREE')
  for (const value of [undefined, '', 'KNOWHOW', ['FREE']]) assert.equal(writeBoard(value), null)
})
