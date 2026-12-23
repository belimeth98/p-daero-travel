import assert from 'node:assert/strict'
import test from 'node:test'
import { flightEnds, flightPrefill, parseBooking } from '../src/api/flightBooking.js'
import { flightArrival } from '../src/api/trips.js'

const trip = { start_date: '2027-01-05', duration_days: 4, departure_city_id: 15,
  cities: [{ id: 9, city_id: 187, name_ko: '교토', country_code: 'JP', visit_order: 1 }] }

test('한 줄짜리 왕복 예약에서 두 구간을 읽는다', () => {
  const legs = parseBooking('KE723 2027-01-05 ICN 09:00 → KIX 10:50\nKE 724 2027-01-08 KIX 12:00 → ICN 14:05', trip)
  assert.deepEqual(legs.map(leg => [leg.flightNumber, leg.from, leg.to, leg.date, leg.startTime, leg.endTime]), [
    ['KE723', 'ICN', 'KIX', '2027-01-05', '09:00', '10:50'],
    ['KE724', 'KIX', 'ICN', '2027-01-08', '12:00', '14:05'],
  ])
})

test('여러 줄의 한글 확인서를 읽고 예약일·탑승 시각은 건너뛴다', () => {
  const legs = parseBooking(`예약일 2026년 11월 2일 14:30
아시아나 OZ112
1월 5일 (화)
탑승 시작 08:30
출발 인천(ICN) 오전 9:05
도착 오사카 간사이(KIX) 오후 12:50`, trip)
  assert.equal(legs.length, 1)
  assert.deepEqual(legs[0], { from: 'ICN', to: 'KIX', date: '2027-01-05', endDate: '2027-01-05',
    startTime: '09:05', endTime: '12:50', flightNumber: 'OZ112' })
})

test('공항 코드가 없으면 한글 공항 이름을 쓰고 한국을 지나지 않는 구간은 뺀다', () => {
  assert.deepEqual(parseBooking('05JAN27 김포 08:00 하네다 10:10', trip).map(leg => [leg.from, leg.to]), [['GMP', 'HND']])
  assert.deepEqual(parseBooking('JL123 2027-01-06 NRT 09:00 TPE 12:00', trip), [])
  assert.deepEqual(parseBooking('안녕하세요', trip), [])
})

test('+1 표시가 있으면 다음 날 도착으로 읽는다', () => {
  const [leg] = parseBooking('KE82 2027-01-07 JFK 13:00 → ICN 17:20 (+1)', trip)
  assert.deepEqual([leg.date, leg.endDate, leg.endTime], ['2027-01-07', '2027-01-08', '17:20'])
})

test('공항 선택 목록은 한국 공항과 여행 도시의 공항이다', () => {
  const ends = flightEnds(trip)
  assert.equal(ends.korean[0].code, 'ICN')
  assert.deepEqual(ends.overseas.map(({ code, label, tripCityId, cityId }) => [code, label, tripCityId, cityId]), [
    ['KIX', '교토 · 오사카 간사이 (KIX)', 9, 187], ['ITM', '교토 · 오사카 이타미 (ITM)', 9, 187],
  ])
})

test('방향에 따라 입력창의 도시와 일차를 정한다', () => {
  const out = flightPrefill(trip, { from: 'ICN', to: 'KIX', date: '2027-01-05', startTime: '09:00', endTime: '10:50', flightNumber: 'KE723' })
  assert.deepEqual([out.visit, out.arrivalCityId, out.dayIndex, out.endDayIndex], ['departure', 187, 1, 1])
  const back = flightPrefill(trip, { from: 'KIX', to: 'ICN', date: '2027-01-08' })
  assert.deepEqual([back.visit, back.arrivalCityId, back.dayIndex], [9, 15, 4])
  assert.equal(flightPrefill(trip, { from: 'KIX', to: 'ICN', date: '2027-03-01' }).dayIndex, 4)
})

test('항공 일정에는 도착 시각을 함께 적고 날이 바뀌면 일차를 붙인다', () => {
  const flight = { kind: 'FLIGHT', day_index: 1, end_day_index: 1, local_end_time: '14:00:00' }
  assert.equal(flightArrival(flight), '도착 14:00')
  assert.equal(flightArrival({ ...flight, end_day_index: 2 }), '도착 2일차 14:00')
  assert.equal(flightArrival({ ...flight, local_end_time: null }), '도착 시각 미입력')
  assert.equal(flightArrival({ kind: 'VISIT', local_end_time: '14:00:00' }), '')
})
