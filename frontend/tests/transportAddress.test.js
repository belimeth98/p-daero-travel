import assert from 'node:assert/strict'
import test from 'node:test'
import { editAddress, isAddressSelected, selectAddress } from '../src/api/transportAddress.js'
import { buildTransportQuery } from '../src/api/transport.js'

const first = { name: '출발 건물', address: '서울 중구 테스트로 1', coordinate: { latitude: 37.5, longitude: 127 } }
const second = { name: '도착 건물', address: '서울 중구 테스트로 2', coordinate: { latitude: 37.51, longitude: 127.01 } }
const draft = () => ({ kind: 'road', roadModes: ['WALK', 'TRANSIT'], origin: selectAddress({}, first),
  destination: selectAddress({}, second), party: 2, budget: '', departure: '', arrival: '', hardLimit: false })

test('선택한 주소의 좌표와 이름을 기존 교통 요청에 전달한다', () => {
  const value = buildTransportQuery(draft())
  assert.equal(value.origin.name, first.name)
  assert.equal(value.origin.address, first.address)
  assert.deepEqual(value.origin.coordinate, first.coordinate)
  assert.deepEqual(value.destination.coordinate, second.coordinate)
  assert.deepEqual(value.allowed_modes, ['WALK', 'TRANSIT'])
  assert.equal(value.party_size, 2)
  assert.equal(value.origin.country_code, 'KR')
})

test('주소를 수정하면 이전 좌표를 지우고 결과를 다시 선택해야 한다', () => {
  const data = draft()
  data.origin = editAddress(data.origin, '다른 주소')
  assert.equal(isAddressSelected(data.origin), false)
  assert.equal(data.origin.latitude, '')
  assert.equal(data.origin.longitude, '')
  assert.throws(() => buildTransportQuery(data), /출발지 주소를 검색하고 결과에서 선택/)
  data.origin = selectAddress(data.origin, first)
  assert.equal(isAddressSelected(data.origin), true)
})

test('선택하지 않은 검색어와 잘못된 위치 및 같은 출도착지는 거부한다', () => {
  assert.throws(() => selectAddress({}, { ...first, coordinate: { latitude: NaN, longitude: 127 } }))
  const data = draft()
  data.origin.searchText = '결과 선택 후 입력한 다른 주소'
  assert.throws(() => buildTransportQuery(data), /주소를 검색하고 결과에서 선택/)
  data.origin = data.destination
  assert.throws(() => buildTransportQuery(data), /서로 다르게/)
})

test('기존 시간표 역 코드 방식과 내부 좌표 요청도 유지한다', () => {
  const data = { ...draft(), kind: 'timetable', timetableMode: 'RAIL', departure: '2027-01-05T09:00',
    origin: { name: '출발역', externalId: 'NATTEST1' }, destination: { name: '도착역', externalId: 'NATTEST2' } }
  assert.equal(buildTransportQuery(data).origin.provider, 'TAGO')
})

test('지금 출발은 입력한 시각 대신 조회 순간의 한국 시각을 보낸다', () => {
  const place = (name, latitude) => ({ name, latitude, longitude: 127, externalId: '' })
  const draft = { kind: 'road', roadModes: ['WALK'], origin: place('가', 37), destination: place('나', 36),
    departure: '', departNow: true, party: 1, budget: '', hardLimit: false }
  const now = new Date('2026-12-22T15:30:45Z')
  assert.equal(buildTransportQuery(draft, now).departure_at, '2026-12-23T00:30+09:00')
  assert.equal(buildTransportQuery({ ...draft, departNow: false }, now).departure_at, null)
})
