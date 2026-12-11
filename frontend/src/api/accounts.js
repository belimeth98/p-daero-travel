import { api, initializeCsrf } from './client.js'

export async function signup(details) {
  await initializeCsrf()
  return api.post('auth/signup/', details)
}
