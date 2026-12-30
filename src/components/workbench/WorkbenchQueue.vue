<script setup lang="ts">
import { computed, ref } from 'vue'
import { Search } from '@lucide/vue'
import EmptyState from '@/components/EmptyState.vue'
import { useTicketStore } from '@/stores/tickets'
import type { Priority, Ticket, TicketStatus } from '@/types/domain'
import { INTENT_LABEL } from '@/types/domain'
import { minutesBetween, nowIso, relativeFromNow } from '@/domain/format'
import { ticketPriorityTone, ticketStatusTone } from '@/domain/display'

type QueueFilter = 'all' | 'waiting' | 'processing' | 'resolved'

const emit = defineEmits<{ select: [ticketId: string] }>()
const ticketStore = useTicketStore()

const filter = ref<QueueFilter>('all')
const query = ref('')

const STATUS_RANK: Record<TicketStatus, number> = { 待处理: 0, 处理中: 1, 已解决: 2 }
const PRIORITY_RANK: Record<Priority, number> = { 紧急: 0, 高: 1, 普通: 2 }

const filters = computed<Array<{ key: QueueFilter; label: string; count: number }>>(() => [
  { key: 'all', label: '全部', count: ticketStore.tickets.length },
  { key: 'waiting', label: '待处理', count: ticketStore.waitingCount },
  { key: 'processing', label: '处理中', count: ticketStore.processingCount },
  { key: 'resolved', label: '已解决', count: ticketStore.resolvedCount },
])

function matchesFilter(ticket: Ticket): boolean {
  if (filter.value === 'waiting') return ticket.status === '待处理'
  if (filter.value === 'processing') return ticket.status === '处理中'
  if (filter.value === 'resolved') return ticket.status === '已解决'
  return true
}

function matchesQuery(ticket: Ticket): boolean {
  const q = query.value.trim().toLowerCase()
  if (!q) return true
  return [ticket.customerName, ticket.ticketNo, ticket.title, INTENT_LABEL[ticket.intent], ticket.assignedTo ?? '']
    .some((field) => field.toLowerCase().includes(q))
}

const filtered = computed<Ticket[]>(() =>
  ticketStore.tickets
    .filter((ticket) => matchesFilter(ticket) && matchesQuery(ticket))
    .slice()
    .sort((a, b) => {
      const statusDiff = STATUS_RANK[a.status] - STATUS_RANK[b.status]
      if (statusDiff !== 0) return statusDiff
      const priorityDiff = PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]
      if (priorityDiff !== 0) return priorityDiff
      return b.updatedAt.localeCompare(a.updatedAt)
    }),
)

function select(ticketId: string): void {
  emit('select', ticketId)
}

function showPriorityMark(ticket: Ticket): boolean {
  return ticket.priority !== '普通' && ticket.status !== '已解决'
}

function slaRemaining(ticket: Ticket): number {
  return minutesBetween(nowIso(), ticket.slaDueAt)
}

function statusLine(ticket: Ticket): string {
  if (ticket.status === '已解决') return '已解决'
  const owner = ticket.assignedTo ?? '未分配'
  return `${ticket.status} · ${owner}`
}
</script>

