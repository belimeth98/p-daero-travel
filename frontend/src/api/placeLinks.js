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

// Opens Kakao Map with a pin at known coordinates. A comma would split the path, so it leaves the name.
export function kakaoPinLink(name, lat, lng) {
  return `https://map.kakao.com/link/map/${encodeURIComponent(String(name || '장소').replaceAll(',', ' '))},${lat},${lng}`
}

// Opens the exact saved place on Kakao Map.
export function kakaoPlaceIdLink(placeId) {
  return /^\d+$/.test(placeId || '') ? `https://map.kakao.com/link/map/${placeId}` : ''
}

export function placeMapLink(name, countryCode, city = '') {
  return countryCode === 'KR' ? kakaoPlaceSearchLink(name, city) : googlePlaceSearchLink(name, city)
}

export const placeMapLabel = countryCode => countryCode === 'KR' ? '카카오맵' : 'Google Maps'
