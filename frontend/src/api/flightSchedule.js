// Plans new times for activities that collide with the flights to and from Korea.
// Nothing is changed here; the traveller reviews the list and applies it.

const home = 'Asia/Seoul'
export const afterArrival = 120 // immigration, baggage and the ride into town
export const beforeDeparture = 180 // ride to the airport and check-in
const dayStart = 7 * 60
const dayEnd = 22 * 60

const toMinutes = (value) => (value ? Number(value.slice(0, 2)) * 60 + Number(value.slice(3, 5)) : null)
const toTime = (value) => `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`

/**
 * `moves` are new times that fit on the same day; `stuck` are collisions the traveller has to settle.
 * Only timed, planned activities at the destination are considered.
 */
export function planAroundFlights(items) {
  const active = items.filter((item) => item.status !== 'CANCELLED')
  const flights = active.filter((item) => item.kind === 'FLIGHT')
  const arrival = flights.find((item) => item.start_timezone === home && item.end_timezone !== home && item.local_end_time)
  const departure = flights.find((item) => item.end_timezone === home && item.start_timezone !== home && item.local_start_time)
  const moves = [], stuck = []
  if (!arrival && !departure) return { moves, stuck }

  const ready = arrival ? toMinutes(arrival.local_end_time) + afterArrival : null
  const deadline = departure ? toMinutes(departure.local_start_time) - beforeDeparture : null
  const span = (item) => {
    const start = toMinutes(item.local_start_time)
    const end = toMinutes(item.local_end_time)
    return { start, end: end > start ? end : start + 60 }
  }
  const tooEarly = (item) => arrival && (item.day_index < arrival.end_day_index
    || (item.day_index === arrival.end_day_index && span(item).start < ready))
  const tooLate = (item) => departure && (item.day_index > departure.day_index
    || (item.day_index === departure.day_index && span(item).end > deadline))
  const planned = active.filter((item) => !['FLIGHT', 'MOVE'].includes(item.kind) && !item.journey_boundary
    && item.local_start_time && item.start_timezone !== home)
  const locked = (item) => item.is_fixed || item.status === 'VISITED'
  const report = (item, reason) => stuck.push({ id: item.id, title: item.title, day: item.day_index,
    time: item.local_start_time.slice(0, 5), reason })

  const days = [...new Set(planned.map((item) => item.day_index))].sort((a, b) => a - b)
  for (const day of days) {
    const rows = planned.filter((item) => item.day_index === day).sort((a, b) => span(a).start - span(b).start)
    if (!rows.some((item) => tooEarly(item) || tooLate(item))) continue
    if (arrival && day < arrival.end_day_index) { rows.forEach((item) => report(item, '도착하기 전 날짜예요')); continue }
    if (departure && day > departure.day_index) { rows.forEach((item) => report(item, '귀국편이 떠난 뒤 날짜예요')); continue }
    rows.filter((item) => locked(item) && (tooEarly(item) || tooLate(item)))
      .forEach((item) => report(item, '고정했거나 방문한 일정이라 옮기지 않아요'))

    const free = rows.filter((item) => !locked(item))
    const times = new Map(free.map((item) => [item.id, span(item)]))
    // Push later, keeping the order. Gaps are kept between activities that collide;
    // one that was already clear of the arrival moves only as far as it must.
    if (arrival && day === arrival.end_day_index) {
      let previous = null, cursor = ready
      for (const item of free) {
        const { start, end } = span(item)
        const gap = previous === null || start >= ready ? 0 : Math.max(0, start - previous)
        const next = Math.max(start, cursor + gap)
        times.set(item.id, { start: next, end: next + end - start })
        previous = end
        cursor = next + end - start
      }
    }
    // Pull earlier so that everything ends before leaving for the airport.
    if (departure && day === departure.day_index) {
      let cursor = deadline
      for (const item of [...free].reverse()) {
        const { start, end } = times.get(item.id)
        const next = Math.min(end, cursor)
        times.set(item.id, { start: next - (end - start), end: next })
        cursor = next - (end - start)
      }
    }
    for (const item of free) {
      const { start, end } = times.get(item.id)
      const before = span(item)
      const sameAsBefore = start === before.start && end === before.end
      const fits = start >= dayStart && end <= dayEnd && (!arrival || day !== arrival.end_day_index || start >= ready)
      if (!fits && (tooEarly(item) || tooLate(item) || !sameAsBefore)) report(item, '그날 안에 옮길 시간이 부족해요')
      else if (!sameAsBefore) {
        // `clash`: the traveller is still in the air (or already gone), not merely inside the spare time.
        const clash = Boolean((arrival && (day < arrival.end_day_index
          || (day === arrival.end_day_index && before.start < toMinutes(arrival.local_end_time))))
          || (departure && day === departure.day_index && before.end > toMinutes(departure.local_start_time)))
        moves.push({ id: item.id, title: item.title, day, from: item.local_start_time.slice(0, 5),
          start: toTime(start), end: toTime(end), clash })
      }
    }
  }
  return { moves, stuck }
}
