import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from '../src/api/client.js'
import {
  buildEdits, createDraft, draftRows, googlePlaceLink, placeCheckNotes, placeResolutionIssues,
  retimeRow, scheduleView,
} from '../src/api/tripConsult.js'

test('해외 초안과 저장 일정은 같은 Place ID를 유지하고 시간 수정 요청에 ID를 싣지 않는다', () => {
  const candidate = { changes: [{ action: 'ADD', manual_place: {
    name: '상담에서 말한 장소', city_id: 7, google_place_id: 'synthetic-place-id',
  }, day_index: 1, sort_order: 1, start: '10:00', end: '11:00' }] }
  const rows = draftRows([], candidate)
  assert.equal(rows[0].googlePlaceId, 'synthetic-place-id')
  assert.equal(rows[0].unverified, false)
  assert.equal(scheduleView([], candidate)[0].rows[0].googlePlaceId, 'synthetic-place-id')
  const changed = retimeRow(rows, rows[0].key, { start: '12:00', end: '13:00' }).rows
  assert.equal(JSON.stringify(buildEdits(changed)).includes('synthetic-place-id'), false)
  const saved = scheduleView([{ id: 5, google_place_id: 'synthetic-place-id', title: '상담에서 말한 장소',
    day_index: 1, sort_order: 1, status: 'PLANNED' }], null)
  assert.equal(saved[0].rows[0].googlePlaceId, 'synthetic-place-id')
})

test('지도 링크는 허용한 Google 주소와 안전하게 인코딩한 이름·ID만 사용한다', () => {
  const url = new URL(googlePlaceLink('도쿄 합성 & 타워', 'synthetic-place-id'))
  assert.equal(url.origin, 'https://www.google.com')
  assert.equal(url.searchParams.get('query'), '도쿄 합성 & 타워')
  assert.equal(url.searchParams.get('query_place_id'), 'synthetic-place-id')
  for (const id of [null, '../bad', 'javascript:bad', 'a'.repeat(256)]) assert.equal(googlePlaceLink('장소', id), '')
})

test('장소 확인 실패만 재검색·추천 제외 대상으로 노출한다', () => {
  const checks = [{ query: '상담 장소', status: 'not_found', origin: 'recommendation' }]
  const error = { response: { data: { error: { code: 'PLACE_RESOLUTION_FAILED', fields: { place_checks: checks } } } } }
  assert.deepEqual(placeResolutionIssues(error), checks)
  assert.deepEqual(placeResolutionIssues({}), [])
  assert.deepEqual(placeResolutionIssues({ response: { data: { error: { code: 'UPSTREAM_ERROR', fields: { place_checks: checks } } } } }), [])
  assert.match(placeCheckNotes([{ query: '상담 장소', status: 'added', provider: 'GOOGLE_PLACES' }])[0], /Google Maps/)
  assert.match(placeCheckNotes([{ query: '상담 장소', status: 'copied' }])[0], /이름 그대로 초안/)
  assert.match(placeCheckNotes([{ query: '상담 장소', status: 'copied' }])[0], /미확인/)
  assert.match(placeCheckNotes([{ query: '상담 장소', status: 'copied', city_provisional: true, city_name: '시드니' }])[0], /시드니\(임시\)/)
})

test('사용자가 제외한 상담 추천만 초안 요청에 명시적으로 보낸다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const calls = []
  api.defaults.adapter = async config => {
    calls.push(config)
    return { config, status: 200, data: {} }
  }
  await createDraft(5, 3, 8, 'GENERATE', ['상담 장소'])
  const write = calls.find(call => call.url.endsWith('/draft/'))
  assert.deepEqual(JSON.parse(write.data), {
    expected_plan_version: 8, expected_revision: 3, purpose: 'GENERATE', skip_recommended_places: ['상담 장소'],
  })
})

test('장소 확인 요청은 원래 상담 이름과 도시·Place ID만 보내고 Google 미리보기는 보내지 않는다', async context => {
  const original = api.defaults.adapter
  context.after(() => { api.defaults.adapter = original })
  const calls = []
  api.defaults.adapter = async config => { calls.push(config); return { config, status: 200, data: {} } }
  const confirmed = [{ query: '상담에서 말한 이름', city_id: 7, google_place_id: 'synthetic-id' }]
  await createDraft(5, 3, 8, 'GENERATE', [], confirmed)
  const write = calls.find(call => call.url.endsWith('/draft/'))
  assert.deepEqual(JSON.parse(write.data).confirmed_places, confirmed)
  assert.equal(write.data.includes('preview'), false)
  assert.equal(write.data.includes('address'), false)
})
