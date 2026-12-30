import { apiFetch, type ApiRole } from './client'

export { ApiError, apiBaseUrl, clearTokens } from './client'
import type {
  AuditEvent,
  ChatMessage,
  ChatSessionState,
  Citation,
  Customer,
  DailyMetric,
  DocCategory,
  DocStatus,
  Intent,
  IntentMetric,
  KnowledgeDoc,
  Order,
  PolicyRule,
  Product,
  Ticket,
  ToolMetric,
} from '@/types/domain'

export interface Profile {
  id: string
  username?: string
  role: ApiRole
  name: string
  avatarText?: string
  title?: string
  team?: string
  level?: string
  customer?: Customer
}

export interface PortalBootstrap {
  profile: Profile
  products: Product[]
  orders: Order[]
  tickets: Ticket[]
  ruleVersion: string
}

export interface RetrievalMeta {
  minRelevance: number
  vectorMinSimilarity: number
  llmEnabled: boolean
  embeddingModel: string
  llmModel: string
}

export interface StaffBootstrap {
  profile: Profile
  products: Product[]
  orders: Order[]
  tickets: Ticket[]
  docs: KnowledgeDoc[]
  ruleVersion: string
  rules: PolicyRule[]
  audit: AuditEvent[]
  retrieval: RetrievalMeta
}

export interface SessionPayload {
  conversationId: string
  session: ChatSessionState
  mode: 'agent' | 'handoff' | 'human' | 'resolved'
  messages: ChatMessage[]
  ticket: Ticket | null
}

export interface SendMessageResponse extends SessionPayload {
  userMessage: ChatMessage
  assistantMessage: ChatMessage | null
  createdTicket: boolean
}

export interface SendMessageBody {
  text: string
  selectedChoiceLabel?: string
  forceIntent?: Intent
  orderId?: string
}

export interface SearchResponse {
  query: string
  threshold: number
  vectorThreshold: number
  hybrid: boolean
  hits: Citation[]
}

export interface IndexResult {
  total_chunks: number
  embedded_chunks: number
  newly_embedded: number
  embedding_model: string | null
  warning: string | null
}

export interface DocumentMutationResponse {
  document: KnowledgeDoc
  index: IndexResult | null
}

export interface AnalyticsDelta {
  consultations: number
  consultationsRatio: number
  handoffPoints: number
  autoResolvePoints: number
  tickets: number
  ticketsRatio: number
  responseSec: number
  toolSuccessPoints: number
}

export interface AnalyticsSummary {
  days: number
  startDate: string
  endDate: string
  periodLabel: string
  consultations: number
  automatedResolved: number
  handoffs: number
  ticketsCreated: number
  avgFirstResponseSec: number
  toolCalls: number
  toolFailures: number
  autoResolveRate: number
  handoffRate: number
  toolSuccessRate: number
  delta: AnalyticsDelta | null
}

export interface MetricsOverview {
  days: number
  summary: AnalyticsSummary
  trend: DailyMetric[]
  intents: IntentMetric[]
  tools: ToolMetric[]
  today: DailyMetric | null
  snapshotAt: string | null
}

export interface HealthResponse {
  status: string
  service: string
  version: string
  llm: { enabled: boolean; model: string; embeddingModel: string; endpointHost: string }
  demoAuth: boolean
  database: string
}

export interface TicketCreatePayload {
  title: string
  intent: Intent
  priority?: '普通' | '高' | '紧急'
  orderId?: string | null
  summary?: { need?: string; confirmed?: string[]; missing?: string[]; next?: string }
  handoff?: boolean
  handoffReason?: string | null
  tags?: string[]
  customerId?: string
}

export interface DocumentCreatePayload {
  title: string
  category: DocCategory
  version: string
  effectiveAt: string
  content: string
  keywords: string
  source: string
}

