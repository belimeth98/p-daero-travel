import test from 'node:test'
import assert from 'node:assert/strict'
import { pickImages, readableImages, uploadForm } from '../src/api/postImages.js'

const file = (type = 'image/jpeg', size = 10) => ({ type, size })

test('고른 순서를 유지하고 지원하지 않는 형식과 큰 파일은 제외한다', () => {
  const first = file()
  const second = file('image/webp')
  const result = pickImages([first, file('image/gif'), file('image/png', 5 * 1024 * 1024 + 1), second], 0)
  assert.deepEqual(result.accepted, [first, second])
  assert.ok(result.problem)
})

test('기존 사진을 포함해 10장까지만 받는다', () => {
  const result = pickImages([file(), file(), file()], 8)
  assert.equal(result.accepted.length, 2)
  assert.match(result.problem, /10장/)
  assert.equal(pickImages([file()], 9).problem, '')
})

test('같은 필드 이름으로 고른 순서대로 보낸다', () => {
  const form = uploadForm([new Blob(['a']), new Blob(['bb'])])
  assert.deepEqual(form.getAll('images').map(item => item.size), [1, 2])
})

test('이름만 사진인 파일은 고를 때 뺀다', async () => {
  const png = new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10])], { type: 'image/png' })
  const text = new Blob(['not a picture'], { type: 'image/png' })
  const gif = new Blob(['GIF89a'], { type: 'image/gif' })
  const result = await readableImages([png, text, gif])
  assert.deepEqual(result.images, [png, gif])
  assert.ok(result.problem)
})
