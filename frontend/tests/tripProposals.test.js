import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from '../src/api/client.js'
import { approveTripProposal, canApproveProposal, cancelTripProposal, effectiveProposalStatus } from '../src/api/tripProposals.js'

const expires = '2026-12-16T04:30:00Z'
const beforeExpiry = Date.parse(expires) - 1
const proposal = {
  status: 'VALIDATED', expires_at: expires, base_plan_version: 9,
  candidates: [{ key: '1', selectable: true }, { key: '2', selectable: false }],
}

test('승인 가능한 후보라도 조회한 버전과 현재 여행 버전이 같아야 한다', () => {
  assert.equal(canApproveProposal(proposal, 9, '1', beforeExpiry), true)
  assert.equal(canApproveProposal(proposal, 10, '1', beforeExpiry), false)
  assert.equal(canApproveProposal(proposal, 9, '2', beforeExpiry), false)
  assert.equal(canApproveProposal(proposal, 9, '', beforeExpiry), false)
})

test('만료 시각부터 반영을 막고 이미 승인된 상태는 유지한다', () => {
  const now = Date.parse(expires)
  assert.equal(effectiveProposalStatus(proposal, now), 'EXPIRED')
  assert.equal(effectiveProposalStatus({ ...proposal, status: 'REJECTED' }, now), 'EXPIRED')
  assert.equal(canApproveProposal(proposal, 9, '1', now), false)
  assert.equal(effectiveProposalStatus({ ...proposal, status: 'APPROVED' }, now), 'APPROVED')
})

test('승인과 취소는 CSRF를 초기화하고 계약에 맞는 필드만 보낸다', async (context) => {
  const adapter = api.defaults.adapter
  context.after(() => { api.defaults.adapter = adapter })
  const requests = []
  api.defaults.adapter = async (config) => {
    requests.push([config.method, config.url, config.data && JSON.parse(config.data)])
    return { config, status: 200, data: {} }
  }
  await approveTripProposal(7, 12, 9, '1')
  await cancelTripProposal(7, 13)
  assert.deepEqual(requests, [
    ['get', 'auth/csrf/', undefined],
    ['post', 'trips/7/ai-proposals/12/approval/', { selected_key: '1', expected_plan_version: 9 }],
    ['get', 'auth/csrf/', undefined],
    ['post', 'trips/7/ai-proposals/13/cancellation/', {}],
  ])
})
