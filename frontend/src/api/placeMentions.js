// 상담 답변의 [[장소 이름]] 표시를 일반 글자와 장소 조각으로 나눈다.
export function splitMentions(text) {
  return String(text ?? '').split(/\[\[([^\[\]]{1,60})\]\]/)
    .map((value, index) => ({ value, place: index % 2 === 1 }))
    .filter((part) => part.value !== '')
}
