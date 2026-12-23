import { directionsUrl } from './kakaoMap.js'
import { readSegmentPlaces } from './tripTransport.js'

const cityFor = (trip, item) => trip.cities?.find(city => city.city_id === item.city_id)

export function segmentUsesGoogle(trip, from, to) {
  const countries = [cityFor(trip, from)?.country_code, cityFor(trip, to)?.country_code]
  if (countries.every(country => country === 'KR')) return false
  return countries.some(country => country && country !== 'KR')
    || Boolean(trip.cities?.some(city => city.country_code && city.country_code !== 'KR'))
}

// Maps URLs use the original itinerary names and stored city/Place ID only.
// https://developers.google.com/maps/documentation/urls/get-started#directions
export function googleDirectionsUrl(trip, from, to) {
  const params = new URLSearchParams({ api: '1', travelmode: 'transit' })
  for (const [prefix, item] of [['origin', from], ['destination', to]]) {
    const title = typeof item.title === 'string' ? item.title.trim() : ''
    if (!title) continue
    const city = cityFor(trip, item)
    params.set(prefix, [title, city?.name_ko, city?.country_code].filter(Boolean).join(', '))
    if (/^[A-Za-z0-9_-]{1,255}$/.test(item.google_place_id ?? '')) {
      params.set(`${prefix}_place_id`, item.google_place_id)
    }
  }
  return 'https://www.google.com/maps/dir/?' + params
}

export async function readSegmentDirections(trip, from, to) {
  if (segmentUsesGoogle(trip, from, to)) {
    return { provider: 'GOOGLE', url: googleDirectionsUrl(trip, from, to), unfound: false }
  }
  const places = await readSegmentPlaces(trip.id, from.id, to.id)
    .catch(() => ({ origin: null, destination: null }))
  return { provider: 'KAKAO', url: directionsUrl(places.origin, places.destination),
    unfound: !places.origin || !places.destination }
}
