// Build from the saved/user-supplied place name, never a third-party preview's coordinates or name.
export function kakaoPlaceSearchLink(name, city = '') {
  if (typeof name !== 'string' || !name.trim()) return ''
  const query = [typeof city === 'string' ? city.trim() : '', name.trim()].filter(Boolean).join(' ')
  return 'https://map.kakao.com/link/search/' + encodeURIComponent(query)
}
