// Addresses of the Kakao Map directions page. https://apis.map.kakao.com/web/guide/
const BASE = 'https://map.kakao.com'

// Commas and slashes separate the parts of the address, so a name may not contain them.
const point = ({ name, latitude, longitude }) => (
  `${encodeURIComponent(name.replace(/[,/?#]+/g, ' ').trim())},${latitude},${longitude}`
)

export function directionsUrl(origin = null, destination = null) {
  if (origin && destination) return `${BASE}/link/by/traffic/${point(origin)}/${point(destination)}`
  if (destination) return `${BASE}/link/to/${point(destination)}`
  if (origin) return `${BASE}/link/from/${point(origin)}`
  return `${BASE}/?target=traffic`
}
