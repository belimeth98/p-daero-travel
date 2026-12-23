// Build from the saved/user-supplied place name, never a third-party preview's coordinates or name.
export function kakaoPlaceSearchLink(name, city = '') {
  if (typeof name !== 'string' || !name.trim()) return ''
  const query = [typeof city === 'string' ? city.trim() : '', name.trim()].filter(Boolean).join(' ')
  return 'https://map.kakao.com/link/search/' + encodeURIComponent(query)
}

export function googlePlaceSearchLink(name, city = '') {
  if (typeof name !== 'string' || !name.trim()) return ''
  const query = [typeof city === 'string' ? city.trim() : '', name.trim()].filter(Boolean).join(' ')
  return 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(query)
}

export function placeMapLink(name, countryCode, city = '') {
  return countryCode === 'KR' ? kakaoPlaceSearchLink(name, city) : googlePlaceSearchLink(name, city)
}

export const placeMapLabel = countryCode => countryCode === 'KR' ? '카카오맵' : 'Google Maps'
