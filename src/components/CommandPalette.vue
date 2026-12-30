<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter, type RouteLocationRaw } from 'vue-router'
import { BookOpenText, FileText, LayoutDashboard, MessagesSquare, ReceiptText, Scale, Search, Store, X } from '@lucide/vue'
import { useUiStore } from '@/stores/ui'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import { CURRENT_CUSTOMER_ID } from '@/domain/constants'

interface PaletteItem {
  id: string
  label: string
  meta: string
  to: RouteLocationRaw
  icon: typeof FileText
}

interface PaletteSection {
  key: string
  title: string
  items: PaletteItem[]
}

const ui = useUiStore()
const catalog = useCatalogStore()
const tickets = useTicketStore()
const router = useRouter()

const query = ref('')
const activeIndex = ref(0)
const inputEl = ref<HTMLInputElement | null>(null)

const pages: Array<{ id: string; label: string; meta: string; to: string; keywords: string; icon: typeof FileText }> = [
  { id: 'page-workbench', label: '会话工作台', meta: '客服队列、对话与上下文', to: '/workbench', keywords: 'workbench 工单 会话 客服', icon: MessagesSquare },
  { id: 'page-dashboard', label: '数据看板', meta: '咨询量、转人工率与工具健康', to: '/admin', keywords: 'dashboard 运营 指标 统计', icon: LayoutDashboard },
  { id: 'page-knowledge', label: '知识库', meta: '政策文档、版本与切片', to: '/admin/knowledge', keywords: 'knowledge 文档 政策 rag', icon: BookOpenText },
  { id: 'page-rules', label: '售后规则', meta: '确定性资格预判与开关', to: '/admin/rules', keywords: 'rules 规则 资格 引擎', icon: Scale },
  { id: 'page-audit', label: '工具审计', meta: '工具调用轨迹与安全拦截', to: '/admin/audit', keywords: 'audit 审计 日志 安全', icon: FileText },
  { id: 'page-portal', label: '顾客端 · 在线售后', meta: '林知夏的消费者对话入口', to: '/portal/chat', keywords: 'portal 顾客 消费者 聊天', icon: Store },
]

const sections = computed<PaletteSection[]>(() => {
  const q = query.value.trim().toLowerCase()
  const has = (...fields: string[]): boolean => !q || fields.some((field) => field.toLowerCase().includes(q))
  const out: PaletteSection[] = []

  const pageItems = pages
    .filter((page) => has(page.label, page.meta, page.keywords))
    .map<PaletteItem>((page) => ({ id: page.id, label: page.label, meta: page.meta, to: page.to, icon: page.icon }))
  if (pageItems.length > 0) out.push({ key: 'pages', title: '页面', items: pageItems })

  if (q) {
    const ticketItems = tickets.tickets
      .filter((ticket) => has(ticket.ticketNo, ticket.title, ticket.customerName, ticket.status))
      .slice(0, 4)
      .map<PaletteItem>((ticket) => ({
        id: `ticket-${ticket.id}`,
        label: `${ticket.ticketNo} · ${ticket.title}`,
        meta: `${ticket.customerName} · ${ticket.status}`,
        to: { path: '/workbench', query: { ticket: ticket.id } },
        icon: MessagesSquare,
      }))
    if (ticketItems.length > 0) out.push({ key: 'tickets', title: '工单', items: ticketItems })

    const orderItems = catalog
      .customerOrders(CURRENT_CUSTOMER_ID)
      .filter((order) => has(order.orderNo, order.items.map((item) => item.name).join(' '), order.status))
      .slice(0, 4)
      .map<PaletteItem>((order) => ({
        id: `order-${order.id}`,
        label: `${order.orderNo} · ${order.items[0]?.shortName ?? '订单'}`,
        meta: `我的订单 · ${order.status}`,
        to: { path: '/portal/orders', query: { order: order.id } },
        icon: ReceiptText,
      }))
    if (orderItems.length > 0) out.push({ key: 'orders', title: '订单', items: orderItems })

    const docItems = catalog.docs
      .filter((doc) => has(doc.title, doc.category, doc.version, doc.status))
      .slice(0, 4)
      .map<PaletteItem>((doc) => ({
        id: `doc-${doc.id}`,
        label: doc.title,
        meta: `${doc.category} · ${doc.version} · ${doc.status}`,
        to: { path: '/admin/knowledge', query: { doc: doc.id } },
        icon: BookOpenText,
      }))
    if (docItems.length > 0) out.push({ key: 'docs', title: '知识文档', items: docItems })

    const ruleItems = catalog.rules
      .filter((rule) => has(rule.code, rule.title, rule.category))
      .slice(0, 4)
      .map<PaletteItem>((rule) => ({
        id: `rule-${rule.id}`,
        label: `${rule.code} · ${rule.title}`,
        meta: `${rule.category} · ${rule.enabled ? '已启用' : '已停用'}`,
        to: { path: '/admin/rules', query: { rule: rule.id } },
        icon: Scale,
      }))
    if (ruleItems.length > 0) out.push({ key: 'rules', title: '售后规则', items: ruleItems })
  }

  return out
})

