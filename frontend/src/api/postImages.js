export const MAX_POST_IMAGES = 10
const MAX_BYTES = 5 * 1024 * 1024
const TYPES = ['image/jpeg', 'image/png', 'image/webp']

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
