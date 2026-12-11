import axios from 'axios'

export const api = axios.create({
  baseURL: '/api/v1/',
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})

export function initializeCsrf() {
  return api.get('auth/csrf/')
}
