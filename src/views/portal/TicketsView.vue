<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ChevronRight, MessageSquareText } from '@lucide/vue'
import MessageItem from '@/components/chat/MessageItem.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useTicketStore } from '@/stores/tickets'
import { useChatStore } from '@/stores/chat'
import type { Ticket } from '@/types/domain'
import { INTENT_LABEL } from '@/types/domain'
import { CURRENT_CUSTOMER_ID, CURRENT_CUSTOMER_NAME } from '@/domain/constants'
import { dateTimeOf, relativeFromNow } from '@/domain/format'
import { ticketPriorityTone, ticketStatusTone } from '@/domain/display'

type FilterKey = 'all' | 'open' | 'resolved'

const route = useRoute()
const router = useRouter()
const ticketStore = useTicketStore()
const chat = useChatStore()

const filter = ref<FilterKey>('all')
const selectedId = ref('')
const detailEl = ref<HTMLElement | null>(null)

const myTickets = computed<Ticket[]>(() => ticketStore.ticketsOfCustomer(CURRENT_CUSTOMER_ID))

const filters = computed<Array<{ key: FilterKey; label: string; count: number }>>(() => [
  { key: 'all', label: '全部', count: myTickets.value.length },
  { key: 'open', label: '进行中', count: myTickets.value.filter((ticket) => ticket.status !== '已解决').length },
  { key: 'resolved', label: '已解决', count: myTickets.value.filter((ticket) => ticket.status === '已解决').length },
])

const filteredTickets = computed<Ticket[]>(() => {
  if (filter.value === 'open') return myTickets.value.filter((ticket) => ticket.status !== '已解决')
  if (filter.value === 'resolved') return myTickets.value.filter((ticket) => ticket.status === '已解决')
  return myTickets.value
})

const selectedTicket = computed<Ticket | null>(
  () => myTickets.value.find((ticket) => ticket.id === selectedId.value) ?? null,
)

const linkedToChat = computed(() => Boolean(selectedTicket.value && chat.session.ticketId === selectedTicket.value.id))

function selectFilter(key: FilterKey): void {
  filter.value = key
  if (!filteredTickets.value.some((ticket) => ticket.id === selectedId.value)) {
    const first = filteredTickets.value[0]
    if (first) selectTicket(first.id, false)
  }
}

