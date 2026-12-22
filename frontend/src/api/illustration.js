// 사진이 없는 장소에 넣을 일러스트를 고른다. 이름으로 성격을 짐작하는 것이라
// 실제 모습이 아니며, 화면에는 항상 '일러스트'라고 표시한다. 앞의 규칙이 먼저다.
const END = '(?=$|[\\s()\\[\\],·0-9])'
const rules = [
  ['museum', '박물관|뮤지엄|미술관|전시|문학관|기념관|과학관|갤러리|도서관|아트|문화원|문화센터|책방|서점|극장|공연장|museum|gallery'],
  ['trail', `둘레길|올레|누리길|자전거|트레킹|탐방로|산책로|캠핑|야영|길${END}|코스`],
  ['temple', `사찰|암자|성당|교회|(?<![회공열의기청])사${END}|암${END}|temple|shrine|church|cathedral`],
  ['palace', `궁${END}|(?<!부)산성|읍성|서원|향교|고택|종택|가옥|유적|고분|왕릉|사당|(?<![강울])릉${END}|성지|palace|castle`],
  ['tower', `전망대|타워|스카이|대교|다리${END}|tower|bridge`],
  ['forest', '공원|수목원|식물원|휴양림|산림|정원|숲|생태|농원|목장|park|garden'],
  ['sea', `해금강|해변|해수욕장|해안|바다|포구|등대|갯벌|섬${END}|(?<!포)항${END}|도${END}|beach|island`],
  ['lake', `호수|저수지|계곡|폭포|습지|호${END}|강${END}|천${END}|댐|lake|river`],
  ['mountain', `(?<![부울마일])산${END}|봉${END}|령${END}|악${END}|오름|고개|동굴|mount`],
  ['village', '마을|거리|시장|골목|벽화|광장|역사문화|street|market|village'],
].map(([key, pattern]) => [key, new RegExp(pattern, 'i')])

const CAFE = /카페|까페|커피|다방|찻집|베이커리|제과|빵|디저트|로스터|coffee|cafe|café|bakery/i

// 음식점은 국내외 모두 카페와 식당 그림만 쓴다.
export function illustrationKey(place) {
  const name = place.name || ''
  if (place.category_code === 'FOOD') return CAFE.test(name) ? 'theme-cafe' : 'theme-restaurant'
  const matched = rules.find(([, pattern]) => pattern.test(name))
  if (matched) return `theme-${matched[0]}`
  if (place.country_code && place.country_code !== 'KR') return place.country_code
  const fallback = { ATTRACTION: 'village', CULTURE: 'museum', LEISURE: 'trail' }[place.category_code]
  return fallback ? `theme-${fallback}` : ''
}