<template>
  <section class="queue-pane" aria-labelledby="queue-title">
    <header class="queue-head">
      <div class="queue-title-row">
        <h1 id="queue-title">会话队列</h1>
        <span class="queue-sort">按紧急与 SLA 排序</span>
      </div>
      <label class="input-icon queue-search">
        <Search aria-hidden="true" />
        <input
          v-model="query"
          class="input search-input"
          type="search"
          placeholder="搜索客户、工单号或问题"
          aria-label="搜索客户、工单号或问题"
        />
      </label>
      <div class="tabs queue-tabs" role="tablist" aria-label="工单状态筛选">
        <button
          v-for="item in filters"
          :key="item.key"
          type="button"
          class="tab"
          role="tab"
          :aria-selected="filter === item.key"
          @click="filter = item.key"
        >
          {{ item.label }}
          <span class="tab-count">{{ item.count }}</span>
        </button>
      </div>
    </header>

    <div class="queue-list-wrap">
      <ul v-if="filtered.length > 0" class="queue-list">
        <li v-for="ticket in filtered" :key="ticket.id">
          <button
            type="button"
            class="queue-row"
            :class="{ selected: ticket.id === ticketStore.activeTicketId, unread: ticket.unread }"
            :aria-pressed="ticket.id === ticketStore.activeTicketId"
            :aria-label="`${ticket.customerName}，${ticket.title}，${ticket.status}${ticket.unread ? '，未读' : ''}`"
            @click="select(ticket.id)"
          >
            <div class="queue-row-top">
              <span class="queue-name">
                <span v-if="ticket.unread" class="unread-dot" aria-hidden="true"></span>
                {{ ticket.customerName }}
              </span>
              <time class="queue-time" :datetime="ticket.updatedAt">{{ relativeFromNow(ticket.updatedAt) }}</time>
            </div>
            <p class="queue-title">{{ ticket.title }}</p>
            <div class="queue-row-meta">
              <span v-if="showPriorityMark(ticket)" class="pill sm" :class="ticketPriorityTone(ticket.priority)">
                {{ ticket.priority }}
              </span>
              <span v-else class="pill sm" :class="ticketStatusTone(ticket.status)">{{ ticket.status }}</span>
              <span class="queue-meta-text">{{ statusLine(ticket) }}</span>
              <span
                v-if="ticket.status === '待处理'"
                class="queue-sla"
                :class="{ overdue: slaRemaining(ticket) <= 0 }"
              >
                {{ slaRemaining(ticket) <= 0 ? `超时 ${Math.abs(slaRemaining(ticket))} 分` : `余 ${slaRemaining(ticket)} 分` }}
              </span>
            </div>
          </button>
        </li>
      </ul>
      <EmptyState
        v-else
        class="queue-empty"
        title="没有匹配的工单"
        description="换一个关键词，或切换上方的状态筛选。"
      />
    </div>
  </section>
</template>

<style scoped>
.queue-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  background: var(--surface);
}

.queue-head {
  flex: none;
  display: grid;
  gap: 10px;
  padding: 14px 14px 0;
}

.queue-title-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.queue-title-row h1 {
  font-size: 16px;
  font-weight: 600;
  line-height: 1.4;
}

.queue-sort {
  color: var(--faint);
  font-size: 12px;
  white-space: nowrap;
}

.queue-search {
  width: 100%;
}

.queue-search .search-input {
  height: 32px;
  background: var(--surface);
}

.queue-tabs {
  gap: 12px;
  overflow-x: auto;
  scrollbar-width: none;
}

.queue-tabs::-webkit-scrollbar {
  display: none;
}

.queue-tabs .tab {
  height: 34px;
  gap: 4px;
  font-size: 13px;
  flex: none;
}

.queue-tabs .tab[aria-selected='true']::after {
  right: -2px;
}

.queue-list-wrap {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 6px 8px 10px;
}

.queue-list {
  display: grid;
  gap: 2px;
}

.queue-row {
  display: grid;
  gap: 4px;
  width: 100%;
  padding: 10px 10px 9px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text);
  text-align: left;
  transition: background-color var(--t-hover) ease;
}

.queue-row:hover {
  background: var(--raised);
}

.queue-row.selected {
  background: var(--active);
  box-shadow: inset 2px 0 0 var(--accent);
}

.queue-row-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.queue-name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 14px;
  font-weight: 500;
  line-height: 1.45;
}

.queue-row.unread .queue-name {
  font-weight: 600;
}

.unread-dot {
  width: 6px;
  height: 6px;
  flex: none;
  border-radius: 50%;
  background: var(--accent);
}

.queue-time {
  flex: none;
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.queue-title {
  overflow: hidden;
  color: var(--text);
  font-size: 13.5px;
  font-weight: 400;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.queue-row.unread .queue-title {
  font-weight: 500;
}

.queue-row-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  margin-top: 2px;
}

.queue-meta-text {
  min-width: 0;
  overflow: hidden;
  color: var(--faint);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.queue-sla {
  margin-left: auto;
  flex: none;
  color: var(--accent-strong);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.queue-sla.overdue {
  color: var(--negative);
  font-weight: 500;
}

.queue-empty {
  margin: 10px 6px;
}

@media (max-width: 999px) {
  .queue-head {
    padding: 12px 14px 0;
  }
}
</style>
