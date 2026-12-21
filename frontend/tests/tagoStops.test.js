import assert from 'node:assert/strict'
import test from 'node:test'
import { editAddress, selectAddress, selectTimetableStop } from '../src/api/transportAddress.js'
import { buildTransportQuery } from '../src/api/transport.js'

const point = () => selectAddress({}, { name: '선택한 건물', address: '경기 테스트로 1', coordinate: { latitude: 37.3, longitude: 127 } })
const stop = { name: '수원', external_id: 'NAT_TEST1', service_provider: 'TAGO_TRAIN', address: '경기 수원시' }
const draft = (from, to) => ({ kind: 'timetable', timetableMode: 'RAIL', departure: '2027-01-05T09:00',
  origin: from, destination: to, party: 2, budget: '', hardLimit: false })

test('주소에서 자동 선택한 공식 역 코드와 이름으로 시간표를 요청한다', () => {
  const from = selectTimetableStop(point(), stop, 'RAIL')
  const to = selectTimetableStop(point(), { ...stop, name: '대전', external_id: 'NAT_TEST2' }, 'RAIL')
  const query = buildTransportQuery(draft(from, to))
  assert.equal(query.origin.name, '수원')
  assert.equal(query.origin.provider, 'TAGO_TRAIN')
  assert.equal(query.origin.external_id, 'NAT_TEST1')
  assert.equal(from.addressName, '선택한 건물')
  assert.equal(from.address, '경기 테스트로 1')
})

test('주소 수정이나 교통수단 변경 시 이전 코드를 쓰지 않는다', () => {
  const from = selectTimetableStop(point(), stop, 'RAIL')
  const to = selectTimetableStop(point(), { ...stop, external_id: 'NAT_TEST2' }, 'RAIL')
  const edited = editAddress(from, '다른 주소')
  assert.equal(edited.externalId, '')
  assert.equal(edited.tagoProvider, '')
  assert.throws(() => buildTransportQuery(draft(edited, to)))
  assert.throws(() => buildTransportQuery({ ...draft(from, to), timetableMode: 'BUS' }), /주소를 선택/)
})

test('고속·시외버스의 코드를 섞지 않고 잘못된 후보는 선택하지 않는다', () => {
  assert.throws(() => selectTimetableStop(point(), { ...stop, external_id: 'wrong code!' }, 'RAIL'))
  assert.throws(() => selectTimetableStop(point(), stop, 'FLIGHT'))
  const from = selectTimetableStop(point(), { ...stop, service_provider: 'TAGO_EXPRESS_BUS' }, 'BUS')
  const to = selectTimetableStop(point(), { ...stop, external_id: 'SECOND', service_provider: 'TAGO_INTERCITY_BUS' }, 'BUS')
  assert.throws(() => buildTransportQuery({ ...draft(from, to), timetableMode: 'BUS' }), /같은 종류/)
})

test('주소 길찾기로 돌아오면 연결한 역 이름 대신 원래 주소 이름을 쓴다', () => {
  const from = selectTimetableStop(point(), stop, 'RAIL')
  const to = { ...point(), latitude: 37.4 }
  const query = buildTransportQuery({ ...draft(from, to), kind: 'road', roadModes: ['TAXI'] })
  assert.equal(query.origin.name, '선택한 건물')
  assert.deepEqual(query.origin.coordinate, { latitude: 37.3, longitude: 127 })
})
