import test from 'node:test'
import assert from 'node:assert/strict'
import { planMetrics } from '../src/api/analysis.js'

const metric = (subtotal, known_count, unknown_count) => ({ subtotal, known_count, unknown_count })

test('미확인과 실제 0, 부분 합계를 구분한다', () => {
  const [distance, travel, stay] = planMetrics({
    distance_m: metric(null, 0, 2), duration_sec: metric(0, 1, 1), stay_sec: metric(3601, 2, 0),
  })
  assert.equal(distance.value, '미확인')
  assert.equal(distance.partial, false)
  assert.equal(travel.value, '0분')
  assert.equal(travel.partial, true)
  assert.equal(stay.value, '1시간 1초')
  assert.equal(stay.detail, '2/2 일정 확인')
})

test('1분 미만과 1km 미만도 보존한다', () => {
  const [distance, travel, stay] = planMetrics({
    distance_m: metric(9, 1, 0), duration_sec: metric(25, 1, 0), stay_sec: metric(null, 0, 0),
  })
  assert.equal(distance.value, '9 m')
  assert.equal(travel.value, '25초')
  assert.equal(stay.detail, '일정 없음')
})
