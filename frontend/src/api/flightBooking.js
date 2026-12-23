// Turns a chosen search leg or pasted booking text into values for the flight entry form.
// Everything runs in the browser: the pasted text is never sent or stored.
import { airportCity, airportOptions, koreanAirports, overseasCities } from './flightSearch.js'

const airlines = 'KE|OZ|7C|LJ|TW|BX|RS|ZE|YP|RF|JL|NH|MM|GK|BC|UA|AA|DL|HA|QF|JQ|AZ|LH|LX|AF|KL|SQ|TR|CI|BR|IT|JX|VN|VJ|QH|TK|EK|QR|CX|UO'
const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']
// Longer names first so that "나리타" wins over a shorter overlapping word.
const koreanNames = {
  인천: 'ICN', 김포: 'GMP', 김해: 'PUS', 제주: 'CJU', 청주: 'CJJ', 나리타: 'NRT', 하네다: 'HND', 간사이: 'KIX', 이타미: 'ITM',
  후쿠오카: 'FUK', 뉴어크: 'EWR', 라과디아: 'LGA', 로스앤젤레스: 'LAX', 시드니: 'SYD', 피우미치노: 'FCO', 취리히: 'ZRH',
  창이: 'SIN', 타오위안: 'TPE', 쑹산: 'TSA', 노이바이: 'HAN', 다낭: 'DAD',
}
// Lines about booking, payment or boarding carry dates and times that are not the flight's.
const ignoredLine = /발권|예약\s*일|결제|탑승\s*(시작|마감|시간)|수속|체크인|소요|issued|boarding|check-?in|duration/i

const pad = (value) => String(value).padStart(2, '0')
const isKorean = (code) => koreanAirports.some(([known]) => known === code)

