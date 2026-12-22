export function externalPlaceSearch({ country = 'KR', search = '', city = '' } = {}) {
  const query = [city, search].filter(value => typeof value === 'string' && value.trim())
    .map(value => value.trim()).join(' ').slice(0, 320)
  if (!query) return null
  return country === 'KR'
    ? { label: '카카오맵에서 검색', url: `https://map.kakao.com/?q=${encodeURIComponent(query)}` }
    : { label: 'Google Maps에서 검색', url: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}` }
}
