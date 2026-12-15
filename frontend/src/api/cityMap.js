let pending
let failed = false
export function loadCityMap() {
  if (failed) return Promise.reject(new Error('지도 인증 실패'))
  if (window.google?.maps?.importLibrary) return Promise.resolve(window.google.maps)
  if (pending) return pending
  pending = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    const params = new URLSearchParams({
      key: import.meta.env.VITE_GOOGLE_MAPS_BROWSER_KEY,
      callback: 'pdaeroCityMapReady', loading: 'async', language: 'ko',
    })
    function fail() {
      clearTimeout(timeout)
      delete window.pdaeroCityMapReady
      script.remove()
      pending = null
      reject(new Error('지도 연결 실패'))
    }
    const timeout = setTimeout(fail, 15000)
    window.gm_authFailure = () => {
      failed = true
      fail()
      window.dispatchEvent(new Event('pdaero-map-auth-error'))
    }
    window.pdaeroCityMapReady = () => {
      clearTimeout(timeout)
      delete window.pdaeroCityMapReady
      resolve(window.google.maps)
    }
    script.async = true
    script.onerror = fail
    script.src = 'https://maps.googleapis.com/maps/api/js?' + params
    document.head.append(script)
  })
  return pending
}
