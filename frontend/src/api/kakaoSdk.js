// Kakao Maps JavaScript SDK for domestic maps. The key is the public browser key, limited by domain.
let loading

export function loadKakaoMaps() {
  if (window.kakao?.maps?.Map) return Promise.resolve(window.kakao.maps)
  loading ??= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    const fail = () => {
      clearTimeout(timer)
      script.remove()
      loading = undefined
      reject(new Error('Kakao Maps failed to load'))
    }
    const timer = setTimeout(fail, 10000)
    script.src = 'https://dapi.kakao.com/v2/maps/sdk.js?' + new URLSearchParams({
      appkey: import.meta.env.VITE_KAKAO_JS_KEY, autoload: 'false',
    })
    script.onerror = fail
    script.onload = () => window.kakao.maps.load(() => {
      clearTimeout(timer)
      resolve(window.kakao.maps)
    })
    document.head.append(script)
  })
  return loading
}
