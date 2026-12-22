// 첫·마지막 쪽과 현재 쪽 앞뒤 2개를 보여준다. 0은 생략 표시(…)다.
export function pageNumbers(current, last) {
  const pages = [...new Set([1, current - 2, current - 1, current, current + 1, current + 2, last])]
    .filter(page => page >= 1 && page <= last).sort((a, b) => a - b)
  return pages.flatMap((page, index) => index && page - pages[index - 1] > 1 ? [0, page] : [page])
}

// 입력한 값을 1~마지막 쪽 사이의 정수로 맞춘다. 숫자가 아니면 null.
export function clampPage(value, last) {
  const page = Math.trunc(Number(value))
  return String(value).trim() && Number.isFinite(page) ? Math.min(Math.max(page, 1), last) : null
}
