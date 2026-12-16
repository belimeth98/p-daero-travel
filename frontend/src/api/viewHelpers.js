import { api } from './client.js'

export function serviceMessage(error) {
  if (error.response?.status === 401) return '로그인 후 이용할 수 있어요.'
  if (error.response?.status === 404)
    return '현재 이 정보를 불러올 수 없어요. 잠시 후 다시 시도해 주세요.'
  return (
    error.response?.data?.error?.message ||
    '연결을 확인하고 다시 시도해 주세요.'
  )
}
export function rows(data) {
  return Array.isArray(data) ? data : data?.results || []
}
export function amount(value, currency = 'KRW') {
  if (value == null || value === '') return '—'
  const number = Number(value)
  if (!Number.isFinite(number)) return '—'
  return new Intl.NumberFormat('ko-KR', {
    style: 'currency',
    currency,
    maximumFractionDigits: 4,
  }).format(value)
}
export const expenseCategories = {
  TRANSPORT: '교통비',
  LODGING: '숙박',
  FOOD: '식비',
  ACTIVITY: '관광·체험',
  SHOPPING: '쇼핑',
  OTHER: '기타',
}

export async function allRows(endpoint, { params = {}, signal, validatePage } = {}) {
  const result = []
  for (let page = 1; page <= 1000; page++) {
    const { data } = await api.get(endpoint, {
      params: { ...params, page, page_size: 100 },
      signal,
    })
    validatePage?.(data)
    result.push(...rows(data))
    if (!data.next) return result
  }
  throw new Error('조회할 항목이 너무 많습니다.')
}

// Keep sums exact; Number is used only for the final chart ratio.
export function decimalUnits(value) {
  const match = /^(\d+)(?:\.(\d{1,4}))?$/.exec(String(value ?? ''))
  return match
    ? BigInt(match[1]) * 10000n + BigInt((match[2] || '').padEnd(4, '0'))
    : null
}
export function unitsDecimal(value) {
  return `${value / 10000n}.${String(value % 10000n).padStart(4, '0')}`
}
