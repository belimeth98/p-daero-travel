export const MAX_POST_IMAGES = 10
const MAX_BYTES = 5 * 1024 * 1024
const TYPES = ['image/jpeg', 'image/png', 'image/webp']

const ascii = (bytes, from, to) => String.fromCharCode(...bytes.slice(from, to))
const isImage = (bytes) => (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff)
  || (bytes[0] === 0x89 && ascii(bytes, 1, 4) === 'PNG')
  || (ascii(bytes, 0, 4) === 'RIFF' && ascii(bytes, 8, 12) === 'WEBP')

// The type comes from the file name, so check the first bytes: a renamed text file
// would otherwise show a broken cover and fail the whole upload on save.
export async function readableImages(files) {
  const images = []
  let problem = ''
  for (const file of files) {
    let readable = !TYPES.includes(file.type) // pickImages reports other formats
    if (!readable) {
      try {
        readable = isImage(new Uint8Array(await file.slice(0, 12).arrayBuffer()))
      } catch {
        readable = false
      }
    }
    if (readable) images.push(file)
    else problem = '사진 파일이 아니거나 읽을 수 없는 파일은 뺐어요.'
  }
  return { images, problem }
}

// The server checks again; this only tells the user before uploading.
export function pickImages(files, currentCount) {
  const accepted = []
  let problem = ''
  for (const file of files) {
    if (!TYPES.includes(file.type)) problem = 'JPEG, PNG, WebP 사진만 올릴 수 있어요.'
    else if (file.size > MAX_BYTES) problem = '사진은 한 장에 5 MiB 이하여야 해요.'
    else if (currentCount + accepted.length >= MAX_POST_IMAGES) problem = `사진은 ${MAX_POST_IMAGES}장까지 올릴 수 있어요.`
    else accepted.push(file)
  }
  return { accepted, problem }
}

export function uploadForm(files) {
  const form = new FormData()
  for (const file of files) form.append('images', file)
  return form
}
