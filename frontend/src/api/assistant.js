import { api, initializeCsrf } from './client.js'
import { allRows, serviceMessage } from './viewHelpers.js'

const sessionsUrl = 'ai/sessions/'
const sessionUrl = (id) => `${sessionsUrl}${id}/`
const messagesUrl = (id) => `${sessionUrl(id)}messages/`

function routeId(value) {
  return typeof value === 'string' && /^[1-9]\d{0,18}$/.test(value) ? value : undefined
}

export function assistantQuery(query) {
  const { session, trip } = query
  return { session: routeId(session), trip: routeId(trip) }
}

export async function listChatSessions(page) {
  const { data } = await api.get(sessionsUrl, { params: { page } })
  return data
}

export async function getChatSession(id, signal) {
  const { data } = await api.get(sessionUrl(id), { signal })
  return data
}

export async function newChatSession(tripId) {
  await initializeCsrf()
  const { data } = await api.post(sessionsUrl, tripId ? { trip_id: tripId } : {})
  return data
}

export async function renameChatSession(id, title) {
  await initializeCsrf()
  const { data } = await api.patch(sessionUrl(id), { title })
  return data
}

export function getChatMessages(id, signal) {
  return allRows(messagesUrl(id), { signal })
}

export async function sendChatMessage(id, content) {
  await initializeCsrf()
  const { data } = await api.post(messagesUrl(id), { content })
  return data
}

export function chatError(error, field) {
  const status = error.response?.status
  if (status === 409) return '다른 곳에서 대화가 갱신됐어요. 최신 내역을 확인한 뒤 다시 보내 주세요.'
  if (status === 504) return 'AI 응답이 지연됐어요. 입력한 내용은 그대로 있어요.'
  if ([429, 502, 503].includes(status)) return 'AI가 일시적으로 응답할 수 없어요. 잠시 후 다시 시도해 주세요.'
  if (status === 404) return '대화를 찾을 수 없거나 접근 권한이 없어요.'
  const messages = error.response?.data?.error?.fields?.[field]
  if (Array.isArray(messages) && messages.length) return messages.join(' ')
  return serviceMessage(error)
}
