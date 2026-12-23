import assert from 'node:assert/strict'
import test from 'node:test'
import { planAroundFlights } from '../src/api/flightSchedule.js'

const visit = (id, day, start, end, extra = {}) => ({ id, title: `장소 ${id}`, kind: 'VISIT', status: 'PLANNED',
  day_index: day, local_start_time: `${start}:00`, local_end_time: `${end}:00`, start_timezone: 'Australia/Sydney', ...extra })
const outbound = { id: 90, kind: 'FLIGHT', status: 'PLANNED', day_index: 1, end_day_index: 1,
  start_timezone: 'Asia/Seoul', end_timezone: 'Australia/Sydney', local_start_time: '01:00:00', local_end_time: '14:00:00' }
const inbound = { ...outbound, id: 91, day_index: 3, end_day_index: 3,
  start_timezone: 'Australia/Sydney', end_timezone: 'Asia/Seoul', local_start_time: '15:00:00', local_end_time: '23:00:00' }
const times = (plan) => plan.moves.map(({ id, start, end }) => [id, start, end])

test('도착 전에 잡힌 일정은 도착 뒤로 순서와 간격을 지켜 옮긴다', () => {
  const plan = planAroundFlights([outbound, visit(1, 1, '09:00', '10:00'), visit(2, 1, '11:00', '12:00'), visit(3, 2, '09:00', '10:00')])
  assert.deepEqual(times(plan), [[1, '16:00', '17:00'], [2, '18:00', '19:00']])
  assert.deepEqual(plan.stuck, [])
  assert.deepEqual(plan.moves.map(({ clash }) => clash), [true, true])
  // Landed already but within the spare time: offered, not moved by itself.
  assert.equal(planAroundFlights([outbound, visit(1, 1, '15:00', '16:00')]).moves[0].clash, false)
})

test('도착 뒤에 이미 잡힌 일정은 겹칠 때만 겹치는 만큼 옮긴다', () => {
  // Ready at 16:00.
  const clear = planAroundFlights([outbound, visit(1, 1, '09:00', '10:00'), visit(2, 1, '18:00', '19:00')])
  assert.deepEqual(times(clear), [[1, '16:00', '17:00']])
  const overlapped = planAroundFlights([outbound, visit(1, 1, '09:00', '10:00'), visit(2, 1, '16:30', '17:30')])
  assert.deepEqual(times(overlapped), [[1, '16:00', '17:00'], [2, '17:00', '18:00']])
})

test('귀국편 전에는 공항 이동 시간 앞으로 당긴다', () => {
  const plan = planAroundFlights([inbound, visit(1, 3, '09:00', '10:00'), visit(2, 3, '11:30', '13:00')])
  assert.deepEqual(times(plan), [[2, '10:30', '12:00']])
})

test('고정 일정과 자리가 없는 일정은 옮기지 않고 알려 준다', () => {
  const late = { ...outbound, local_end_time: '21:00:00' }
  const plan = planAroundFlights([late, visit(1, 1, '09:00', '10:00'), visit(2, 1, '11:00', '12:00', { is_fixed: true })])
  assert.deepEqual(plan.moves, [])
  assert.deepEqual(plan.stuck.map(({ id }) => id).sort(), [1, 2])
})

test('항공편이 없거나 시간이 맞으면 아무것도 바꾸지 않는다', () => {
  assert.deepEqual(planAroundFlights([visit(1, 1, '09:00', '10:00')]), { moves: [], stuck: [] })
  assert.deepEqual(planAroundFlights([outbound, visit(1, 1, '17:00', '18:00')]), { moves: [], stuck: [] })
})
