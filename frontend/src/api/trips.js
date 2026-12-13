import { api, initializeCsrf } from './client.js'
import { serviceMessage } from './viewHelpers.js'

export const tripStatuses = {
  DRAFT: '초안',
  PLANNED: '예정',
  IN_PROGRESS: '진행 중',
  COMPLETED: '완료',
  CANCELLED: '취소',
}

export async function writeTrip(method, url, { version, data, params } = {}) {
  await initializeCsrf()
  if (version == null) return api.request({ method, url, data, params })

  if (method === 'delete') {
    return api.delete(url, { params, headers: { 'If-Match': String(version) } })
  }
  return api.request({ method, url, params, data: { ...data, expected_plan_version: version } })
}

function validationMessages(fields) {
  if (fields == null) return []
  if (typeof fields === 'object') return Object.values(fields).flatMap(validationMessages)
  return [String(fields)]
}

export function tripError(error) {
  if (error.response?.status === 409) return '다른 곳에서 여행 계획이 변경됐어요. 최신 정보를 불러온 뒤 다시 시도해 주세요.'
  const fields = error.response?.data?.error?.fields
  return validationMessages(fields).join(' ') || serviceMessage(error)
}
