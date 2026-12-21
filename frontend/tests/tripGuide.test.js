import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from '../src/api/client.js'
import { tripLoginTarget, tripPhaseQuery } from '../src/api/trips.js'
import { localTripDate, tripDay, suggestedPhase, phaseFromQuery, saveGuide, proposeGuide, recommendGuide, searchGuidePlaces, getGuidePlaces, registerExternalPlace, getExternalPlace } from '../src/api/tripGuide.js'

const trip = { start_date: '2026-12-30', duration_days: 2, status: 'PLANNED', cities: [{ timezone: 'Asia/Tokyo' }] }
test('전용 페이지 로그인 복귀는 허용된 여행 단계만 유지한다', () => {
  assert.deepEqual(tripLoginTarget({ path: '/trips/4/manage', query: { phase: 'during', destination: '5' } }), {
    name: 'login', query: { next: '/trips/4/manage', phase: 'during', destination: '5' },
  })
  assert.deepEqual(tripPhaseQuery('//example.com'), {})
  assert.deepEqual(tripPhaseQuery(['before', 'after']), {})
})
test('여행지 현지 날짜로 기본 화면을 고르고 실제 상태를 변경하지 않는다', () => {
  const now = new Date('2026-12-29T16:00:00Z')
  assert.equal(localTripDate(trip, now), '2026-12-30')
  assert.equal(tripDay(trip, now), 1)
  assert.equal(suggestedPhase(trip, now), 'during')
  assert.equal(suggestedPhase(trip, new Date('2026-12-28T00:00:00Z')), 'before')
  assert.equal(suggestedPhase(trip, new Date('2027-01-01T00:00:00Z')), 'after')
  assert.equal(trip.status, 'PLANNED')
  assert.equal(suggestedPhase({ ...trip, status: 'DRAFT' }, now), 'before')
  assert.equal(suggestedPhase({ ...trip, status: 'COMPLETED' }, now), 'after')
  assert.equal(suggestedPhase({ ...trip, start_date: null }, now), 'before')
  assert.equal(phaseFromQuery('after'), 'after')
  assert.equal(phaseFromQuery('__proto__'), null)
})

test('단계별 추천과 DB 우선 검색 응답의 출처를 유지하고 최신 답변 버전을 보낸다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const calls = []
  api.defaults.adapter = async config => {
    calls.push({ method: config.method, url: config.url, data: config.data && JSON.parse(config.data), params: config.params })
    const data = config.url.endsWith('recommendations/') ? { kind: 'places', places: [{ id: 5, name: '합성 장소' }] }
      : config.url.endsWith('place-search/') ? { source: 'GOOGLE_PLACES', results: [{ name: '합성 조회 결과', source: 'GOOGLE_PLACES', selectable: true, google_place_id: 'synthetic-id' }] }
      : { results: [] }
    return { config, status: 200, data }
  }
  const recommendation = await recommendGuide(4, 7, '쉬고 싶어요')
  assert.equal(recommendation.kind, 'places')
  assert.equal(recommendation.places[0].id, 5)
  const search = await searchGuidePlaces(4, 8, '합성 후보', 2)
  assert.equal(search.results[0].source, 'GOOGLE_PLACES')
  assert.equal(search.results[0].selectable, true)
  await getGuidePlaces(4, 'CULTURE', undefined, '합성')
  assert.deepEqual(calls.filter(row => row.method === 'post').map(({ url, data }) => [url, data]), [
    ['trips/4/guide/recommendations/', { expected_revision: 7, note: '쉬고 싶어요' }],
    ['trips/4/guide/place-search/', { expected_revision: 8, query: '합성 후보', city_id: 2 }],
  ])
  assert.deepEqual(calls.at(-1).params, { category: 'CULTURE', q: '합성' })
})

test('외부 일정 등록은 Place ID·일정 조건만 전송하고 상세 재조회는 읽기만 수행한다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const calls = []
  api.defaults.adapter = async config => {
    calls.push([config.method, config.url, config.data && JSON.parse(config.data)])
    return { config, status: 200, data: { id: 9, google_place_id: 'synthetic-id' } }
  }
  await registerExternalPlace(4, 7, { google_place_id: 'synthetic-id', city_id: 2, day_index: 1,
    local_start_time: null, local_end_time: null, confirm_location: true,
    name: '복제하지 않는 외부 장소명', address: '복제하지 않는 주소', coordinate: { latitude: 1, longitude: 2 },
    provider: 'KAKAO_LOCAL', private_note: '외부 응답을 복사하지 않음', place_preview: {} })
  await getExternalPlace(4, 9)
  assert.deepEqual(calls, [
    ['get', 'auth/csrf/', undefined],
    ['post', 'trips/4/external-place-itineraries/', { google_place_id: 'synthetic-id', city_id: 2, day_index: 1,
      local_start_time: null, local_end_time: null, confirm_location: true, expected_plan_version: 7 }],
    ['get', 'trips/4/itineraries/9/external-place/', undefined],
  ])
})

test('답변 저장과 초안 요청에 독립 버전과 CSRF를 보내고 읽기 전용 필드는 제외한다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const calls = []
  api.defaults.adapter = async config => {
    calls.push([config.method, config.url, config.data && JSON.parse(config.data)])
    return { config, status: 200, data: {} }
  }
  await saveGuide(4, { revision: 3, purpose: 'GENERATE', step: 2, answers: {}, skipped_steps: [1], paused: false, finished: false,
    last_proposal_id: 99, user_id: 123 })
  await proposeGuide(4, 4, 8, 30)
  assert.deepEqual(calls, [
    ['get', 'auth/csrf/', undefined],
    ['patch', 'trips/4/guide/', { expected_revision: 3, purpose: 'GENERATE', step: 2, answers: {}, skipped_steps: [1], paused: false, finished: false }],
    ['get', 'auth/csrf/', undefined],
    ['post', 'trips/4/guide/proposals/', { expected_revision: 4, delay_minutes: 30, expected_plan_version: 8 }],
  ])
})
