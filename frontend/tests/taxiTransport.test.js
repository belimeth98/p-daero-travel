import assert from 'node:assert/strict'
import test from 'node:test'
import { buildTransportQuery, transportCost, transportMode, travelModes } from '../src/api/transport.js'
import { selectAddress } from '../src/api/transportAddress.js'

function draft() {
  return { kind: 'road', roadModes: ['TAXI', 'WALK', 'TRANSIT'],
    origin: selectAddress({}, { name: '출발지', address: '서울 테스트로 1', coordinate: { latitude: 37.5, longitude: 127 } }),
    destination: selectAddress({}, { name: '도착지', address: '서울 테스트로 2', coordinate: { latitude: 37.51, longitude: 127.01 } }),
    departure: '2027-01-05T09:00', party: 2, budget: '', hardLimit: false }
}

test('택시 조회에 유가와 도착 마감을 보내지 않고 기존 주소를 사용한다', () => {
  const data = { ...draft(), arrival: '2020-01-01T00:00', fuel: { type: 'DIESEL', efficiency: '0', unitPrice: '9999' } }
  const query = buildTransportQuery(data)
  assert.deepEqual(query.allowed_modes, ['TAXI', 'WALK', 'TRANSIT'])
  assert.equal(query.origin.address, '서울 테스트로 1')
  for (const key of ['arrival_deadline', 'fuel_type', 'efficiency_km_per_l', 'manual_fuel_price']) {
    assert.equal(Object.hasOwn(query, key), false)
  }
})

test('택시 비용은 1대 기준 예상 금액이며 미확인과 0원을 구분한다', () => {
  assert.equal(travelModes.TAXI, '택시')
  assert.equal(transportMode({ mode: 'TAXI' }), '택시')
  assert.match(transportCost({ amount: '8000', currency_code: 'KRW', cost_basis: 'GROUP', price_kind: 'ESTIMATE' }, 'TAXI'), /1대 기준.*예상/)
  assert.equal(transportCost({ amount: null, currency_code: 'KRW' }, 'TAXI'), '미확인')
  assert.match(transportCost({ amount: '0', currency_code: 'KRW', cost_basis: 'GROUP' }, 'TAXI'), /0/)
})
