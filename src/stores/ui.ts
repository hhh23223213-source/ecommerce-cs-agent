import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '@/api'

export interface ToastItem {
  id: number
  message: string
  tone: 'info' | 'success' | 'error'
}

let toastSeq = 0

export const useUiStore = defineStore('ui', () => {
  const toasts = ref<ToastItem[]>([])
  const mobileNavOpen = ref(false)
  const commandOpen = ref(false)
  const resetting = ref(false)

  function dismissToast(id: number): void {
    toasts.value = toasts.value.filter((toast) => toast.id !== id)
  }

  function notify(message: string, tone: ToastItem['tone'] = 'info', duration = 3600): void {
    toastSeq += 1
    const id = toastSeq
    toasts.value.push({ id, message, tone })
    window.setTimeout(() => dismissToast(id), duration)
  }

  /** Rebuild the backend database from the seed snapshot, then reload the page. */
  async function resetDemo(): Promise<void> {
    if (resetting.value) return
    resetting.value = true
    try {
      await api.resetDemo()
      mobileNavOpen.value = false
      notify('演示数据已重置为初始快照', 'success')
      window.setTimeout(() => window.location.reload(), 350)
    } catch (err) {
      notify(err instanceof Error ? err.message : '重置演示数据失败', 'error')
    } finally {
      resetting.value = false
    }
  }

  return {
    toasts,
    mobileNavOpen,
    commandOpen,
    resetting,
    notify,
    dismissToast,
    resetDemo,
  }
})
