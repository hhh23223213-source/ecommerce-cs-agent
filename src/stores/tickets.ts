import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import type { Ticket } from '@/types/domain'
import { api } from '@/api'
import type { StoreArea } from './catalog'

/**
 * Tickets for the current area (portal: own tickets · staff: whole queue).
 * Every mutation goes through the API and replaces the ticket with the server copy.
 */
export const useTicketStore = defineStore('tickets', () => {
  const tickets = ref<Ticket[]>([])
  const area = ref<StoreArea>('portal')
  const activeTicketId = ref<string>('')
  const refreshing = ref(false)
  let generation = 0

  const activeTicket = computed<Ticket | null>(
    () => tickets.value.find((ticket) => ticket.id === activeTicketId.value) ?? null,
  )
  const openCount = computed<number>(() => tickets.value.filter((ticket) => ticket.status !== '已解决').length)
  const waitingCount = computed<number>(() => tickets.value.filter((ticket) => ticket.status === '待处理').length)
  const processingCount = computed<number>(() => tickets.value.filter((ticket) => ticket.status === '处理中').length)
  const resolvedCount = computed<number>(() => tickets.value.filter((ticket) => ticket.status === '已解决').length)

  function sortTickets(list: Ticket[]): Ticket[] {
    return list.slice().sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
  }

  function setAll(list: Ticket[], nextArea: StoreArea): void {
    generation += 1
    area.value = nextArea
    tickets.value = sortTickets(list)
    if (nextArea === 'staff') {
      if (!tickets.value.some((ticket) => ticket.id === activeTicketId.value)) {
        const preferred =
          tickets.value.find((ticket) => ticket.id === 'tk-013') ??
          tickets.value.find((ticket) => ticket.status !== '已解决') ??
          tickets.value[0]
        activeTicketId.value = preferred?.id ?? ''
      }
    } else {
      activeTicketId.value = ''
    }
  }

  function reset(): void {
    generation += 1
    tickets.value = []
    activeTicketId.value = ''
    refreshing.value = false
  }

  function upsert(ticket: Ticket): void {
    const index = tickets.value.findIndex((item) => item.id === ticket.id)
    if (index >= 0) {
      const copy = tickets.value.slice()
      copy[index] = ticket
      tickets.value = copy
    } else {
      tickets.value = [ticket, ...tickets.value]
    }
  }

  function byId(ticketId: string): Ticket | null {
    return tickets.value.find((ticket) => ticket.id === ticketId) ?? null
  }

  function byNo(ticketNo: string): Ticket | null {
    return tickets.value.find((ticket) => ticket.ticketNo === ticketNo) ?? null
  }

  function ticketsOfCustomer(customerId: string): Ticket[] {
    return sortTickets(tickets.value.filter((ticket) => ticket.customerId === customerId))
  }

  async function refreshStaff(): Promise<void> {
    if (area.value !== 'staff' || refreshing.value) return
    const token = generation
    refreshing.value = true
    try {
      const response = await api.listTickets('agent')
      if (token !== generation || area.value !== 'staff') return
      tickets.value = sortTickets(response.tickets)
      if (!tickets.value.some((ticket) => ticket.id === activeTicketId.value)) {
        activeTicketId.value = tickets.value[0]?.id ?? ''
      }
    } catch {
      /* polling failures stay silent; explicit actions surface their own errors */
    } finally {
      if (token === generation) refreshing.value = false
    }
  }

  function selectTicket(ticketId: string): void {
    const ticket = byId(ticketId)
    if (!ticket) return
    activeTicketId.value = ticketId
    if (ticket.unread && area.value === 'staff') {
      ticket.unread = false
      void api
        .readTicket(ticketId)
        .then((response) => {
          if (area.value === 'staff' && byId(ticketId)) upsert(response.ticket)
        })
        .catch(() => {
          /* read receipts are best-effort */
        })
    }
  }

  function markUnread(ticketId: string, unread = true): void {
    const ticket = byId(ticketId)
    if (ticket) ticket.unread = unread
  }

  async function takeOver(ticketId: string): Promise<Ticket> {
    const response = await api.takeOverTicket(ticketId)
    upsert(response.ticket)
    return response.ticket
  }

  async function replyAsAgent(ticketId: string, content: string): Promise<Ticket> {
    const response = await api.replyTicket(ticketId, content)
    upsert(response.ticket)
    return response.ticket
  }

  async function addNote(ticketId: string, text: string): Promise<Ticket> {
    const response = await api.addTicketNote(ticketId, text)
    upsert(response.ticket)
    return response.ticket
  }

  async function resolveTicket(ticketId: string): Promise<Ticket> {
    const response = await api.resolveTicket(ticketId)
    upsert(response.ticket)
    return response.ticket
  }

  async function reopenTicket(ticketId: string): Promise<Ticket> {
    const response = await api.reopenTicket(ticketId)
    upsert(response.ticket)
    return response.ticket
  }

  return {
    tickets,
    area,
    activeTicketId,
    activeTicket,
    openCount,
    waitingCount,
    processingCount,
    resolvedCount,
    refreshing,
    setAll,
    reset,
    upsert,
    byId,
    byNo,
    ticketsOfCustomer,
    refreshStaff,
    selectTicket,
    markUnread,
    takeOver,
    replyAsAgent,
    addNote,
    resolveTicket,
    reopenTicket,
  }
})

export type TicketStore = ReturnType<typeof useTicketStore>
