import assert from 'node:assert/strict'
import test from 'node:test'
import { consultThemeGroups, hasTheme, selectedThemeCount, themeAvailable, toggleTheme } from '../src/api/consultThemes.js'

test('대표 여행 테마는 세 목차 아래 여덟 개이고 중복이 없다', () => {
  assert.equal(consultThemeGroups.length, 3)
  const choices = consultThemeGroups.flatMap(group => group.options)
  assert.equal(choices.length, 8)
  assert.equal(new Set(choices).size, 8)
})

test('선택과 해제는 대화로 정한 다른 조건을 유지하고 원본을 바꾸지 않는다', () => {
  const notes = ['오전은 천천히']
  assert.deepEqual(toggleTheme(notes, '사진·풍경'), { notes: ['오전은 천천히', '사진·풍경'] })
  assert.deepEqual(notes, ['오전은 천천히'])
  assert.deepEqual(toggleTheme(['오전은 천천히', '사진·풍경'], '사진·풍경'), { notes })
  assert.equal(selectedThemeCount(['사진·풍경', '사진·풍경', '오전은 천천히']), 1)
})

test('세 개 한도와 기존 조건 수 한도를 지키며 해제는 항상 가능하다', () => {
  const notes = ['사진·풍경', '문화·전시', '음식점']
  assert.match(toggleTheme(notes, '바다·해변').error, /최대 3개/)
  assert.deepEqual(toggleTheme(notes, '음식점').notes, ['사진·풍경', '문화·전시'])
  assert.match(toggleTheme(['a', 'b', 'c', 'd', 'e'], '사진·풍경').error, /필요 없는 조건/)
  assert.ok(toggleTheme([], '가나다라마바사').error)
})

test('지역 후보 없음은 서버 상태를 사용하고 예전 응답과도 호환된다', () => {
  const conditions = { theme_options: [{ value: '바다·해변', available: false }, { value: '음식점', available: true }] }
  assert.equal(themeAvailable(conditions, '바다·해변'), false)
  assert.equal(themeAvailable(conditions, '음식점'), true)
  assert.equal(themeAvailable({}, '음식점'), true)
})

test('기존 사진 취향도 선택 상태로 복원하고 테마를 바꿀 때 같은 메뉴 값으로 저장한다', () => {
  assert.equal(hasTheme(['사진 명소'], '사진·풍경'), true)
  assert.equal(selectedThemeCount(['사진명소', '포토존']), 1)
  assert.deepEqual(toggleTheme(['사진 명소', '오전은 천천히'], '음식점'),
    { notes: ['사진·풍경', '오전은 천천히', '음식점'] })
  assert.deepEqual(toggleTheme(['사진명소'], '사진·풍경'), { notes: [] })
})
