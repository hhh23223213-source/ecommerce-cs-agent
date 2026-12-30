import type { EligibilityDecision, MessageStatus, OrderStatus, TicketPriority, TicketStatus } from '@/types/domain'

export type PillTone = '' | 'pos' | 'neg' | 'warn' | 'accent'

export function orderStatusTone(status: OrderStatus): PillTone {
  switch (status) {
    case '运输中':
      return 'accent'
    case '已签收':
    case '已完成':
      return 'pos'
    case '待发货':
      return ''
    default:
      return ''
  }
}

export function ticketStatusTone(status: TicketStatus): PillTone {
  switch (status) {
    case '待处理':
      return 'warn'
    case '处理中':
      return 'accent'
    case '已解决':
      return 'pos'
    default:
      return ''
  }
}

export function ticketPriorityTone(priority: TicketPriority): PillTone {
  switch (priority) {
    case '紧急':
      return 'neg'
    case '高':
      return 'warn'
    default:
      return ''
  }
}

export function messageStatusTone(status: MessageStatus | undefined): PillTone {
  switch (status) {
    case '已解决':
    case '已回复':
      return 'pos'
    case '待补充信息':
      return 'warn'
    case '已创建工单':
    case '人工处理中':
      return 'accent'
    case '已转人工':
      return 'warn'
    default:
      return ''
  }
}

export function toolStatusTone(status: 'ok' | 'denied' | 'failed'): PillTone {
  return status === 'ok' ? 'pos' : 'neg'
}

export function decisionTone(decision: EligibilityDecision): PillTone {
  switch (decision) {
    case 'PRELIMINARY_ELIGIBLE':
      return 'pos'
    case 'PRELIMINARY_INELIGIBLE':
      return 'neg'
    case 'NEED_MORE_INFO':
    case 'NEED_HUMAN_REVIEW':
      return 'warn'
    default:
      return ''
  }
}