const flatItems = computed<PaletteItem[]>(() => sections.value.flatMap((section) => section.items))
const itemIndex = (item: PaletteItem): number => flatItems.value.findIndex((entry) => entry.id === item.id)

function close(): void {
  ui.commandOpen = false
}

function go(item: PaletteItem | undefined): void {
  if (!item) return
  close()
  void router.push(item.to)
}

function onKeydown(event: KeyboardEvent): void {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    ui.commandOpen = !ui.commandOpen
    return
  }
  if (!ui.commandOpen) return
  const count = flatItems.value.length
  if (event.key === 'Escape') {
    event.preventDefault()
    close()
  } else if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (count > 0) activeIndex.value = (activeIndex.value + 1) % count
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (count > 0) activeIndex.value = (activeIndex.value - 1 + count) % count
  } else if (event.key === 'Enter') {
    event.preventDefault()
    go(flatItems.value[activeIndex.value])
  }
}

watch(query, () => {
  activeIndex.value = 0
})

watch(
  () => ui.commandOpen,
  (isOpen) => {
    if (isOpen) {
      query.value = ''
      activeIndex.value = 0
      void nextTick(() => inputEl.value?.focus())
    }
  },
)

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <Teleport to="body">
    <div v-if="ui.commandOpen" class="palette-backdrop" @mousedown.self="close">
      <section class="palette" role="dialog" aria-modal="true" aria-label="全局搜索">
        <div class="palette-input">
          <Search :size="17" aria-hidden="true" />
          <input
            ref="inputEl"
            v-model="query"
            type="search"
            placeholder="搜索工单、订单号、文档、规则或页面…"
            aria-label="搜索工单、订单号、文档、规则或页面"
            autocomplete="off"
          />
          <button type="button" class="icon-btn sm" aria-label="关闭搜索" @click="close">
            <X />
          </button>
        </div>
        <div class="palette-body">
          <template v-for="section in sections" :key="section.key">
            <p class="palette-group">{{ section.title }}</p>
            <button
              v-for="item in section.items"
              :key="item.id"
              type="button"
              class="palette-item"
              :class="{ active: itemIndex(item) === activeIndex }"
              @mouseenter="activeIndex = itemIndex(item)"
              @click="go(item)"
            >
              <component :is="item.icon" :size="16" :stroke-width="1.6" aria-hidden="true" />
              <span class="palette-copy">
                <span class="palette-label">{{ item.label }}</span>
                <span class="palette-meta">{{ item.meta }}</span>
              </span>
              <span class="palette-enter" aria-hidden="true">打开</span>
            </button>
          </template>
          <p v-if="flatItems.length === 0" class="palette-empty">
            没有找到「{{ query }}」相关的工单、订单、文档或页面。
          </p>
        </div>
        <footer class="palette-foot">
          <span><kbd class="kbd">↑</kbd> <kbd class="kbd">↓</kbd> 选择</span>
          <span><kbd class="kbd">Enter</kbd> 打开</span>
          <span><kbd class="kbd">Esc</kbd> 关闭</span>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.palette-backdrop {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 12vh 16px 24px;
  background: rgba(16, 24, 40, 0.4);
}

.palette {
  width: min(620px, 100%);
  max-height: 72svh;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--surface);
  box-shadow: 0 24px 64px rgba(16, 24, 40, 0.24);
}

.palette-input {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 12px 12px 16px;
  border-bottom: 1px solid var(--rule);
  color: var(--faint);
}

.palette-input input {
  flex: 1;
  min-width: 0;
  height: 32px;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--text);
  font-size: 15px;
}

.palette-input input::placeholder {
  color: var(--faint);
}

.palette-body {
  padding: 8px;
  overflow-y: auto;
}

.palette-group {
  padding: 10px 10px 4px;
  color: var(--faint);
  font-size: 12px;
}

.palette-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text);
  text-align: left;
}

.palette-item.active {
  background: var(--active);
}

.palette-item > svg {
  flex: none;
  color: var(--muted);
}

.palette-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 1px;
}

.palette-label {
  overflow: hidden;
  font-size: 13px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.palette-meta {
  overflow: hidden;
  color: var(--faint);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.palette-enter {
  flex: none;
  color: var(--faint);
  font-size: 12px;
  opacity: 0;
}

.palette-item.active .palette-enter {
  opacity: 1;
}

.palette-empty {
  padding: 26px 14px;
  color: var(--muted);
  font-size: 13px;
  text-align: center;
}

.palette-foot {
  display: flex;
  gap: 16px;
  padding: 10px 16px;
  border-top: 1px solid var(--rule);
  background: var(--raised);
  color: var(--faint);
  font-size: 12px;
}

.palette-foot span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
</style>
