import { catalogReturn } from './catalogRoute.js'
import { tripDestinationQuery, tripPhaseQuery } from './trips.js'

export function requiresAccount(route) {
  return /^\/(?:trips|mypage)(?:\/|$)/.test(route.path)
    || ['/profile', '/favorites', '/travel-analysis'].includes(route.path)
}

export function privateLoginReturn(input) {
  const path = input.next
  if (typeof path !== 'string') return null
  if (/^\/trips(?:\/new|\/\d+(?:\/(?:edit|manage|visits|expenses|analysis|ai-proposals|checklist|share))?)?$/.test(path)) {
    return { path, query: { ...tripDestinationQuery(input.destination), ...tripPhaseQuery(input.phase) } }
  }
  if (/^\/(?:mypage(?:\/(?:security|travel-settings))?|profile)$/.test(path)) {
    const query = {}
    if (['posts', 'courses', 'followers', 'following'].includes(input.tab)) query.tab = input.tab
    if (typeof input.page === 'string' && /^[1-9]\d{0,6}$/.test(input.page)) query.page = input.page
    return { path, query }
  }
  if (path === '/travel-analysis') return { path, query: {} }
  return null
}

export function privateLoginTarget(route) {
  const input = { ...route.query, next: route.path }
  const target = privateLoginReturn(input) || catalogReturn(input)
  return { name: 'login', query: { next: route.path, ...target?.query } }
}

export async function requireAccount(route, auth) {
  if (route.path === '/signup') {
    // If the session cannot be checked, the form stays usable.
    if (!auth.account) await auth.restoreSession().catch(() => {})
    return auth.account ? { name: 'home' } : true
  }
  if (!requiresAccount(route)) return true
  if (!auth.account) {
    try {
      await auth.restoreSession()
    } catch {
      const target = privateLoginTarget(route)
      return { ...target, query: { ...target.query, session_check: 'failed' } }
    }
  }
  return auth.account ? true : privateLoginTarget(route)
}
