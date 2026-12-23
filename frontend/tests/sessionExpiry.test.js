import assert from 'node:assert/strict'
import test from 'node:test'
import { watchSessionExpiry } from '../src/api/sessionExpiry.js'

function setup(path) {
  const handlers = {}
  const client = { interceptors: {
    request: { use: (fn) => { handlers.request = fn } },
    response: { use: (_, fn) => { handlers.error = fn } },
  } }
  const auth = { account: { id: 1 } }
  const moves = []
  watchSessionExpiry(client, auth, { currentRoute: { value: { path, query: {} } }, replace: (to) => moves.push(to) })
  return { handlers, auth, moves }
}

const reject = (handlers, config, status) => assert.rejects(handlers.error({ config, response: { status } }))

test('로그인한 요청이 401이면 계정을 비우고 보호 화면에서 로그인으로 보낸다', async () => {
  const { handlers, auth, moves } = setup('/trips/5')
  await reject(handlers, handlers.request({}), 401)
  assert.equal(auth.account, null)
  assert.deepEqual(moves, [{ name: 'login', query: { next: '/trips/5', session_check: 'expired' } }])
})

test('공개 화면에서는 이동하지 않고, 다른 오류와 이전 계정의 늦은 응답은 무시한다', async () => {
  const open = setup('/community')
  await reject(open.handlers, open.handlers.request({}), 401)
  assert.equal(open.auth.account, null)
  assert.deepEqual(open.moves, [])

  const other = setup('/trips')
  const stale = other.handlers.request({})
  await reject(other.handlers, other.handlers.request({}), 403)
  other.auth.account = { id: 2 }
  await reject(other.handlers, stale, 401)
  assert.deepEqual(other.auth.account, { id: 2 })
  assert.deepEqual(other.moves, [])
})
