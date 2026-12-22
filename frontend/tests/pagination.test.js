import assert from 'node:assert/strict'
import test from 'node:test'
import { clampPage, pageNumbers } from '../src/api/pagination.js'

test('페이지 번호는 처음·끝과 현재 주변만 보여주고 나머지는 생략한다', () => {
  assert.deepEqual(pageNumbers(1, 1), [1])
  assert.deepEqual(pageNumbers(1, 187), [1, 2, 3, 0, 187])
  assert.deepEqual(pageNumbers(5, 187), [1, 0, 3, 4, 5, 6, 7, 0, 187])
  assert.deepEqual(pageNumbers(187, 187), [1, 0, 185, 186, 187])
})

test('직접 입력한 페이지는 범위 안의 정수로 맞춘다', () => {
  assert.equal(clampPage('50', 187), 50)
  assert.equal(clampPage(999, 187), 187)
  assert.equal(clampPage('0', 187), 1)
  assert.equal(clampPage('', 187), null)
  assert.equal(clampPage('abc', 187), null)
})
