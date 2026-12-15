import { api, initializeCsrf } from './client.js'
import { serviceMessage } from './viewHelpers.js'

const sessionsUrl = 'ai/sessions/'
const sessionUrl = (id) => `${sessionsUrl}${id}/`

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

export function chatError(error, field) {
  const status = error.response?.status
  if (status === 404) return '대화를 찾을 수 없거나 접근 권한이 없어요.'
  const messages = error.response?.data?.error?.fields?.[field]
  if (Array.isArray(messages) && messages.length) return messages.join(' ')
  return serviceMessage(error)
}
