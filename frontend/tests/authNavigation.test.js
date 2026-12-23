import assert from 'node:assert/strict'
import test from 'node:test'
import { privateLoginReturn, privateLoginTarget, requireAccount, requiresAccount } from '../src/api/authNavigation.js'

test('내 여행·마이페이지의 하위 화면과 별칭·찜·취향 분석을 보호한다', () => {
  for (const path of ['/trips', '/trips/new', '/trips/5', '/trips/5/visits', '/trips/5/share',
    '/mypage', '/mypage/security', '/mypage/travel-settings', '/profile', '/favorites', '/travel-analysis']) {
    assert.equal(requiresAccount({ path }), true, path)
  }
  for (const path of ['/', '/login', '/signup', '/destinations', '/destinations/5', '/users/5', '/community']) {
    assert.equal(requiresAccount({ path }), false, path)
  }
})

test('세션 복원이 끝나기 전에는 보호 화면을 열지 않고 로그인 상태를 기다린다', async () => {
  let finish
  const auth = { account: null, restoreSession: () => new Promise(resolve => {
    finish = () => { auth.account = { id: 1 }; resolve() }
  }) }
  const result = requireAccount({ path: '/trips/5', query: {} }, auth)
  finish()
  assert.equal(await result, true)
})

test('비회원은 로그인으로 보내고 여행 단계와 관광지 연결 조건만 보존한다', async () => {
  const to = { path: '/trips/5/manage', query: { phase: 'during', destination: '9', user_id: '2', next: '//foreign.example' } }
  const target = await requireAccount(to, { account: null, restoreSession: async () => {} })
  assert.deepEqual(target, { name: 'login', query: { next: '/trips/5/manage', phase: 'during', destination: '9' } })
  assert.deepEqual(privateLoginReturn(target.query), { path: to.path, query: { phase: 'during', destination: '9' } })
})

test('마이페이지 내 활동과 찜 목록의 페이지 조건으로 로그인 후 복귀한다', () => {
  assert.deepEqual(privateLoginTarget({ path: '/mypage', query: { tab: 'followers', page: '2', email: 'excluded' } }),
    { name: 'login', query: { next: '/mypage', tab: 'followers', page: '2' } })
  assert.deepEqual(privateLoginTarget({ path: '/favorites', query: { page: '3', user_id: '2' } }),
    { name: 'login', query: { next: '/favorites', page: '3' } })
  for (const path of ['/trips/5/expenses', '/trips/5/checklist', '/trips/5/share', '/mypage/security', '/profile']) {
    assert.equal(privateLoginReturn({ next: path }).path, path)
  }
})

test('외부 URL·미지원 경로와 잘못된 복귀 조건은 허용하지 않는다', () => {
  for (const next of ['https://foreign.example', '//foreign.example', '/trips/5/../../admin', '/admin', ['/mypage']]) {
    assert.equal(privateLoginReturn({ next }), null)
  }
  assert.deepEqual(privateLoginReturn({ next: '/mypage', tab: 'secrets', page: '-1' }), { path: '/mypage', query: {} })
})

test('공개 화면과 복원된 로그인 상태에는 추가 인증 요청을 보내지 않는다', async () => {
  let calls = 0
  const restoreSession = async () => { calls++ }
  assert.equal(await requireAccount({ path: '/' }, { account: null, restoreSession }), true)
  assert.equal(await requireAccount({ path: '/trips' }, { account: { id: 1 }, restoreSession }), true)
  assert.equal(calls, 0)
})

test('로그인한 회원은 가입 화면 대신 홈으로 보낸다', async () => {
  assert.deepEqual(await requireAccount({ path: '/signup' }, { account: { id: 1 } }), { name: 'home' })
  assert.equal(await requireAccount({ path: '/signup' }, { account: null, restoreSession: async () => {} }), true)
  assert.equal(await requireAccount({ path: '/signup' }, {
    account: null, restoreSession: async () => { throw new Error('Network error') },
  }), true)
})

test('세션 확인 실패 시 보호 화면 진입을 막고 로그인 화면에서 실패를 알린다', async () => {
  const result = await requireAccount({ path: '/mypage/security', query: {} }, {
    account: null, restoreSession: async () => { throw new Error('Network error') },
  })
  assert.deepEqual(result, { name: 'login', query: { next: '/mypage/security', session_check: 'failed' } })
})
