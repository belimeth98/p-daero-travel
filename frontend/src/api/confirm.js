import { reactive } from 'vue'

// window.confirm 대신 화면 안 확인창을 쓰기 위한 공용 상태. ConfirmDialog가 App에 한 번만 배치된다.
export const confirmState = reactive({ open: false, message: '', confirmLabel: '삭제', resolve: null })

export function confirmAction(message, confirmLabel = '삭제') {
  confirmState.resolve?.(false)
  return new Promise((resolve) => Object.assign(confirmState, { open: true, message, confirmLabel, resolve }))
}

export function settleConfirm(result) {
  const resolve = confirmState.resolve
  confirmState.open = false
  confirmState.resolve = null
  resolve?.(result)
}
