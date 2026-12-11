import { api, initializeCsrf } from './client'

export async function setFavorite(id, enabled) {
  await initializeCsrf()
  const path = `destinations/${id}/favorite/`
  return enabled ? api.put(path) : api.delete(path)
}

export function requestMessage(error) {
  if (error.response?.status === 401) return '로그인 후 찜과 맞춤 추천을 이용할 수 있어요.'
  if (error.response?.status === 404) return '현재 제공되지 않는 관광지 또는 지역이에요.'
  if (error.response?.status === 403) return '요청을 확인하지 못했어요. 새로고침한 뒤 다시 시도해 주세요.'
  return error.response?.data?.error?.message || '연결을 확인하고 다시 시도해 주세요.'
}
