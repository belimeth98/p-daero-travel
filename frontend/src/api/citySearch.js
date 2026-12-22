const compact = value => String(value ?? '').normalize('NFKC').toLocaleLowerCase('ko-KR').replace(/\s+/gu, '')

// Search the selected country's already loaded cities. Keep the full official
// label and original ID; typed names never become IDs or arbitrary API filters.
export function matchingCities(cities, query = '') {
  const tokens = String(query).normalize('NFKC').trim().split(/\s+/u).filter(Boolean).map(compact)
  if (!tokens.length) return cities
  return cities.filter(city => {
    const names = [city.name_ko, city.name_local, city.admin_area].map(compact)
    return tokens.every(token => names.some(name => name.includes(token)))
  })
}
