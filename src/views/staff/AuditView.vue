<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Download, Search } from '@lucide/vue'
import EmptyState from '@/components/EmptyState.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useUiStore } from '@/stores/ui'
import type { AuditEvent, AuditKind } from '@/types/domain'
import { dateTimeOf, formatInteger } from '@/domain/format'

type AuditFilter = 'all' | AuditKind

const catalog = useCatalogStore()
const ui = useUiStore()

const filter = ref<AuditFilter>('all')
const query = ref('')

const KIND_LABEL: Record<AuditKind, string> = {
  tool: '工具调用',
  handoff: '转人工',
  security: '安全拦截',
}

const events = computed<AuditEvent[]>(() => catalog.auditSorted)

const filters = computed<Array<{ key: AuditFilter; label: string; count: number }>>(() => [
  { key: 'all', label: '全部', count: events.value.length },
  { key: 'tool', label: '工具调用', count: events.value.filter((event) => event.kind === 'tool').length },
  { key: 'handoff', label: '转人工', count: events.value.filter((event) => event.kind === 'handoff').length },
  { key: 'security', label: '安全拦截', count: events.value.filter((event) => event.kind === 'security').length },
])

const filtered = computed<AuditEvent[]>(() => {
  const q = query.value.trim().toLowerCase()
  return events.value.filter((event) => {
    if (filter.value !== 'all' && event.kind !== filter.value) return false
    if (!q) return true
    return [event.tool, event.target, event.actor, event.summary, event.status, KIND_LABEL[event.kind]]
      .some((field) => field.toLowerCase().includes(q))
  })
})

const securityCount = computed(() => events.value.filter((event) => event.status === '已拒绝').length)
const deniedOrFailedCount = computed(() => events.value.filter((event) => event.status !== '成功').length)
const avgDuration = computed(() => {
  if (events.value.length === 0) return 0
  return Math.round(events.value.reduce((sum, event) => sum + event.durationMs, 0) / events.value.length)
})
const sessionsTouched = computed(() => new Set(events.value.map((event) => event.actor)).size)

function statusTone(status: AuditEvent['status']): 'pos' | 'neg' {
  return status === '成功' ? 'pos' : 'neg'
}

function exportCsv(): void {
  const header = ['时间', '类型', '执行者', '工具/动作', '对象', '结果', '耗时(ms)', '风险', '摘要']
  const rows = filtered.value.map((event) => [
    dateTimeOf(event.at),
    KIND_LABEL[event.kind],
    event.actor,
    event.tool,
    event.target,
    event.status,
    event.durationMs,
    event.risk,
    `"${event.summary.replaceAll('"', '""')}"`,
  ])
  const csv = `\uFEFF${[header, ...rows].map((line) => line.join(',')).join('\n')}`
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = '澄舟售后-工具审计.csv'
  anchor.click()
  URL.revokeObjectURL(url)
  ui.notify(`已导出 ${filtered.value.length} 条审计记录`, 'success')
}

const snapshotText = computed(() => (events.value[0] ? dateTimeOf(events.value[0].at) : '—'))

let auditTimer: number | null = null
let unmounted = false

async function refresh(): Promise<void> {
  if (unmounted || document.visibilityState !== 'visible') return
  try {
    await catalog.refreshAudit()
  } catch {
    /* audit refresh failures stay silent; the visible list remains the last good snapshot */
  }
}

onMounted(() => {
  void refresh()
  auditTimer = window.setInterval(() => {
    void refresh()
  }, 5000)
})

onUnmounted(() => {
  unmounted = true
  if (auditTimer !== null) window.clearInterval(auditTimer)
})

</script>

<template>
  <section class="audit-view" aria-labelledby="audit-title">
    <header class="page-head">
      <div>
        <h1 id="audit-title">工具审计</h1>
        <p class="page-sub">
          记录工具调用、转人工与安全拦截：每次调用保留工具名、入参摘要、结果与耗时，写入后端审计表；页面每 5 秒自动刷新。
        </p>
      </div>
      <button type="button" class="btn" @click="exportCsv">
        <Download :size="14" aria-hidden="true" />
        导出当前筛选
      </button>
    </header>

    <section class="kpis" aria-label="审计概况">
      <div class="kpi">
        <p class="kpi-label">当前审计记录</p>
        <p class="kpi-value">{{ events.length }}<small>条</small></p>
        <p class="kpi-delta">最新事件 {{ snapshotText }}</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">安全拦截 / 已拒绝</p>
        <p class="kpi-value">{{ securityCount }}<small>条</small></p>
        <p class="kpi-delta">越权查询与提示注入均未返回业务数据</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">非成功调用</p>
        <p class="kpi-value">{{ deniedOrFailedCount }}<small>条</small></p>
        <p class="kpi-delta">不含被规则提前拒绝的只读查询</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">平均记录耗时</p>
        <p class="kpi-value">{{ formatInteger(avgDuration) }}<small>ms</small></p>
        <p class="kpi-delta">涉及 {{ sessionsTouched }} 个会话或执行方</p>
      </div>
    </section>

    <section class="panel audit-panel" aria-labelledby="audit-list-title">
      <header class="audit-toolbar">
        <div class="tabs audit-tabs" role="tablist" aria-label="审计类型筛选">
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
        <label class="input-icon audit-search">
          <Search aria-hidden="true" />
          <input
            v-model="query"
            class="input search-input"
            type="search"
            placeholder="搜索工具、对象或摘要"
            aria-label="搜索工具、对象或摘要"
          />
        </label>
      </header>

      <div v-if="filtered.length > 0" class="table-wrap desktop-table">
        <table class="table audit-table">
          <thead>
            <tr>
              <th>时间</th>
              <th>类型</th>
              <th>执行方</th>
              <th>工具 / 动作</th>
              <th>对象</th>
              <th>结果</th>
              <th class="n">耗时</th>
              <th>摘要</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="event in filtered" :key="event.id" :class="{ denied: event.status !== '成功' }">
              <td class="num time-cell">{{ dateTimeOf(event.at) }}</td>
              <td class="kind-cell">{{ KIND_LABEL[event.kind] }}</td>
              <td class="actor-cell">{{ event.actor }}</td>
              <td>
                <code class="event-tool">{{ event.tool }}</code>
              </td>
              <td class="target-cell">{{ event.target }}</td>
              <td>
                <span class="pill sm" :class="statusTone(event.status)">{{ event.status }}</span>
              </td>
              <td class="n num">{{ event.durationMs }} ms</td>
              <td class="summary-cell">{{ event.summary }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <ul v-if="filtered.length > 0" class="audit-cards mobile-cards">
        <li v-for="event in filtered" :key="event.id" class="audit-card">
          <div class="audit-card-top">
            <span class="audit-card-kind">{{ KIND_LABEL[event.kind] }}</span>
            <span class="pill sm" :class="statusTone(event.status)">{{ event.status }}</span>
          </div>
          <p class="audit-card-tool"><code>{{ event.tool }}</code> · {{ event.target }}</p>
          <p class="audit-card-summary">{{ event.summary }}</p>
          <p class="audit-card-meta">{{ dateTimeOf(event.at) }} · {{ event.actor }} · {{ event.durationMs }} ms · 风险{{ event.risk }}</p>
        </li>
      </ul>

      <EmptyState
        v-if="filtered.length === 0"
        class="audit-empty"
        title="没有匹配的审计记录"
        description="换一个关键词，或切换上方的类型筛选。"
      />
    </section>
  </section>
</template>

<style scoped>
.audit-view {
  padding: 24px;
}

.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}

