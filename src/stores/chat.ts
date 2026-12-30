import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import type { ChatMessage, ChatSessionState, ChoiceOption, Ticket } from '@/types/domain'
import { ApiError, api, type SendMessageBody, type SessionPayload } from '@/api'
import { useCatalogStore } from './catalog'
import { useTicketStore } from './tickets'

export type ChatMode = 'agent' | 'handoff' | 'human' | 'resolved'

interface SendOptions extends Omit<SendMessageBody, 'text'> {
  selectedChoiceLabel?: string
}

function emptySession(): ChatSessionState {
  return { ticketId: null, pending: null, readyToApply: null, pendingAction: null, contextOrderId: null }
}

function signatureOf(payload: SessionPayload): string {
  const last = payload.messages[payload.messages.length - 1]
  const ticket = payload.ticket
  return [
    payload.mode,
    payload.messages.length,
    last?.id ?? '',
    last?.content.length ?? 0,
    ticket?.status ?? '',
    ticket?.assignedTo ?? '',
    ticket?.updatedAt ?? '',
    payload.session.ticketId ?? '',
    payload.session.pending?.need ?? '',
    JSON.stringify(payload.session.readyToApply ?? null),
  ].join('|')
}

/** Local +08:00 timestamp used only for optimistic messages (server replaces it). */
function optimisticIso(): string {
  const shifted = new Date(Date.now() + 8 * 3_600_000)
  return `${shifted.toISOString().slice(0, 19)}+08:00`
}

/**
 * Consumer chat state, driven entirely by the backend chat API.
 * Messages are persisted server-side; polling keeps the thread in sync with the
 * workbench (human takeover, agent replies, resolution) without a page reload.
 */
