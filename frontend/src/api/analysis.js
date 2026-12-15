function duration(seconds) {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  const rest = seconds % 60
  return [hours && hours + '시간', minutes && minutes + '분', rest && rest + '초']
    .filter(Boolean).join(' ') || '0분'
}

function distance(meters) {
  return meters < 1000 ? meters + ' m' : (meters / 1000).toLocaleString('ko-KR') + ' km'
}

export function planMetrics(plan) {
  return [
    ['예상 이동 거리', plan.distance_m, distance, '구간'],
    ['예상 이동 시간', plan.duration_sec, duration, '구간'],
    ['방문·활동 시간', plan.stay_sec, duration, '일정'],
  ].map(([label, metric, format, unit]) => {
    const count = metric.known_count + metric.unknown_count
    return {
      label,
      value: metric.subtotal == null ? '미확인' : format(metric.subtotal),
      detail: count ? metric.known_count + '/' + count + ' ' + unit + ' 확인' : unit + ' 없음',
      partial: metric.unknown_count > 0 && metric.known_count > 0,
    }
  })
}
