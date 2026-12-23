import { api, initializeCsrf } from './client.js'

export async function signup(details) {
  await initializeCsrf()
  return api.post('auth/signup/', details)
}

export function checkUsername(username) {
  return api.get('auth/username-check/', { params: { username } })
}

export function checkNickname(nickname) {
  return api.get('auth/nickname-check/', { params: { nickname } })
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

export async function updateMyAccount(changes) {
  await initializeCsrf()
  return api.patch('accounts/me/', changes)
}

export async function updateMyAvatar(file) {
  const form = new FormData()
  form.append('avatar', file)
  await initializeCsrf()
  return api.put('accounts/me/avatar/', form)
}

export async function deleteMyAvatar() {
  await initializeCsrf()
  return api.delete('accounts/me/avatar/')
}

export function getTravelProfile() {
  return api.get('accounts/me/travel-profile/')
}

export async function updateTravelProfile(changes) {
  await initializeCsrf()
  return api.patch('accounts/me/travel-profile/', changes)
}

export async function deactivateMyAccount(password) {
  await initializeCsrf()
  return api.post('accounts/me/deactivation/', { password, confirm: true })
}

export async function changeMyPassword(currentPassword, newPassword) {
  await initializeCsrf()
  return api.post('accounts/me/password/', { current_password: currentPassword, new_password: newPassword })
}