function selectTicket(ticketId: string, shouldScroll = true): void {
  selectedId.value = ticketId
  if (route.query.ticket !== ticketId) {
    void router.replace({ path: '/portal/tickets', query: { ticket: ticketId } })
  }
  if (shouldScroll && typeof window !== 'undefined' && window.innerWidth <= 960) {
    void nextTick(() => detailEl.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }
}

function syncFromQuery(): void {
  const value = route.query.ticket
  const wanted = typeof value === 'string' ? value : null
  if (wanted && myTickets.value.some((ticket) => ticket.id === wanted)) {
    selectedId.value = wanted
    if (filter.value !== 'all' && !filteredTickets.value.some((ticket) => ticket.id === wanted)) {
      filter.value = 'all'
    }
    return
  }
  if (!filteredTickets.value.some((ticket) => ticket.id === selectedId.value)) {
    selectedId.value = filteredTickets.value[0]?.id ?? ''
  }
}

watch(
  () => [route.query.ticket, myTickets.value.length],
  () => syncFromQuery(),
  { immediate: true },
)
</script>

<template>
  <section class="tickets-view" aria-labelledby="tickets-title">
    <header class="page-head">
      <div>
        <h1 id="tickets-title">我的工单</h1>
        <p class="page-sub">{{ CURRENT_CUSTOMER_NAME }}的 {{ myTickets.length }} 张工单 · 仅展示本人账号数据</p>
      </div>
      <RouterLink to="/portal/chat" class="btn">
        <MessageSquareText :size="15" aria-hidden="true" />
        咨询在线售后
      </RouterLink>
    </header>

    <div class="tickets-grid">
      <section class="tickets-panel" aria-label="工单列表">
        <div class="tabs ticket-tabs" role="tablist" aria-label="工单状态筛选">
          <button
            v-for="item in filters"
            :key="item.key"
            type="button"
            class="tab"
            role="tab"
            :aria-selected="filter === item.key"
            @click="selectFilter(item.key)"
          >
            {{ item.label }}
            <span class="tab-count">{{ item.count }}</span>
          </button>
        </div>

        <ul v-if="filteredTickets.length > 0" class="ticket-list">
          <li v-for="ticket in filteredTickets" :key="ticket.id">
            <button
              type="button"
              class="ticket-row"
              :class="{ selected: ticket.id === selectedId }"
              :aria-pressed="ticket.id === selectedId"
              @click="selectTicket(ticket.id)"
            >
              <div class="ticket-row-top">
                <code class="ticket-no">{{ ticket.ticketNo }}</code>
                <span class="ticket-time">{{ relativeFromNow(ticket.updatedAt) }}</span>
              </div>
              <strong class="ticket-title">{{ ticket.title }}</strong>
              <div class="ticket-row-foot">
                <span class="pill sm" :class="ticketStatusTone(ticket.status)">{{ ticket.status }}</span>
                <span v-if="ticket.priority !== '普通'" class="pill sm" :class="ticketPriorityTone(ticket.priority)">
                  {{ ticket.priority }}优先级
                </span>
                <span class="ticket-kind">{{ INTENT_LABEL[ticket.intent] }}</span>
                <ChevronRight :size="15" class="ticket-chevron" aria-hidden="true" />
              </div>
            </button>
          </li>
        </ul>
        <EmptyState
          v-else
          title="这里还没有工单"
          description="需要人工核验、退款催办或转人工时，工单会出现在这里。"
        />
      </section>

      <aside ref="detailEl" class="ticket-detail" aria-label="工单详情">
        <template v-if="selectedTicket">
          <header class="detail-head">
            <div class="detail-heading">
              <span class="detail-kicker">工单 {{ selectedTicket.ticketNo }}</span>
              <h2>{{ selectedTicket.title }}</h2>
            </div>
            <span class="pill" :class="ticketStatusTone(selectedTicket.status)">{{ selectedTicket.status }}</span>
          </header>

          <dl class="kv meta-grid">
            <div class="kv-row">
              <dt>提交时间</dt>
              <dd>{{ dateTimeOf(selectedTicket.createdAt) }}</dd>
            </div>
            <div class="kv-row">
              <dt>最近更新</dt>
              <dd>{{ dateTimeOf(selectedTicket.updatedAt) }}</dd>
            </div>
            <div class="kv-row">
              <dt>处理人</dt>
              <dd>{{ selectedTicket.assignedTo ?? '待分配' }}</dd>
            </div>
            <div class="kv-row">
              <dt>问题类型</dt>
              <dd>{{ INTENT_LABEL[selectedTicket.intent] }}</dd>
            </div>
          </dl>

          <section class="summary-box" aria-labelledby="summary-title">
            <h3 id="summary-title">处理摘要</h3>
            <div class="summary-grid">
              <div class="summary-item">
                <span class="summary-label">你的诉求</span>
                <p>{{ selectedTicket.summary.need }}</p>
              </div>
              <div class="summary-item">
                <span class="summary-label">已确认</span>
                <ul class="summary-list">
                  <li v-for="line in selectedTicket.summary.confirmed" :key="line">{{ line }}</li>
                </ul>
              </div>
              <div v-if="selectedTicket.summary.missing.length > 0" class="summary-item">
                <span class="summary-label">待补充</span>
                <ul class="summary-list">
                  <li v-for="line in selectedTicket.summary.missing" :key="line">{{ line }}</li>
                </ul>
              </div>
              <div class="summary-item">
                <span class="summary-label">下一步</span>
                <p>{{ selectedTicket.summary.next }}</p>
              </div>
            </div>
          </section>

          <section class="thread-section" aria-labelledby="thread-title">
            <div class="thread-head">
              <h3 id="thread-title">处理记录</h3>
              <RouterLink v-if="linkedToChat" to="/portal/chat" class="link">
                回到对话补充信息
                <ChevronRight :size="13" aria-hidden="true" />
              </RouterLink>
            </div>
            <div class="ticket-thread">
              <MessageItem
                v-for="message in selectedTicket.messages"
                :key="message.id"
                :message="message"
                perspective="consumer"
                :customer-name="selectedTicket.customerName"
                :customer-tint="selectedTicket.customerTint"
                :interactive-choices="false"
              />
            </div>
            <p v-if="!linkedToChat" class="thread-hint">
              想补充材料或继续追问？可以回到<RouterLink to="/portal/chat" class="link">在线售后</RouterLink>继续沟通。
            </p>
          </section>
        </template>
        <EmptyState v-else title="选择一张工单" description="从左侧选择工单后，这里会显示处理摘要与完整记录。" />
      </aside>
    </div>
  </section>
</template>

<style scoped>
.tickets-view {
  flex: 1;
  padding: 24px;
}

.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 16px;
  margin-bottom: 20px;
}

