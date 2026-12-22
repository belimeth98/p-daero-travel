import { api, initializeCsrf } from './client'

export const boards = {
  REVIEW: '여행 후기',
  FREE: '자유 게시판',
}
// A shared course is also a review post, but the writer knows it as 공유 코스.
export const categoryLabel = (post) => post.course_id ? '공유 코스' : boards[post.board_type]
export const dateLabel = (value) => new Date(value).toLocaleDateString('ko-KR')
export const posts = (params) => api.get('posts/', { params })
export const post = (id) => api.get('posts/' + id + '/')
export const comments = (id, page) =>
  api.get('posts/' + id + '/comments/', { params: { page, page_size: 20 } })

export async function write(method, path, data) {
  await initializeCsrf()
  return api.request({ method, url: 'posts/' + path, data })
}

export function issue(error) {
  const detail = error.response?.data?.error
  if (error.response?.status === 401) return '로그인 후 다시 시도해 주세요.'
  if (error.response?.status === 404)
    return '삭제되었거나 열람할 수 없는 글이에요.'
  return (
    Object.values(detail?.fields || {}).flat()[0] ||
    detail?.message ||
    '연결을 확인하고 다시 시도해 주세요.'
  )
}
