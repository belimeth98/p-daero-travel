// Outbound Google Flights search links. Nothing is fetched or stored; the user types the chosen flight in.

export const koreanAirports = [
  ['ICN', '인천'], ['GMP', '김포'], ['PUS', '부산 김해'], ['CJU', '제주'], ['TAE', '대구'], ['CJJ', '청주'],
]

// Keyed by the city's Korean name, which is what a trip's visit cities carry.
const cityAirports = {
  도쿄: [['NRT', '나리타'], ['HND', '하네다']],
  오사카: [['KIX', '간사이'], ['ITM', '이타미']],
  교토: [['KIX', '오사카 간사이'], ['ITM', '오사카 이타미']],
  후쿠오카: [['FUK', '후쿠오카']],
  뉴욕: [['JFK', '존 F. 케네디'], ['EWR', '뉴어크'], ['LGA', '라과디아']],
  로스앤젤레스: [['LAX', '로스앤젤레스']],
  시드니: [['SYD', '시드니']],
  로마: [['FCO', '피우미치노']],
  피렌체: [['FLR', '피렌체'], ['PSA', '피사']],
  취리히: [['ZRH', '취리히']],
  싱가포르: [['SIN', '창이']],
  타이베이: [['TPE', '타오위안'], ['TSA', '쑹산']],
  하노이: [['HAN', '노이바이']],
  다낭: [['DAD', '다낭']],
}

/** The city an airport serves, preferring one of the given visit cities (KIX serves Osaka and Kyoto). */
export function airportCity(code, cities = []) {
  const serves = (name) => cityAirports[name]?.some(([known]) => known === code)
  return cities.find((city) => serves(city.name_ko))?.name_ko ?? Object.keys(cityAirports).find(serves) ?? ''
}

export function overseasCities(trip) {
  return [...(trip.cities ?? [])]
    .filter((city) => city.country_code && city.country_code !== 'KR')
    .sort((a, b) => a.visit_order - b.visit_order)
}

/** Airport choices for the given visit cities; an unlisted city is searched by its name. */
export function airportOptions(cities) {
  const options = new Map()
  for (const city of cities) {
    const known = cityAirports[city.name_ko] ?? [[`${city.name_ko} 공항`, city.name_ko]]
    for (const [code, name] of known) {
      if (!options.has(code)) options.set(code, /^[A-Z]{3}$/.test(code) ? `${name} (${code})` : name)
    }
  }
  return [...options]
}

/** `back` turns the search into a round trip to and from the same pair of airports. */
export function flightSearchUrl(from, to, date, back) {
  if (!from || !to) return ''
  let query = `Flights from ${from} to ${to}`
  if (date) query += back ? ` on ${date} through ${back}` : ` on ${date} one way`
  return 'https://www.google.com/travel/flights?' + new URLSearchParams({ hl: 'ko', curr: 'KRW', q: query })
}