.page-head h1 {
  font-size: var(--fs-title);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.page-sub {
  margin-top: 4px;
  color: var(--muted);
  font-size: 13px;
}

.tickets-grid {
  display: grid;
  grid-template-columns: 348px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}

.tickets-panel {
  min-width: 0;
}

.ticket-tabs {
  padding: 0 4px;
  gap: 18px;
}

.ticket-list {
  display: grid;
  gap: 2px;
  padding: 6px 0;
}

.ticket-row {
  position: relative;
  display: grid;
  gap: 5px;
  width: 100%;
  padding: 11px 12px 10px 14px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text);
  text-align: left;
  transition: background-color var(--t-hover) ease;
}

.ticket-row:hover {
  background: var(--raised);
}

.ticket-row.selected {
  background: var(--active);
}

.ticket-row.selected::before {
  content: '';
  position: absolute;
  top: 10px;
  bottom: 10px;
  left: 0;
  width: 2px;
  border-radius: 2px;
  background: var(--accent);
}

.ticket-row-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ticket-no {
  color: var(--accent-strong);
  font-size: 12.5px;
  font-weight: 500;
}

.ticket-time {
  color: var(--faint);
  font-size: 12px;
  white-space: nowrap;
}

.ticket-title {
  font-size: 13.5px;
  font-weight: 600;
  line-height: 1.5;
}

.ticket-row-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 2px;
}

.ticket-kind {
  color: var(--faint);
  font-size: 12px;
}

.ticket-chevron {
  margin-left: auto;
  color: var(--control);
}

.ticket-row.selected .ticket-chevron {
  color: var(--accent);
}

.ticket-detail {
  min-width: 0;
  display: grid;
  gap: 18px;
  padding: 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.detail-heading {
  min-width: 0;
  display: grid;
  gap: 3px;
}

.detail-kicker {
  color: var(--faint);
  font-family: var(--mono);
  font-size: 12.5px;
}

.detail-heading h2 {
  font-size: 18px;
  font-weight: 600;
  line-height: 1.4;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 24px;
  padding: 4px 0;
  border-top: 1px solid var(--rule);
  border-bottom: 1px solid var(--rule);
}

.kv {
  display: grid;
}

.kv-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  min-height: 32px;
  padding: 7px 0;
  font-size: 12px;
  line-height: 1.5;
}

.kv-row dt {
  flex: none;
  color: var(--faint);
}

.kv-row dd {
  min-width: 0;
  text-align: right;
  overflow-wrap: anywhere;
}

.summary-box {
  display: grid;
  gap: 10px;
  padding: 14px;
  border-radius: 8px;
  background: var(--raised);
}

.summary-box h3 {
  font-size: 13px;
  font-weight: 600;
}

.summary-grid {
  display: grid;
  gap: 11px;
}

.summary-item {
  display: grid;
  gap: 3px;
}

.summary-label {
  color: var(--faint);
  font-size: 12px;
  font-weight: 500;
}

.summary-item p {
  color: var(--text);
  font-size: 13px;
  line-height: 1.6;
}

.summary-list {
  display: grid;
  gap: 3px;
  padding-left: 15px;
  list-style: disc;
  color: var(--text);
  font-size: 13px;
  line-height: 1.6;
}

.summary-list li::marker {
  color: var(--faint);
}

.thread-section {
  display: grid;
  gap: 14px;
}

.thread-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px solid var(--rule);
}

.thread-head h3 {
  font-size: 13px;
  font-weight: 600;
}

.thread-head .link {
  font-size: 13px;
}

.ticket-thread {
  display: grid;
  gap: 18px;
}

.thread-hint {
  padding-top: 12px;
  border-top: 1px solid var(--rule);
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

@media (max-width: 980px) {
  .tickets-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .ticket-list {
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  }

  .ticket-detail {
    scroll-margin-top: 64px;
  }
}

@media (max-width: 600px) {
  .tickets-view {
    padding: 16px;
  }

  .page-head h1 {
    font-size: 20px;
  }

  .ticket-list {
    grid-template-columns: minmax(0, 1fr);
  }

  .ticket-detail {
    padding: 16px;
  }

  .meta-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