.page-head h1 {
  font-size: var(--fs-title);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.page-sub {
  max-width: 82ch;
  margin-top: 4px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.page-head .btn {
  flex: none;
}

.kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-bottom: 24px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.kpi {
  min-width: 0;
  padding: 14px 20px 13px;
}

.kpi + .kpi {
  border-left: 1px solid var(--border);
}

.kpi-label {
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.45;
}

.kpi-value {
  margin-top: 4px;
  font-size: 25px;
  font-weight: 400;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.kpi-value small {
  margin-left: 3px;
  color: var(--muted);
  font-size: 12px;
}

.kpi-delta {
  margin-top: 4px;
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.5;
}

.panel {
  min-width: 0;
  padding: 14px 20px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.audit-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 4px;
}

.audit-tabs {
  border-bottom: 0;
  gap: 20px;
}

.audit-tabs .tab {
  height: 38px;
}

.audit-search {
  width: min(280px, 100%);
}

.audit-search .search-input {
  height: 32px;
}

.audit-table {
  min-width: 980px;
}

.audit-table th {
  padding: 0 7px;
  font-size: 12px;
  white-space: nowrap;
}

.audit-table td {
  padding: 10px 7px;
  font-size: 12.5px;
  line-height: 1.5;
  vertical-align: top;
}

.audit-table th:first-child,
.audit-table td:first-child {
  padding-left: 0;
}

.audit-table th:last-child,
.audit-table td:last-child {
  padding-right: 0;
}

.audit-table tbody tr.denied td {
  background: #fffafa;
}

.time-cell,
.actor-cell,
.kind-cell {
  white-space: nowrap;
}

.time-cell {
  color: var(--muted);
  font-size: 12px;
}

.actor-cell,
.kind-cell {
  color: var(--muted);
}

.event-tool {
  color: var(--text);
  font-size: 12px;
  white-space: nowrap;
}

.target-cell {
  max-width: 180px;
  color: var(--muted);
  overflow-wrap: anywhere;
}

.summary-cell {
  min-width: 220px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.55;
}

.mobile-cards {
  display: none;
}

.audit-empty {
  margin: 12px 0 6px;
}

@media (max-width: 1180px) {
  .kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .kpi + .kpi {
    border-left: 0;
  }

  .kpi:nth-child(even) {
    border-left: 1px solid var(--border);
  }

  .kpi:nth-child(n + 3) {
    border-top: 1px solid var(--border);
  }
}

@media (max-width: 900px) {
  .desktop-table {
    display: none;
  }

  .mobile-cards {
    display: grid;
    gap: 0;
    margin-top: 4px;
  }

  .audit-card {
    display: grid;
    gap: 4px;
    padding: 12px 0;
    border-bottom: 1px solid var(--rule);
  }

  .audit-card:last-child {
    border-bottom: 0;
  }

  .audit-card-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .audit-card-kind {
    color: var(--faint);
    font-size: 12px;
  }

  .audit-card-tool {
    font-size: 12.5px;
    font-weight: 500;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }

  .audit-card-tool code {
    color: var(--accent-strong);
    font-size: 12px;
  }

  .audit-card-summary {
    color: var(--muted);
    font-size: 12.5px;
    line-height: 1.6;
  }

  .audit-card-meta {
    margin-top: 1px;
    color: var(--faint);
    font-size: 11.5px;
    line-height: 1.5;
  }
}

@media (max-width: 760px) {
  .audit-view {
    padding: 16px;
  }

  .page-head h1 {
    font-size: 20px;
  }

  .panel {
    padding: 12px 16px 10px;
  }

  .audit-toolbar {
    gap: 8px;
  }

  .audit-tabs {
    width: 100%;
    gap: 14px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .audit-tabs::-webkit-scrollbar {
    display: none;
  }

  .audit-tabs .tab {
    flex: none;
    font-size: 12.5px;
  }

  .audit-search {
    width: 100%;
  }
}
</style>
