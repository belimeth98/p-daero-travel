import assert from 'node:assert/strict'
import test from 'node:test'
import { splitMentions } from '../src/api/placeMentions.js'

test('표시한 장소만 장소 조각으로 나눈다', () => {
  assert.deepEqual(splitMentions('[[합성성]]과 산책로를 추천해요.'), [
    { value: '합성성', place: true },
    { value: '과 산책로를 추천해요.', place: false },
  ])
  assert.deepEqual(splitMentions('표시 없는 [문장]'), [{ value: '표시 없는 [문장]', place: false }])
})