export const api = {
  health: () => apiFetch<HealthResponse>('/health', { auth: false }),

  bootstrapPortal: () => apiFetch<PortalBootstrap>('/bootstrap/portal', { role: 'customer' }),
  bootstrapStaff: () => apiFetch<StaffBootstrap>('/bootstrap/staff', { role: 'agent' }),

  // --- chat (customer) ---
  activeChatSession: () => apiFetch<SessionPayload>('/chat/sessions/active', { role: 'customer' }),
  newChatSession: () => apiFetch<SessionPayload>('/chat/sessions', { method: 'POST', role: 'customer' }),
  sendChatMessage: (conversationId: string, body: SendMessageBody) =>
    apiFetch<SendMessageResponse>(`/chat/sessions/${conversationId}/messages`, {
      method: 'POST',
      role: 'customer',
      body,
    }),

  // --- tickets ---
  listTickets: (role: ApiRole = 'agent') => apiFetch<{ tickets: Ticket[] }>('/tickets', { role }),
  createTicket: (payload: TicketCreatePayload, idempotencyKey: string, role: ApiRole = 'customer') =>
    apiFetch<{ ticket: Ticket; created: boolean }>('/tickets', {
      method: 'POST',
      role,
      headers: { 'Idempotency-Key': idempotencyKey },
      body: payload,
    }),
  readTicket: (ticketId: string) =>
    apiFetch<{ ticket: Ticket }>(`/tickets/${ticketId}/read`, { method: 'POST', role: 'agent' }),
  takeOverTicket: (ticketId: string) =>
    apiFetch<{ ticket: Ticket }>(`/tickets/${ticketId}/takeover`, { method: 'POST', role: 'agent' }),
  replyTicket: (ticketId: string, content: string) =>
    apiFetch<{ ticket: Ticket }>(`/tickets/${ticketId}/messages`, {
      method: 'POST',
      role: 'agent',
      body: { content },
    }),
  addTicketNote: (ticketId: string, text: string) =>
    apiFetch<{ ticket: Ticket }>(`/tickets/${ticketId}/notes`, { method: 'POST', role: 'agent', body: { text } }),
  resolveTicket: (ticketId: string) =>
    apiFetch<{ ticket: Ticket }>(`/tickets/${ticketId}/resolve`, { method: 'POST', role: 'agent' }),
  reopenTicket: (ticketId: string) =>
    apiFetch<{ ticket: Ticket }>(`/tickets/${ticketId}/reopen`, { method: 'POST', role: 'agent' }),

  // --- knowledge (admin) ---
  listDocuments: () =>
    apiFetch<{ documents: KnowledgeDoc[]; threshold: number }>('/admin/knowledge/documents', { role: 'admin' }),
  createDocument: (payload: DocumentCreatePayload) =>
    apiFetch<{ document: KnowledgeDoc }>('/admin/knowledge/documents', { method: 'POST', role: 'admin', body: payload }),
  indexDocument: (documentId: string) =>
    apiFetch<DocumentMutationResponse>(`/admin/knowledge/documents/${documentId}/index`, {
      method: 'POST',
      role: 'admin',
    }),
  updateDocumentStatus: (documentId: string, status: DocStatus) =>
    apiFetch<DocumentMutationResponse>(`/admin/knowledge/documents/${documentId}`, {
      method: 'PATCH',
      role: 'admin',
      body: { status },
    }),
  searchKnowledge: (query: string, topK = 3) =>
    apiFetch<SearchResponse>('/admin/knowledge/search', { role: 'admin', query: { q: query, top_k: topK } }),

  // --- rules / audit / metrics (admin) ---
  listRules: () => apiFetch<{ version: string; rules: PolicyRule[] }>('/admin/rules', { role: 'admin' }),
  updateRule: (ruleId: string, enabled: boolean) =>
    apiFetch<{ rule: PolicyRule; version: string; changed: boolean }>(`/admin/rules/${ruleId}`, {
      method: 'PATCH',
      role: 'admin',
      body: { enabled },
    }),
  listAudit: (query?: { kind?: string; q?: string; limit?: number }) =>
    apiFetch<{ events: AuditEvent[] }>('/admin/audit', { role: 'admin', query }),
  metricsOverview: (days: 7 | 14) =>
    apiFetch<MetricsOverview>('/admin/metrics/overview', { role: 'admin', query: { days } }),

  // --- demo utilities ---
  resetDemo: () => apiFetch<{ ok: boolean; counts: Record<string, number> }>('/admin/demo/reset', { method: 'POST', role: 'admin' }),
}
