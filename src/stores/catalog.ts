import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import type {
  AuditEvent,
  DocCategory,
  DocStatus,
  KnowledgeDoc,
  Order,
  PolicyRule,
  Product,
} from '@/types/domain'
import { api, type IndexResult, type MetricsOverview, type Profile, type RetrievalMeta } from '@/api'
import { useTicketStore } from './tickets'

export interface NewDocInput {
  title: string
  category: DocCategory
  version: string
  effectiveAt: string
  content: string
  keywords: string
  source: string
}

export type StoreArea = 'portal' | 'staff'

/**
 * Current area's catalogue snapshot, loaded from the backend bootstrap endpoints.
 * Portal and staff never stay loaded at the same time: switching areas clears the
 * previous area's data first so staff-only rows can never flash in the portal UI.
 */
export const useCatalogStore = defineStore('catalog', () => {
  const ticketStore = useTicketStore()

  const area = ref<StoreArea | null>(null)
  const loading = ref(false)
  const ready = ref(false)
  const error = ref('')

  const profile = ref<Profile | null>(null)
  const products = ref<Product[]>([])
  const orders = ref<Order[]>([])
  const docs = ref<KnowledgeDoc[]>([])
  const rules = ref<PolicyRule[]>([])
  const ruleVersion = ref('policy-2026.12')
  const auditEvents = ref<AuditEvent[]>([])
  const retrieval = ref<RetrievalMeta | null>(null)
  const metrics = ref<Partial<Record<7 | 14, MetricsOverview>>>({})
  const metricsLoading = ref(false)

  let inflight: Promise<void> | null = null
  let inflightArea: StoreArea | null = null

  const auditSorted = computed<AuditEvent[]>(() =>
    auditEvents.value.slice().sort((a, b) => b.at.localeCompare(a.at)),
  )

  const effectiveChunkCount = computed<number>(() =>
    docs.value.filter((doc) => doc.status === '已生效').reduce((sum, doc) => sum + doc.sections.length, 0),
  )

  function clearArea(next: StoreArea): void {
    area.value = next
    ready.value = false
    error.value = ''
    profile.value = null
    products.value = []
    orders.value = []
    docs.value = []
    rules.value = []
    auditEvents.value = []
    retrieval.value = null
    metrics.value = {}
    metricsLoading.value = false
    ticketStore.reset()
  }

  async function load(target: StoreArea, force = false): Promise<void> {
    if (!force && ready.value && area.value === target && !error.value) return
    if (inflight && inflightArea === target && !force) return inflight
    clearArea(target)
    loading.value = true
    inflightArea = target
    inflight = (async () => {
      try {
        if (target === 'portal') {
          const data = await api.bootstrapPortal()
          profile.value = data.profile
          products.value = data.products
          orders.value = data.orders
          ruleVersion.value = data.ruleVersion
          ticketStore.setAll(data.tickets, 'portal')
        } else {
          const data = await api.bootstrapStaff()
          profile.value = data.profile
          products.value = data.products
          orders.value = data.orders
          docs.value = data.docs
          rules.value = data.rules
          ruleVersion.value = data.ruleVersion
          auditEvents.value = data.audit
          retrieval.value = data.retrieval
          ticketStore.setAll(data.tickets, 'staff')
        }
        ready.value = true
      } catch (err) {
        error.value = err instanceof Error ? err.message : '加载数据失败'
      } finally {
        loading.value = false
        inflight = null
        inflightArea = null
      }
    })()
    return inflight
  }

  const ensurePortal = (force = false): Promise<void> => load('portal', force)
  const ensureStaff = (force = false): Promise<void> => load('staff', force)
  const retry = (): Promise<void> => load(area.value ?? 'portal', true)

  function findOrder(orderId: string): Order | undefined {
    return orders.value.find((order) => order.id === orderId)
  }

  function orderByNo(orderNo: string): Order | undefined {
    return orders.value.find((order) => order.orderNo === orderNo)
  }

  function customerOrders(customerId: string): Order[] {
    return orders.value.filter((order) => order.customerId === customerId)
  }

  function docById(docId: string): KnowledgeDoc | undefined {
    return docs.value.find((doc) => doc.id === docId)
  }

  function replaceDoc(next: KnowledgeDoc): void {
    const index = docs.value.findIndex((doc) => doc.id === next.id)
    if (index >= 0) {
      const copy = docs.value.slice()
      copy[index] = next
      docs.value = copy
    } else {
      docs.value = [next, ...docs.value]
    }
  }

  async function addDoc(input: NewDocInput): Promise<KnowledgeDoc> {
    const response = await api.createDocument({
      title: input.title,
      category: input.category,
      version: input.version,
      effectiveAt: input.effectiveAt,
      content: input.content,
      keywords: input.keywords,
      source: input.source,
    })
    docs.value = [response.document, ...docs.value]
    return response.document
  }

  async function setDocStatus(
    docId: string,
    status: DocStatus,
  ): Promise<{ document: KnowledgeDoc; index: IndexResult | null }> {
    const response = await api.updateDocumentStatus(docId, status)
    replaceDoc(response.document)
    return response
  }

  async function toggleRule(ruleId: string): Promise<boolean> {
    const current = rules.value.find((rule) => rule.id === ruleId || rule.code === ruleId)
    if (!current) throw new Error('规则不存在')
    const response = await api.updateRule(current.id, !current.enabled)
    rules.value = rules.value.map((rule) => (rule.id === response.rule.id ? response.rule : rule))
    return response.rule.enabled
  }

  async function refreshAudit(): Promise<void> {
    if (area.value !== 'staff') return
    const response = await api.listAudit()
    auditEvents.value = response.events
  }

  const metricsJobs = new Map<number, Promise<void>>()

  async function ensureMetrics(days: 7 | 14, force = false): Promise<void> {
    if (!force && metrics.value[days]) return
    const existing = metricsJobs.get(days)
    if (existing && !force) return existing
    const job = (async () => {
      metricsLoading.value = true
      try {
        const data = await api.metricsOverview(days)
        metrics.value = { ...metrics.value, [days]: data }
      } finally {
        metricsLoading.value = false
      }
    })().finally(() => metricsJobs.delete(days))
    metricsJobs.set(days, job)
    return job
  }

  return {
    area,
    loading,
    ready,
    error,
    profile,
    products,
    orders,
    docs,
    rules,
    ruleVersion,
    auditEvents,
    auditSorted,
    retrieval,
    metrics,
    metricsLoading,
    effectiveChunkCount,
    ensurePortal,
    ensureStaff,
    retry,
    findOrder,
    orderByNo,
    customerOrders,
    docById,
    addDoc,
    setDocStatus,
    toggleRule,
    refreshAudit,
    ensureMetrics,
  }
})

export type CatalogStore = ReturnType<typeof useCatalogStore>
