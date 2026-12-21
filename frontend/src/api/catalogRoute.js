const categories = ['ATTRACTION', 'CULTURE', 'LEISURE', 'FOOD']

// Keep only supported list filters when navigating back from a detail page or login.
export function catalogQuery(path, input) {
  const query = {}
  if (path === '/destinations' || path === '/recommendations') {
    const { country_code: country, city_id: city, category, search } = input
    if (typeof country === 'string' && /^(?:[A-Z]{2})?$/.test(country)) query.country_code = country
    if (country !== '' && typeof city === 'string' && /^[1-9]\d{0,17}$/.test(city)) query.city_id = city
    if (categories.includes(category)) query.category = category
    if (typeof search === 'string' && search.trim()) query.search = search.trim().slice(0, 200)
  }
  if ((path === '/destinations' || path === '/favorites') &&
      typeof input.page === 'string' && /^[1-9]\d{0,6}$/.test(input.page)) query.page = input.page
  return query
}

export function catalogReturn(input) {
  const path = input.next
  if (typeof path !== 'string' || !/^\/(?:destinations(?:\/\d+)?|recommendations|favorites)$/.test(path)) return null
  return { path, query: catalogQuery(path, input) }
}
