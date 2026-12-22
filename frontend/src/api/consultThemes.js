export const maxSelectedThemes = 3
export const consultThemeGroups = [
  { title: '풍경·자연', options: ['사진·풍경', '숲·호수', '바다·해변'] },
  { title: '문화·관광', options: ['문화·전시', '역사·유적', '산책·공원'] },
  { title: '먹거리', options: ['음식점', '카페·디저트'] },
]
const themes = new Set(consultThemeGroups.flatMap(group => group.options))
const aliases = new Map([
  ['사진명소', '사진·풍경'], ['사진찍기좋은곳', '사진·풍경'],
  ['포토존', '사진·풍경'], ['인생샷', '사진·풍경'],
])
const themeValue = note => themes.has(note) ? note : aliases.get(note.replace(/\s+/g, '')) ?? note
const menuNotes = notes => [...new Set(notes.map(themeValue))]

export function hasTheme(notes = [], value) {
  return menuNotes(notes).includes(value)
}

export function selectedThemeCount(notes = []) {
  return new Set(menuNotes(notes).filter(note => themes.has(note))).size
}

export function toggleTheme(notes, value) {
  if (!themes.has(value)) return { error: '목록에서 여행 테마를 선택해 주세요.' }
  notes = menuNotes(notes)
  if (notes.includes(value)) return { notes: notes.filter(note => note !== value) }
  if (selectedThemeCount(notes) >= maxSelectedThemes) return { error: '여행 테마는 최대 3개까지 선택할 수 있어요.' }
  if (notes.length >= 5) return { error: '반영한 조건에서 필요 없는 조건을 뺀 뒤 선택해 주세요.' }
  return { notes: [...notes, value] }
}

export function themeAvailable(conditions, value) {
  return conditions?.theme_options?.find(option => option.value === value)?.available !== false
}