function tokens(line, year) {
  const found = []
  const scan = (type, pattern, read) => {
    for (const match of line.matchAll(pattern)) {
      const value = read(match)
      const end = match.index + match[0].length
      if (value && !found.some((token) => match.index < token.end && end > token.index)) {
        found.push({ type, value, index: match.index, end })
      }
    }
  }
  const date = (y, m, d) => (m >= 1 && m <= 12 && d >= 1 && d <= 31 ? `${y}-${pad(m)}-${pad(d)}` : null)
  scan('date', /(20\d\d)\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*일?/g, (m) => date(+m[1], +m[2], +m[3]))
  scan('date', /\b(\d{1,2})\s*(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\.?\s*,?\s*(20\d\d|\d\d(?!:))?/gi,
    (m) => date(m[3] ? (m[3].length === 2 ? 2000 + +m[3] : +m[3]) : year, months.indexOf(m[2].toUpperCase()) + 1, +m[1]))
  scan('date', /(\d{1,2})\s*월\s*(\d{1,2})\s*일/g, (m) => date(year, +m[1], +m[2]))
  scan('time', /(오전|오후)?\s*(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)\s*(AM|PM)?/gi, (m) => {
    const half = m[1] === '오후' || m[4]?.toUpperCase() === 'PM' ? 12 : m[1] || m[4] ? 0 : null
    return `${pad(half === null ? +m[2] : (+m[2] % 12) + half)}:${m[3]}`
  })
  // "14:05 +1" marks an arrival on a later day.
  scan('later', /(?<=\d:\d\d\s*(?:AM|PM)?\s*\(?)\+\s?([12])(?!\d)/gi, (m) => Number(m[1]))
  scan('flight', new RegExp(`(?<![A-Z0-9])(${airlines})\\s?-?(\\d{2,4})(?![0-9])`, 'g'), (m) => m[1] + m[2])
  scan('airport', /(?<![A-Z])[A-Z]{3}(?![A-Z])/g, (m) => (isKorean(m[0]) || airportCity(m[0]) ? m[0] : null))
  // Korean names only count when the line has no codes, so "인천(ICN)" is one airport.
  if (!found.some((token) => token.type === 'airport')) {
    scan('airport', new RegExp(Object.keys(koreanNames).join('|'), 'g'), (m) => koreanNames[m[0]])
  }
  return found.sort((a, b) => a.index - b.index)
}

/** Legs that join a Korean and an overseas airport, in the order they appear. */
export function parseBooking(text, trip) {
  const year = Number((trip.start_date ?? '').slice(0, 4)) || new Date().getFullYear()
  const legs = []
  const blank = () => ({ airports: [], times: [], dates: [], flightNumber: '', later: 0 })
  let leg = blank()
  const close = () => {
    if (leg.airports.length === 2) legs.push(leg)
    else if (!leg.airports.length && !leg.times.length) return // keep a date or number written above its route
    leg = blank()
  }
  for (const line of String(text).split(/\r?\n/)) {
    if (ignoredLine.test(line)) continue
    for (const { type, value } of tokens(line, year)) {
      const complete = leg.airports.length === 2 && leg.times.length === 2
      if ((type === 'flight' && leg.flightNumber && leg.flightNumber !== value) || (type === 'date' && complete)
          || (type === 'airport' && leg.airports.length === 2) || (type === 'time' && leg.times.length === 2)) close()
      if (type === 'flight') leg.flightNumber = value
      else if (type === 'airport') leg.airports.push(value)
      else if (type === 'time') leg.times.push(value)
      else if (type === 'later') leg.later = value
      else if (leg.dates.length < 2) leg.dates.push(value)
    }
  }
  close()
  let lastDate = ''
  return legs.map(({ airports: [from, to], times, dates, flightNumber, later }) => {
    lastDate = dates[0] ?? lastDate
    const arrival = later && lastDate
      ? new Date(Date.parse(lastDate) + later * 86400000).toISOString().slice(0, 10) : lastDate
    return { from, to, date: lastDate, endDate: dates[1] ?? arrival,
      startTime: times[0] ?? '', endTime: times[1] ?? '', flightNumber }
  }).filter(({ from, to }) => isKorean(from) !== isKorean(to))
}

export function tripDay(trip, date) {
  if (!trip.start_date || !date) return null
  const day = Math.round((Date.parse(date) - Date.parse(trip.start_date)) / 86400000) + 1
  return day >= 1 && day <= trip.duration_days ? day : null
}

/** Airports to pick from on each side of a flight; an overseas one also decides the visit city. */
export function flightEnds(trip) {
  const overseas = new Map()
  for (const city of overseasCities(trip)) {
    for (const [code, name] of airportOptions([city])) {
      const label = name.startsWith(city.name_ko) ? name : `${city.name_ko} · ${name}`
      if (!overseas.has(code)) overseas.set(code, { code, label, tripCityId: city.id, cityId: city.city_id })
    }
  }
  return {
    korean: koreanAirports.map(([code, name]) => ({ code, label: `${name} (${code})` })),
    overseas: [...overseas.values()],
  }
}

/** Form values for one leg. Anything that cannot be decided is left for the user. */
export function flightPrefill(trip, { from, to, date, endDate, startTime, endTime, flightNumber }) {
  const outbound = isKorean(from)
  const cities = overseasCities(trip)
  const abroad = cities.find((city) => city.name_ko === airportCity(outbound ? to : from, cities))
    ?? (outbound ? cities[0] : cities.at(-1))
  const home = trip.cities.find((city) => city.city_id === trip.departure_city_id)
  const day = tripDay(trip, date) ?? (outbound ? 1 : trip.duration_days)
  return {
    outbound,
    visit: outbound ? (home?.id ?? 'departure') : abroad?.id,
    arrivalCityId: outbound ? abroad?.city_id : trip.departure_city_id,
    departureAirport: from, arrivalAirport: to, flightNumber: flightNumber ?? '',
    dayIndex: day, endDayIndex: tripDay(trip, endDate) ?? day,
    startTime: startTime ?? '', endTime: endTime ?? '',
  }
}
