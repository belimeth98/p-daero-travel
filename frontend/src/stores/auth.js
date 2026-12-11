import { defineStore } from 'pinia'
import { ref } from 'vue'

import { getMyAccount, login, logout } from '../api/accounts.js'

export const useAuthStore = defineStore('auth', () => {
  const account = ref(null)
  let sessionRequest

  function restoreSession() {
    if (!sessionRequest) {
      sessionRequest = getMyAccount()
        .then(({ data }) => { account.value = data })
        .catch((error) => {
          if (error.response?.status !== 401) throw error
          account.value = null
        })
        .finally(() => { sessionRequest = undefined })
    }
    return sessionRequest
  }

  async function signIn(credentials) {
    // Let the initial session check finish before applying the new session.
    await sessionRequest?.catch(() => {})
    const { data } = await login(credentials)
    account.value = data
  }

  async function signOut() {
    await sessionRequest?.catch(() => {})
    try {
      await logout()
    } catch (error) {
      if (error.response?.status !== 401) throw error
    }
    account.value = null
  }

  return { account, restoreSession, signIn, signOut }
})
