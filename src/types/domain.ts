export type CustomerId = string
export type TicketId = string
export type OrderId = string

export type ProductArt = 'earbuds' | 'kettle' | 'pillow' | 'backpack' | 'diffuser' | 'thermos'
export type ProductCategory = '数码' | '家电' | '家居' | '箱包' | '香氛'

export interface Product {
  id: string
  name: string
  shortName: string
  category: ProductCategory
  art: ProductArt
  price: number
  warrantyDays: number
}

export type OrderStatus = '待发货' | '运输中' | '已签收' | '已完成'

export interface OrderItem {
  productId: string
  name: string
  shortName: string
  art: ProductArt
  category: ProductCategory
  spec: string
  qty: number
  unitPrice: number
}

export type LogisticsStatus = '待揽收' | '运输中' | '派送中' | '已签收'

export interface LogisticsEvent {
  at: string
  text: string
  location?: string
}

export interface LogisticsInfo {
  company: string
  trackingNo: string
  status: LogisticsStatus
  events: LogisticsEvent[]
}

export type AfterSalesType = '退货' | '换货' | '退款'
export type AfterSalesStatus = '申请中' | '审核通过' | '退货运输中' | '退款处理中' | '已完成' | '已驳回'

export interface AfterSalesRecord {
  type: AfterSalesType
  status: AfterSalesStatus
  appliedAt: string
  refundAmount: number | null
  note: string
}

export interface Order {
  id: OrderId
  orderNo: string
  customerId: CustomerId
  customerName: string
  items: OrderItem[]
  shippingFee: number
  discount: number
  total: number
  status: OrderStatus
  placedAt: string
  paidAt: string | null
  signedAt: string | null
  receiverMasked: string
  addressMasked: string
  logistics: LogisticsInfo | null
  afterSales: AfterSalesRecord | null
}

export type Intent =
  | 'LOGISTICS_QUERY'
  | 'RETURN_POLICY'
  | 'REFUND_PROGRESS'
  | 'PRODUCT_QUALITY_COMPLAINT'
  | 'ORDER_QUERY'
  | 'TICKET_QUERY'
  | 'HUMAN_HANDOFF'
  | 'OTHER'

export const INTENT_LABEL: Record<Intent, string> = {
  LOGISTICS_QUERY: '物流查询',
  RETURN_POLICY: '退换货政策',
  REFUND_PROGRESS: '退款进度',
  PRODUCT_QUALITY_COMPLAINT: '质量投诉',
  ORDER_QUERY: '订单查询',
  TICKET_QUERY: '工单进度',
  HUMAN_HANDOFF: '转人工',
  OTHER: '其他',
}

export type MessageStatus =
  | '已解决'
  | '待补充信息'
  | '已创建工单'
  | '已转人工'
  | '人工处理中'
  | '已回复'

export type EligibilityDecision =
  | 'PRELIMINARY_ELIGIBLE'
  | 'PRELIMINARY_INELIGIBLE'
  | 'NEED_MORE_INFO'
  | 'NEED_HUMAN_REVIEW'

export const DECISION_LABEL: Record<EligibilityDecision, string> = {
  PRELIMINARY_ELIGIBLE: '初步符合',
  PRELIMINARY_INELIGIBLE: '初步不符合',
  NEED_MORE_INFO: '需补充信息',
  NEED_HUMAN_REVIEW: '需人工审核',
}

export const AFTER_SALES_TYPE_LABEL: Record<AfterSalesType, string> = {
  退货: '退货',
  换货: '换货',
  退款: '退款',
}

export interface EligibilityResult {
  decision: EligibilityDecision
  eligible: boolean | null
  reasonCodes: string[]
  explanation: string
  ruleVersion: string
  ruleCodes: string[]
  checkedAt: string
}

export type ChoiceSetId = 'activation' | 'sealed' | 'after-sales' | 'review' | 'accept-handoff'

export interface ChoiceOption {
  id: string
  label: string
  value: string
  primary?: boolean
}

export type ToolName =
  | 'get_my_orders'
  | 'get_order_detail'
  | 'get_logistics'
  | 'search_policy'
  | 'check_after_sales_eligibility'
  | 'create_after_sales_ticket'
  | 'get_ticket_status'
  | 'handoff_to_human'
  | 'llm_generate'

export interface ToolTrace {
  id: string
  tool: ToolName
  label: string
  input: string
  output: string
  status: 'ok' | 'denied' | 'failed'
  durationMs: number
  at: string
  risk: '低' | '中'
}

export interface Citation {
  docId: string
  docTitle: string
  chunkId: string
  section: string
  version: string
  snippet: string
  score: number
  effectiveAt: string
}

