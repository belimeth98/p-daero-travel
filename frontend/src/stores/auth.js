import { defineStore } from 'pinia'
import { ref } from 'vue'

import { changeMyPassword, deactivateMyAccount, deleteMyAvatar, getMyAccount, login, logout, signup, updateMyAccount, updateMyAvatar } from '../api/accounts.js'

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

  async function signUp(details) {
    await sessionRequest?.catch(() => {})
    const { data } = await signup(details)
    account.value = data
    return data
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

  async function saveProfile(changes) {
    const previous = account.value
    try {
      const { data } = await updateMyAccount(changes)
      if (account.value === previous) account.value = data
    } catch (error) {
      if (error.response?.status === 401 && account.value === previous) account.value = null
      throw error
    }
  }

  async function saveAvatar(file) {
    const current = account.value
    try {
      const { data } = await updateMyAvatar(file)
      if (account.value?.id === data.id) account.value.avatar_url = data.avatar_url
    } catch (error) {
      if (error.response?.status === 401 && account.value === current) account.value = null
      throw error
    }
  }

  async function removeAvatar() {
    const current = account.value
    try {
      const { data } = await deleteMyAvatar()
      if (account.value?.id === data.id) account.value.avatar_url = data.avatar_url
    } catch (error) {
      if (error.response?.status === 401 && account.value === current) account.value = null
      throw error
    }
  }

  async function deactivateAccount(password) {
    await sessionRequest?.catch(() => {})
    const accountId = account.value?.id
    try {
      await deactivateMyAccount(password)
    } catch (error) {
      if (error.response?.status === 401 && account.value?.id === accountId) account.value = null
      throw error
    }
    if (account.value?.id === accountId) account.value = null
  }

  async function changePassword(currentPassword, newPassword) {
    const accountId = account.value?.id
    try {
      await changeMyPassword(currentPassword, newPassword)
    } catch (error) {
      if (error.response?.status === 401 && account.value?.id === accountId) account.value = null
      throw error
    }
  }

  return { account, restoreSession, signUp, signIn, signOut, saveProfile, saveAvatar, removeAvatar, deactivateAccount, changePassword }
})
