const boardTypes = ['FREE', 'REVIEW']

// The board whose write button was used. The full list has none, so the writer chooses.
export function writeBoard(value) {
  return boardTypes.includes(value) ? value : null
}

// Only carry filters that belong to the target list. Never forward arbitrary query keys.
export function communityQuery(input, courses = false) {
  const query = {}
  const validId = value => typeof value === 'string' && /^[1-9]\d{0,17}$/.test(value)
  if (validId(input.page) && input.page.length <= 7) query.page = input.page
  if (validId(input.author_id)) query.author_id = input.author_id
  if (typeof input.search === 'string' && input.search.trim()) query.search = input.search.trim().slice(0, 200)
  if (input.ordering === 'oldest' || (courses && input.ordering === 'popular')) query.ordering = input.ordering
  if (courses) {
    if (validId(input.city_id)) query.city_id = input.city_id
    if (typeof input.country_code === 'string' && /^[A-Z]{2}$/.test(input.country_code)) {
      query.country_code = input.country_code
    }
  } else {
    if (writeBoard(input.board_type)) query.board_type = input.board_type
    if (input.mine === 'true') query.mine = 'true'
    else if (input.following === 'true') query.following = 'true'
  }
  return query
}