export const useChatStore = defineStore('chat', () => {
  const catalog = useCatalogStore()
  const ticketStore = useTicketStore()

  const conversationId = ref('')
  const activeTicket = ref<Ticket | null>(null)
  const localMessages = ref<ChatMessage[]>([])
  const session = ref<ChatSessionState>(emptySession())
  const mode = ref<ChatMode>('agent')
  const isThinking = ref(false)
  const thinkingLabel = ref('正在核对订单与政策…')
  const loaded = ref(false)
  const loading = ref(false)
  const error = ref('')

  let runSeq = 0
  let lastSignature = ''
  let pollTimer: number | null = null
  let polling = false
  let sending = false

  const linkedTicket = computed<Ticket | null>(() => activeTicket.value)
  const messages = computed<ChatMessage[]>(() =>
    activeTicket.value ? activeTicket.value.messages : localMessages.value,
  )
  const canSend = computed<boolean>(() => mode.value !== 'resolved' && !isThinking.value)
  const contextOrder = computed(() => {
    const orderId = session.value.contextOrderId
    return orderId ? (catalog.findOrder(orderId) ?? null) : null
  })

  function applyPayload(payload: SessionPayload): void {
    conversationId.value = payload.conversationId
    mode.value = payload.mode
    session.value = {
      ticketId: payload.session.ticketId ?? null,
      pending: payload.session.pending ?? null,
      readyToApply: payload.session.readyToApply ?? null,
      pendingAction: payload.session.pendingAction ?? null,
      contextOrderId: payload.session.contextOrderId ?? null,
    }
    if (payload.ticket) {
      activeTicket.value = payload.ticket
      localMessages.value = []
      ticketStore.upsert(payload.ticket)
    } else {
      activeTicket.value = null
      localMessages.value = payload.messages
    }
  }

  async function ensureLoaded(force = false): Promise<void> {
    if (loaded.value && !force) return
    loading.value = true
    error.value = ''
    try {
      const payload = await api.activeChatSession()
      applyPayload(payload)
      lastSignature = signatureOf(payload)
      loaded.value = true
    } catch (err) {
      error.value = err instanceof Error ? err.message : '加载会话失败'
    } finally {
      loading.value = false
    }
  }

  async function pollOnce(): Promise<void> {
    if (!loaded.value || document.visibilityState !== 'visible' || sending || isThinking.value || polling) return
    polling = true
    try {
      const payload = await api.activeChatSession()
      if (sending || isThinking.value) return
      const signature = signatureOf(payload)
      if (signature !== lastSignature) {
        lastSignature = signature
        applyPayload(payload)
      }
    } catch {
      /* transient polling errors are ignored; the next tick retries */
    } finally {
      polling = false
    }
  }

  function startPolling(intervalMs = 4000): void {
    stopPolling()
    pollTimer = window.setInterval(() => {
      void pollOnce()
    }, intervalMs)
  }

  function stopPolling(): void {
    if (pollTimer !== null) {
      window.clearInterval(pollTimer)
      pollTimer = null
    }
  }

  function markChoicesResolved(label: string): void {
    const list = messages.value
    for (let index = list.length - 1; index >= 0; index -= 1) {
      const message = list[index]
      if (message && message.role === 'assistant' && message.choiceSet && !message.selectedChoice) {
        message.selectedChoice = label
        break
      }
    }
  }

  async function refreshQuietly(): Promise<void> {
    try {
      const payload = await api.activeChatSession()
      lastSignature = signatureOf(payload)
      applyPayload(payload)
    } catch {
      /* ignore */
    }
  }

  async function sendMessage(rawText: string, options: SendOptions = {}): Promise<boolean> {
    const text = rawText.trim()
    if (!text || !loaded.value || isThinking.value || mode.value === 'resolved') return false

    const token = ++runSeq
    markChoicesResolved(options.selectedChoiceLabel ?? text)

    // Optimistic echo so the customer sees their own message while the Agent works.
    const optimistic: ChatMessage = {
      id: `local-${Date.now().toString(36)}-${token}`,
      role: 'customer',
      at: optimisticIso(),
      content: text,
    }
    if (activeTicket.value) activeTicket.value.messages.push(optimistic)
    else localMessages.value.push(optimistic)

    const agentMode = mode.value === 'agent'
    sending = true
    if (agentMode) {
      isThinking.value = true
      thinkingLabel.value = /未激活|已激活|质量|拆封|拆了|提交|申请/.test(text)
        ? '正在按规则预判售后资格…'
        : '正在核对订单与政策…'
    }

    try {
      const payload = await api.sendChatMessage(conversationId.value, {
        text,
        ...(options.selectedChoiceLabel ? { selectedChoiceLabel: options.selectedChoiceLabel } : {}),
        ...(options.forceIntent ? { forceIntent: options.forceIntent } : {}),
        ...(options.orderId ? { orderId: options.orderId } : {}),
      })
      if (token !== runSeq) return false
      lastSignature = signatureOf(payload)
      applyPayload(payload)
      return true
    } catch (err) {
      if (token !== runSeq) return false
      const message = err instanceof Error ? err.message : '发送失败'
      if (err instanceof ApiError && err.status === 409) {
        // Conversation was resolved elsewhere (e.g. staff closed it): reload the truth.
        await refreshQuietly()
        return false
      }
      const failure: ChatMessage = {
        id: `e-${Date.now().toString(36)}-${token}`,
        role: 'assistant',
        at: optimisticIso(),
        content: `抱歉，刚才核对信息时出了点问题：${message}。请再发一次，或稍后重试。`,
        status: '待补充信息',
        intent: 'OTHER',
      }
      const list = activeTicket.value ? activeTicket.value.messages : localMessages.value
      const optimisticIndex = list.findIndex((item) => item.id === optimistic.id)
      if (optimisticIndex >= 0) list.splice(optimisticIndex, 1)
      list.push(failure)
      return false
    } finally {
      sending = false
      if (token === runSeq) isThinking.value = false
    }
  }

  function choose(option: ChoiceOption): void {
    if (isThinking.value || mode.value !== 'agent') return
    void sendMessage(option.value, { selectedChoiceLabel: option.label })
  }

  function pickOrder(orderId: string): void {
    if (isThinking.value || mode.value !== 'agent') return
    const order = catalog.findOrder(orderId)
    if (!order) return
    const action = session.value.pendingAction?.intent ?? 'ORDER_QUERY'
    const item = order.items[0]
    const label = `查看这单：${item?.shortName ?? '订单'}（${order.orderNo}）`
    void sendMessage(label, { forceIntent: action, orderId })
  }

  function quickAsk(text: string): void {
    void sendMessage(text)
  }

  async function newSession(): Promise<boolean> {
    runSeq += 1
    isThinking.value = false
    try {
      const payload = await api.newChatSession()
      lastSignature = signatureOf(payload)
      applyPayload(payload)
      loaded.value = true
      error.value = ''
      return true
    } catch (err) {
      error.value = err instanceof Error ? err.message : '新建会话失败'
      return false
    }
  }

  /** Called when the portal area reloads / resets: drop cached conversation. */
  function resetChat(): void {
    runSeq += 1
    stopPolling()
    conversationId.value = ''
    activeTicket.value = null
    localMessages.value = []
    session.value = emptySession()
    mode.value = 'agent'
    isThinking.value = false
    loading.value = false
    loaded.value = false
    error.value = ''
    lastSignature = ''
  }

  return {
    conversationId,
    activeTicket,
    localMessages,
    session,
    mode,
    linkedTicket,
    messages,
    canSend,
    isThinking,
    thinkingLabel,
    loaded,
    loading,
    error,
    contextOrder,
    ensureLoaded,
    startPolling,
    stopPolling,
    sendMessage,
    choose,
    pickOrder,
    quickAsk,
    newSession,
    resetChat,
  }
})

export type ChatStore = ReturnType<typeof useChatStore>
