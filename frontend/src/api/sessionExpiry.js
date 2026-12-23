import { privateLoginTarget, requiresAccount } from './authNavigation.js'

// The server ends an idle login. When a signed-in request is answered with 401, forget the account
// and leave private screens. A late answer for an earlier account is ignored.
export function watchSessionExpiry(client, auth, router) {
  client.interceptors.request.use((config) => {
    config.sessionAccountId = auth.account?.id
    return config
  })
  client.interceptors.response.use(undefined, (error) => {
    const accountId = error.config?.sessionAccountId
    if (error.response?.status === 401 && accountId !== undefined && auth.account?.id === accountId) {
      auth.account = null
      const route = router.currentRoute.value
      if (requiresAccount(route)) {
        const target = privateLoginTarget(route)
        router.replace({ ...target, query: { ...target.query, session_check: 'expired' } })
      }
    }
    return Promise.reject(error)
  })
}