export type MessageBlock =
  | { type: 'orders'; orderIds: OrderId[]; note?: string }
  | { type: 'order'; orderId: OrderId }
  | { type: 'logistics'; orderId: OrderId }
  | { type: 'eligibility'; orderId: OrderId; afterSalesType: AfterSalesType; result: EligibilityResult }
  | {
      type: 'ticket'
      ticketNo: string
      title: string
      status: TicketStatus
      priority: Priority
      orderId?: OrderId
    }
  | { type: 'handoff'; ticketNo: string; reason: string; position: number; etaMinutes: number }
  | { type: 'choices'; prompt: string; options: ChoiceOption[] }

export interface ChatMessage {
  id: string
  role: 'customer' | 'assistant' | 'agent' | 'system'
  content: string
  at: string
  status?: MessageStatus
  intent?: Intent
  blocks?: MessageBlock[]
  citations?: Citation[]
  traces?: ToolTrace[]
  choiceSet?: ChoiceSetId
  selectedChoice?: string
  authorName?: string
}

export type TicketStatus = '待处理' | '处理中' | '已解决'
export type Priority = '普通' | '高' | '紧急'
export type TicketPriority = Priority

export interface TicketSummary {
  need: string
  confirmed: string[]
  missing: string[]
  next: string
}

export interface InternalNote {
  id: string
  author: string
  at: string
  text: string
}

export interface Ticket {
  id: TicketId
  ticketNo: string
  customerId: CustomerId
  customerName: string
  customerTint: string
  title: string
  intent: Intent
  priority: Priority
  status: TicketStatus
  channel: '在线客服'
  createdAt: string
  updatedAt: string
  assignedTo: string | null
  handoff: boolean
  handoffReason: string | null
  unread: boolean
  orderId: OrderId | null
  summary: TicketSummary
  messages: ChatMessage[]
  traces: ToolTrace[]
  citations: Citation[]
  eligibility: (EligibilityResult & { orderId: OrderId; afterSalesType: AfterSalesType }) | null
  notes: InternalNote[]
  tags: string[]
  slaDueAt: string
  resolvedAt: string | null
  idempotencyKey?: string
  origin?: 'seed' | 'chat' | 'workbench'
}

export interface PendingEligibility {
  orderId: OrderId
  afterSalesType: AfterSalesType
  need: 'activation' | 'sealed'
}

export interface ReadyToApply {
  orderId: OrderId
  afterSalesType: AfterSalesType
}

export interface PendingAction {
  intent: 'LOGISTICS_QUERY' | 'RETURN_POLICY' | 'REFUND_PROGRESS' | 'PRODUCT_QUALITY_COMPLAINT'
}

export interface ChatSessionState {
  ticketId: TicketId | null
  pending: PendingEligibility | null
  readyToApply: ReadyToApply | null
  pendingAction: PendingAction | null
  contextOrderId: OrderId | null
}

export type DocStatus = '已生效' | '索引中' | '草稿' | '已停用'
export type DocCategory = '退换货' | '数码' | '家电' | '物流' | '退款' | '活动'

export interface KnowledgeSection {
  id: string
  heading: string
  text: string
  terms: string[]
  embedded?: boolean
  embeddedAt?: string | null
}

export interface KnowledgeDoc {
  id: string
  title: string
  category: DocCategory
  version: string
  status: DocStatus
  effectiveAt: string
  updatedAt: string
  owner: string
  source: string
  usageCount: number
  sections: KnowledgeSection[]
}

export interface PolicyRule {
  id: string
  code: string
  title: string
  category: PolicyRuleCategory
  when: string
  result: string
  version: string
  enabled: boolean
  updatedAt: string
  updatedBy: string
}

export type PolicyRuleCategory = '时效' | '数码' | '香氛' | '质量' | '物流' | '退款' | '活动'

export interface Customer {
  id: CustomerId
  name: string
  tint: string
  avatarText: string
  phoneMasked: string
  level: string
}

export interface StaffUser {
  id: string
  name: string
  role: string
  team: string
  avatarText: string
}

export interface DemoUser {
  id: CustomerId
  name: string
  level: string
}

export interface DailyMetric {
  date: string
  label: string
  consultations: number
  automatedResolved: number
  handoffs: number
  ticketsCreated: number
  avgFirstResponseSec: number
  toolCalls: number
  toolFailures: number
}

export interface IntentMetric {
  intent: Intent
  consultations: number
  handoffs: number
  avgResponseSec: number
}

export interface ToolMetric {
  tool: ToolName
  calls: number
  failures: number
  avgDurationMs: number
}

export type AuditStatus = '成功' | '已拒绝' | '失败'
export type AuditKind = 'tool' | 'security' | 'handoff'

export interface AuditEvent {
  id: string
  at: string
  actor: string
  tool: string
  target: string
  summary: string
  status: AuditStatus
  durationMs: number
  risk: '低' | '中' | '高'
  kind: AuditKind
}
