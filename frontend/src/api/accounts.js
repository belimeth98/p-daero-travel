import { api, initializeCsrf } from './client.js'

export async function signup(details) {
  await initializeCsrf()
  return api.post('auth/signup/', details)
}

export async function login(credentials) {
  await initializeCsrf()
  return api.post('auth/login/', credentials)
}

export async function logout() {
  await initializeCsrf()
  return api.post('auth/logout/')
}

export function getMyAccount() {
  return api.get('accounts/me/')
}

export function getMyTravelProfile() {
  return api.get('accounts/me/travel-profile/')
}

export async function updateMyAccount(changes) {
  await initializeCsrf()
  return api.patch('accounts/me/', changes)
}
