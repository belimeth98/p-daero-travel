import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { illustrationKey } from '../src/api/illustration.js'

const kr = (name, category_code = 'ATTRACTION') => ({ name, category_code, country_code: 'KR' })

test('이름으로 장소 성격을 고른다', () => {
  const cases = { '합성 박물관': 'museum', '합성 둘레길': 'trail', '합성사': 'temple', '합성궁': 'palace',
    '합성 전망대': 'tower', '합성공원': 'forest', '합성해수욕장': 'sea', '합성계곡': 'lake',
    '합성산': 'mountain', '합성 벽화마을': 'village' }
  for (const [name, key] of Object.entries(cases)) {
    assert.equal(illustrationKey(kr(name)), `theme-${key}`, name)
    assert.ok(existsSync(new URL(`../src/assets/illustrations/theme-${key}.svg`, import.meta.url)), key)
  }
})

test('지명 끝 글자를 성격으로 착각하지 않는다', () => {
  for (const name of ['합성월드 부산', '강릉 합성', '합성센터 포항', '합성 열사']) {
    assert.equal(illustrationKey(kr(name)), 'theme-village', name)
  }
})

test('규칙에 없으면 유형이나 나라 그림을 쓰고 음식점은 식당·카페 그림을 쓴다', () => {
  assert.equal(illustrationKey(kr('합성')), 'theme-village')
  assert.equal(illustrationKey(kr('합성', 'CULTURE')), 'theme-museum')
  assert.equal(illustrationKey(kr('합성', 'LEISURE')), 'theme-trail')
  assert.equal(illustrationKey(kr('합성공원', 'FOOD')), 'theme-restaurant')
  assert.equal(illustrationKey(kr('합성 커피', 'FOOD')), 'theme-cafe')
  for (const key of ['restaurant', 'cafe']) {
    assert.ok(existsSync(new URL(`../src/assets/illustrations/theme-${key}.svg`, import.meta.url)), key)
  }
  assert.equal(illustrationKey({ name: '합성', category_code: 'ATTRACTION', country_code: 'JP' }), 'JP')
  assert.equal(illustrationKey({ name: '합성 타워', category_code: 'FOOD', country_code: 'JP' }), 'theme-restaurant')
})
