<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { ArrowUpRight, Download } from '@lucide/vue'
import ChartLine from '@/components/ChartLine.vue'
import type { AnalyticsSummary, MetricsOverview } from '@/api'
import type { DailyMetric, IntentMetric, ToolMetric } from '@/types/domain'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import { useUiStore } from '@/stores/ui'
import { INTENT_LABEL } from '@/types/domain'
import { TOOL_LABEL } from '@/domain/tools'
import { formatInteger, formatPercent, formatSigned, formatSignedPercent, formatSignedPoints } from '@/domain/format'
import { ticketPriorityTone } from '@/domain/display'

type RangeDays = 7 | 14

const catalog = useCatalogStore()
const tickets = useTicketStore()
const ui = useUiStore()

const range = ref<RangeDays>(14)

const EMPTY_SUMMARY: AnalyticsSummary = {
  days: 14,
  startDate: '',
  endDate: '',
  periodLabel: '正在加载…',
  consultations: 0,
  automatedResolved: 0,
  handoffs: 0,
  ticketsCreated: 0,
  avgFirstResponseSec: 0,
  toolCalls: 0,
  toolFailures: 0,
  autoResolveRate: 0,
  handoffRate: 0,
  toolSuccessRate: 0,
  delta: null,
}

const EMPTY_TODAY: DailyMetric = {
  date: '',
  label: '',
  consultations: 0,
  automatedResolved: 0,
  handoffs: 0,
  ticketsCreated: 0,
  avgFirstResponseSec: 0,
  toolCalls: 0,
  toolFailures: 0,
}

/** Metrics come from GET /admin/metrics/overview?days=7|14 (persisted in SQLite). */
const overview = computed<MetricsOverview | null>(() => catalog.metrics[range.value] ?? null)
const summary = computed<AnalyticsSummary>(() => overview.value?.summary ?? EMPTY_SUMMARY)
const trend = computed<DailyMetric[]>(() => overview.value?.trend ?? [])
const intents = computed<IntentMetric[]>(() => overview.value?.intents ?? [])
const tools = computed<ToolMetric[]>(() => overview.value?.tools ?? [])
const today = computed<DailyMetric>(() => overview.value?.today ?? EMPTY_TODAY)

const todayHandoffRate = computed(() => (today.value.consultations > 0 ? today.value.handoffs / today.value.consultations : 0))
const baselineHandoffRate = computed(() => catalog.metrics[14]?.summary.handoffRate ?? summary.value.handoffRate)

const topIntent = computed(() =>
  intents.value.slice().sort((a, b) => b.handoffs / b.consultations - a.handoffs / a.consultations)[0],
)

const finding = computed(() => {
  if (!overview.value) return '正在从后端加载运营指标…'
  const top = topIntent.value
  const waiting = tickets.waitingCount
  const topText = top
    ? `${INTENT_LABEL[top.intent]}转人工率最高（${formatPercent(top.handoffs / top.consultations)}）`
    : ''
  const compare = todayHandoffRate.value <= baselineHandoffRate.value ? '低于' : '高于'
  return `今日 ${formatInteger(today.value.consultations)} 次咨询，转人工率 ${formatPercent(todayHandoffRate.value)}，${compare}近 14 日的 ${formatPercent(baselineHandoffRate.value)}；${topText}。此刻 ${waiting} 张工单待处理。`
})

const chartProps = computed(() => {
  const rows = trend.value
  const peakIndex = rows.reduce((best, row, index) => (row.consultations > (rows[best]?.consultations ?? -1) ? index : best), 0)
  const promoIndex = rows.findIndex((row) => row.date === '2026-12-24')
  const annotations = promoIndex >= 0 ? [{ at: promoIndex, label: '双旦礼遇开卖', short: '双旦开卖' }] : []
  return {
    labels: rows.map((row) => row.label),
    series: [{ name: '咨询量', values: rows.map((row) => row.consultations) }],
    height: 232,
    annotations,
    peak: rows[peakIndex],
    end: rows[rows.length - 1],
  }
})

const peakText = computed(() => {
  const row = chartProps.value.peak
  return row ? `${row.label} 峰值 ${formatInteger(row.consultations)} 次` : '—'
})

function deltaClass(value: number, goodDirection: 'up' | 'down' | null): string {
  if (value === 0 || goodDirection === null) return 'neutral'
  const good = goodDirection === 'up' ? value > 0 : value < 0
  return good ? 'good' : 'bad'
}

const intentRows = computed(() => {
  const total = summary.value.consultations
  const topRate = topIntent.value ? topIntent.value.handoffs / topIntent.value.consultations : 0
  return intents.value.map((row) => ({
    intent: row.intent,
    label: INTENT_LABEL[row.intent],
    consultations: row.consultations,
    share: total > 0 ? row.consultations / total : 0,
    handoffs: row.handoffs,
    handoffRate: row.handoffs / row.consultations,
    avgResponseSec: row.avgResponseSec,
    isTop: row.handoffs / row.consultations === topRate,
  }))
})

const toolRows = computed(() =>
  tools.value.map((row) => ({
    ...row,
    label: TOOL_LABEL[row.tool],
    successRate: row.calls > 0 ? (row.calls - row.failures) / row.calls : 0,
  })),
)

const waitingTickets = computed(() =>
  tickets.tickets
    .filter((ticket) => ticket.status === '待处理')
    .slice()
    .sort((a, b) => a.slaDueAt.localeCompare(b.slaDueAt))
    .slice(0, 2),
)

const pendingDocs = computed(() => catalog.docs.filter((doc) => doc.status === '草稿' || doc.status === '索引中'))
const disabledRules = computed(() => catalog.rules.filter((rule) => !rule.enabled))
const effectiveDocs = computed(() => catalog.docs.filter((doc) => doc.status === '已生效').length)
const enabledRules = computed(() => catalog.rules.filter((rule) => rule.enabled).length)

function setRange(next: RangeDays): void {
  range.value = next
}

function loadMetrics(): void {
  void catalog.ensureMetrics(range.value).catch((error) => {
    ui.notify(error instanceof Error ? error.message : '运营指标加载失败', 'error')
  })
}

watch(range, loadMetrics)

onMounted(() => {
  loadMetrics()
  if (range.value !== 14) {
    void catalog.ensureMetrics(14).catch(() => {
      /* baseline for the finding sentence is optional */
    })
  }
})

function exportCsv(): void {
  const rows: Array<Array<string | number>> = [
    ['日期', '咨询量', '自动解决', '转人工', '新工单', '平均首响(秒)', '工具调用', '工具失败'],
    ...trend.value.map((row) => [
      row.date,
      row.consultations,
      row.automatedResolved,
      row.handoffs,
      row.ticketsCreated,
      row.avgFirstResponseSec.toFixed(1),
      row.toolCalls,
      row.toolFailures,
    ]),
  ]
  const csv = `\uFEFF${rows.map((line) => line.join(',')).join('\n')}`
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `澄舟售后-运营快照-近${range.value}天.csv`
  anchor.click()
  URL.revokeObjectURL(url)
  ui.notify(`已导出近 ${range.value} 天运营快照 CSV`, 'success')
}

const snapshotText = computed(() => (overview.value?.today?.date ? overview.value.today.date.slice(5) : '加载中'))
</script>

<template>
  <section class="dashboard" aria-labelledby="dash-title">
    <header class="dash-head">
      <div class="dash-heading">
        <h1 id="dash-title">运营总览</h1>
        <p class="dash-finding">{{ finding }}</p>
      </div>
      <div class="dash-tools">
        <span class="stamp">演示快照 · {{ snapshotText }}</span>
        <div class="segmented" role="group" aria-label="统计周期">
          <button type="button" :aria-pressed="range === 7" @click="setRange(7)">近 7 天</button>
          <button type="button" :aria-pressed="range === 14" @click="setRange(14)">近 14 天</button>
        </div>
        <button type="button" class="btn sm" @click="exportCsv">
          <Download :size="14" aria-hidden="true" />
          导出 CSV
        </button>
      </div>
    </header>

    <section class="kpis" aria-label="核心指标">
      <div class="kpi lead">
        <p class="kpi-label">咨询量</p>
        <p class="kpi-value">{{ formatInteger(summary.consultations) }}<small>次</small></p>
        <p class="kpi-delta neutral">
          较前 {{ range }} 天 {{ formatSigned(summary.delta?.consultations ?? 0) }} 次（{{ formatSignedPercent(summary.delta?.consultationsRatio ?? 0) }}）
        </p>
      </div>
      <div class="kpi">
        <p class="kpi-label">自动解决率</p>
        <p class="kpi-value">{{ (summary.autoResolveRate * 100).toFixed(1) }}<small>%</small></p>
        <p class="kpi-delta" :class="deltaClass(summary.delta?.autoResolvePoints ?? 0, 'up')">
          较前 {{ range }} 天 {{ formatSignedPoints(summary.delta?.autoResolvePoints ?? 0) }}
        </p>
      </div>
      <div class="kpi">
        <p class="kpi-label">转人工率</p>
        <p class="kpi-value">{{ (summary.handoffRate * 100).toFixed(1) }}<small>%</small></p>
        <p class="kpi-delta" :class="deltaClass(summary.delta?.handoffPoints ?? 0, 'down')">
          较前 {{ range }} 天 {{ formatSignedPoints(summary.delta?.handoffPoints ?? 0) }}
        </p>
      </div>
      <div class="kpi">
        <p class="kpi-label">平均首响</p>
        <p class="kpi-value">{{ summary.avgFirstResponseSec.toFixed(1) }}<small>秒</small></p>
        <p class="kpi-delta" :class="deltaClass(summary.delta?.responseSec ?? 0, 'down')">
          较前 {{ range }} 天 {{ formatSigned(summary.delta?.responseSec ?? 0, 1) }} 秒
        </p>
      </div>
    </section>

    <div class="dash-row dash-row-1">
      <section class="panel trend-panel" aria-labelledby="trend-title">
        <header class="panel-head">
          <div>
            <h2 id="trend-title">咨询量趋势</h2>
            <p class="panel-sub">每日会话数 · 近 {{ range }} 天</p>
          </div>
          <span class="panel-note">{{ summary.periodLabel }}</span>
        </header>
        <ChartLine
          :labels="chartProps.labels"
          :series="chartProps.series"
          :height="chartProps.height"
          :annotations="chartProps.annotations"
        />
        <footer class="trend-foot">
          <span>{{ peakText }}</span>
          <span>今日截至快照：{{ formatInteger(today.consultations) }} 次</span>
        </footer>
      </section>

      <section class="panel todo-panel" aria-labelledby="todo-title">
        <header class="panel-head">
          <h2 id="todo-title">此刻需要处理</h2>
          <span class="panel-note">实时</span>
        </header>

        <div class="todo-block">
          <div class="todo-block-head">
            <h3>待处理工单</h3>
            <span class="todo-count">{{ tickets.waitingCount }} 张</span>
          </div>
          <ul v-if="waitingTickets.length > 0" class="todo-tickets">
            <li v-for="ticket in waitingTickets" :key="ticket.id">
              <RouterLink class="todo-ticket" :to="{ path: '/workbench', query: { ticket: ticket.id } }">
                <span class="todo-ticket-main">
                  <span class="todo-ticket-title">
                    <span class="pill sm" :class="ticketPriorityTone(ticket.priority)">{{ ticket.priority }}</span>
                    <span class="todo-ticket-text">{{ ticket.title }}</span>
                  </span>
                  <span class="todo-ticket-meta">{{ ticket.customerName }} · {{ ticket.ticketNo }}</span>
                </span>
                <ArrowUpRight :size="15" aria-hidden="true" />
              </RouterLink>
            </li>
          </ul>
          <p v-else class="todo-clear">待处理工单已清空，新升级的会话会出现在这里。</p>
        </div>

        <div class="todo-block">
          <div class="todo-block-head">
            <h3>知识与规则</h3>
          </div>
          <ul class="todo-links">
            <li>
              <RouterLink to="/admin/knowledge" class="todo-link">
                <span class="todo-link-copy">
                  <strong>知识库</strong>
                  <em>{{ pendingDocs.length > 0 ? `${pendingDocs.length} 篇待发布或索引中` : '全部文档已生效' }}</em>
                </span>
                <span class="todo-link-meta">{{ effectiveDocs }} 篇生效</span>
              </RouterLink>
            </li>
            <li>
              <RouterLink to="/admin/rules" class="todo-link">
                <span class="todo-link-copy">
                  <strong>售后规则</strong>
                  <em>{{ disabledRules.length > 0 ? `${disabledRules.length} 条未启用` : '全部规则已启用' }}</em>
                </span>
                <span class="todo-link-meta">{{ enabledRules }}/{{ catalog.rules.length }} 启用</span>
              </RouterLink>
            </li>
          </ul>
        </div>

        <footer class="todo-foot">
          <RouterLink to="/workbench" class="link">
            打开会话工作台
            <ArrowUpRight :size="14" aria-hidden="true" />
          </RouterLink>
          <span class="panel-note">由本机演示数据实时计算</span>
        </footer>
      </section>
    </div>

    <div class="dash-row dash-row-2">
      <section class="panel intent-panel" aria-labelledby="intent-title">
        <header class="panel-head">
          <div>
            <h2 id="intent-title">意图分布与转人工</h2>
            <p class="panel-sub">问什么最多，哪类最需要人</p>
          </div>
          <span class="panel-note">近 {{ range }} 天</span>
        </header>

        <div class="table-wrap desktop-table">
          <table class="table intent-table">
            <thead>
              <tr>
                <th>意图</th>
                <th class="n">咨询量</th>
                <th class="n">占比</th>
                <th class="n">转人工</th>
                <th class="n">转人工率</th>
                <th class="n">平均首响</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in intentRows" :key="row.intent" :class="{ hot: row.isTop }">
                <td>
                  <span class="cell-main">{{ row.label }}</span>
                  <span class="cell-sub">{{ row.intent }}</span>
                </td>
                <td class="n num">{{ formatInteger(row.consultations) }}</td>
                <td class="n num">{{ formatPercent(row.share) }}</td>
                <td class="n num">{{ formatInteger(row.handoffs) }}</td>
                <td class="n num rate-cell">
                  {{ formatPercent(row.handoffRate) }}
                  <span v-if="row.isTop" class="hot-mark">最高</span>
                </td>
                <td class="n num">{{ row.avgResponseSec.toFixed(1) }} s</td>
              </tr>
              <tr class="total-row">
                <td>合计 / 加权均值</td>
                <td class="n num">{{ formatInteger(summary.consultations) }}</td>
                <td class="n num">100.0%</td>
                <td class="n num">{{ formatInteger(summary.handoffs) }}</td>
                <td class="n num">{{ formatPercent(summary.handoffRate) }}</td>
                <td class="n num">{{ summary.avgFirstResponseSec.toFixed(1) }} s</td>
              </tr>
            </tbody>
          </table>
        </div>

        <ul class="mobile-cards intent-cards">
          <li v-for="row in intentRows" :key="row.intent" class="mobile-card" :class="{ hot: row.isTop }">
            <div class="mobile-card-top">
              <strong>{{ row.label }}</strong>
              <span class="num">{{ formatInteger(row.consultations) }} 次 · {{ formatPercent(row.share) }}</span>
            </div>
            <p class="mobile-card-sub">
              转人工 {{ row.handoffs }} 次 · 转人工率 {{ formatPercent(row.handoffRate) }}{{ row.isTop ? '（最高）' : '' }} · 平均首响 {{ row.avgResponseSec.toFixed(1) }} s
            </p>
          </li>
          <li class="mobile-card total-card">
            <div class="mobile-card-top">
              <strong>合计 / 加权均值</strong>
              <span class="num">{{ formatInteger(summary.consultations) }} 次</span>
            </div>
            <p class="mobile-card-sub">
              转人工 {{ summary.handoffs }} 次 · 转人工率 {{ formatPercent(summary.handoffRate) }} · 平均首响 {{ summary.avgFirstResponseSec.toFixed(1) }} s
            </p>
          </li>
        </ul>

        <footer class="panel-foot">
          <p>质量投诉与退款进度由人工复核；Agent 不作责任认定，也不承诺到账时间。</p>
          <RouterLink to="/admin/audit" class="link">
            查看调用审计
            <ArrowUpRight :size="14" aria-hidden="true" />
          </RouterLink>
        </footer>
      </section>

      <section class="panel tools-panel" aria-labelledby="tools-title">
        <header class="panel-head">
          <div>
            <h2 id="tools-title">工具调用健康度</h2>
            <p class="panel-sub">成功 {{ formatInteger(summary.toolCalls - summary.toolFailures) }} 次 · 失败 {{ formatInteger(summary.toolFailures) }} 次</p>
          </div>
          <span class="panel-note">近 {{ range }} 天</span>
        </header>

        <div class="tool-success">
          <span class="tool-success-label">调用成功率</span>
          <strong>{{ (summary.toolSuccessRate * 100).toFixed(1) }}<small>%</small></strong>
          <span class="tool-success-delta" :class="deltaClass(summary.delta?.toolSuccessPoints ?? 0, 'up')">
            较前 {{ range }} 天 {{ formatSignedPoints(summary.delta?.toolSuccessPoints ?? 0) }}
          </span>
        </div>

        <div class="table-wrap desktop-table">
          <table class="table tools-table">
            <thead>
              <tr>
                <th>工具</th>
                <th class="n">调用</th>
                <th class="n">失败</th>
                <th class="n">成功率</th>
                <th class="n">耗时</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in toolRows" :key="row.tool">
                <td>
                  <span class="cell-main tool-cell-name">{{ row.label }}</span>
                  <span class="cell-sub mono">{{ row.tool }}</span>
                </td>
                <td class="n num">{{ formatInteger(row.calls) }}</td>
                <td class="n num">{{ formatInteger(row.failures) }}</td>
                <td class="n num">{{ (row.successRate * 100).toFixed(1) }}%</td>
                <td class="n num">{{ row.avgDurationMs }} ms</td>
              </tr>
            </tbody>
          </table>
        </div>

        <ul class="mobile-cards tool-cards">
          <li v-for="row in toolRows" :key="row.tool" class="mobile-card">
            <div class="mobile-card-top">
              <strong>{{ row.label }}</strong>
              <span class="num">{{ (row.successRate * 100).toFixed(1) }}%</span>
            </div>
            <p class="mobile-card-sub">
              <code class="mono">{{ row.tool }}</code> · 调用 {{ formatInteger(row.calls) }} 次 · 失败 {{ row.failures }} 次 · 平均 {{ row.avgDurationMs }} ms
            </p>
          </li>
        </ul>

        <footer class="panel-foot">
          <p>工具由后端注入当前用户身份；失败调用自动重试 1 次并写入审计。</p>
          <RouterLink to="/admin/audit" class="link">
            查看审计
            <ArrowUpRight :size="14" aria-hidden="true" />
          </RouterLink>
        </footer>
      </section>
    </div>
  </section>
</template>

<style scoped>
.dashboard {
  padding: 24px;
}

.dash-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}

.dash-heading {
  min-width: 0;
  flex: 1 1 420px;
}

.dash-heading h1 {
  font-size: var(--fs-title);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.dash-finding {
  max-width: 72ch;
  margin-top: 5px;
  color: var(--muted);
  font-size: 13.5px;
  line-height: 1.6;
}

.dash-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  flex: none;
}

.stamp {
  color: var(--faint);
  font-size: 12px;
  white-space: nowrap;
}

.kpis {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  margin-bottom: 24px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.kpi {
  min-width: 0;
  padding: 15px 20px 14px;
}

.kpi + .kpi {
  border-left: 1px solid var(--border);
}

.kpi-label {
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.4;
}

.kpi-value {
  margin-top: 5px;
  color: var(--text);
  font-size: 24px;
  font-weight: 400;
  line-height: 1.15;
  letter-spacing: -0.015em;
  font-variant-numeric: tabular-nums;
}

.kpi.lead .kpi-value {
  font-size: 30px;
  font-weight: 500;
}

.kpi-value small {
  margin-left: 3px;
  color: var(--muted);
  font-size: 13px;
  font-weight: 400;
  letter-spacing: 0;
}

.kpi-delta {
  margin-top: 5px;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.45;
  font-variant-numeric: tabular-nums;
}

.kpi-delta.good,
.tool-success-delta.good {
  color: var(--positive);
}

.kpi-delta.bad,
.tool-success-delta.bad {
  color: var(--negative);
}

.kpi-delta.neutral {
  color: var(--muted);
}

.dash-row {
  display: grid;
  gap: 24px;
  align-items: stretch;
}

.dash-row + .dash-row {
  margin-top: 24px;
}

.dash-row-1 {
  grid-template-columns: minmax(0, 1.9fr) minmax(300px, 1fr);
}

.dash-row-2 {
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
}

.panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 18px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.panel-head h2 {
  font-size: var(--fs-section);
  font-weight: 600;
  line-height: 1.35;
}

.panel-sub {
  margin-top: 2px;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.45;
}

.panel-note {
  flex: none;
  color: var(--faint);
  font-size: 12px;
  white-space: nowrap;
}

.panel-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
  color: var(--faint);
  font-size: 12px;
  line-height: 1.55;
}

.panel-foot p {
  flex: 1 1 220px;
}

.panel-foot .link {
  font-size: 12px;
  white-space: nowrap;
}

.trend-panel {
  padding-bottom: 14px;
}

.trend-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px 16px;
  margin-top: 8px;
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.todo-panel {
  padding-bottom: 14px;
}

.todo-block + .todo-block {
  margin-top: 14px;
  padding-top: 13px;
  border-top: 1px solid var(--rule);
}

.todo-block-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 7px;
}

.todo-block-head h3 {
  font-size: 13px;
  font-weight: 600;
  color: var(--muted);
}

.todo-count {
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.todo-tickets {
  display: grid;
  gap: 4px;
}

.todo-ticket {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 9px;
  border-radius: 8px;
  background: var(--raised);
  transition: background-color var(--t-hover) ease;
}

.todo-ticket:hover {
  background: var(--active);
}

.todo-ticket > svg {
  flex: none;
  color: var(--muted);
}

.todo-ticket-main {
  min-width: 0;
  flex: 1;
  display: grid;
  gap: 3px;
}

.todo-ticket-title {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
}

.todo-ticket-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.todo-ticket-meta {
  color: var(--faint);
  font-size: 12px;
  line-height: 1.4;
}

.todo-clear {
  padding: 10px;
  border: 1px dashed var(--control);
  border-radius: 8px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.55;
}

.todo-links {
  display: grid;
  gap: 2px;
}

.todo-link {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 40px;
  padding: 6px 8px;
  border-radius: 6px;
  transition: background-color var(--t-hover) ease;
}

.todo-link:hover {
  background: var(--raised);
}

.todo-link-copy {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 2px 8px;
  min-width: 0;
}

.todo-link strong {
  font-size: 13px;
  font-weight: 500;
}

.todo-link em {
  color: var(--faint);
  font-size: 12px;
  font-style: normal;
}

.todo-link-meta {
  flex: none;
  color: var(--muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.todo-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px 12px;
  margin-top: auto;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}

.todo-foot .link {
  font-size: 12px;
}

.desktop-table .table th {
  padding: 0 6px;
  font-size: 12px;
}

.desktop-table .table td {
  padding: 8px 6px;
  font-size: 12.5px;
}

.desktop-table .table th:first-child,
.desktop-table .table td:first-child {
  padding-left: 0;
}

.desktop-table .table th:last-child,
.desktop-table .table td:last-child {
  padding-right: 0;
}

.desktop-table .cell-main {
  display: block;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.4;
}

.desktop-table .cell-sub {
  display: block;
  margin-top: 1px;
  color: var(--faint);
  font-size: 11px;
  line-height: 1.4;
}

.intent-table .rate-cell {
  white-space: nowrap;
}

.intent-table tr.hot .rate-cell {
  color: var(--negative);
  font-weight: 600;
}

.hot-mark {
  display: inline-block;
  margin-left: 4px;
  padding: 1px 4px;
  border-radius: 3px;
  background: var(--pill-negative-bg);
  color: var(--pill-negative-ink);
  font-size: 10.5px;
  font-weight: 500;
  line-height: 1.4;
  vertical-align: 1px;
}

.intent-table .total-row td {
  padding-top: 9px;
  border-top: 1px solid var(--border);
  border-bottom: 0;
  color: var(--text);
  font-weight: 600;
}

.tool-success {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-bottom: 6px;
  padding: 9px 11px;
  border-radius: 8px;
  background: var(--raised);
}

.tool-success-label {
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
}

.tool-success strong {
  color: var(--text);
  font-size: 22px;
  font-weight: 500;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.tool-success small {
  margin-left: 2px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 400;
}

.tool-success-delta {
  margin-left: auto;
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.tools-table td {
  padding-top: 7px !important;
  padding-bottom: 7px !important;
}

.mobile-cards {
  display: none;
}

@media (max-width: 1180px) {
  .dash-row-1,
  .dash-row-2 {
    grid-template-columns: minmax(0, 1fr);
  }

  .kpis {
    grid-auto-flow: row;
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

@media (max-width: 700px) {
  .dashboard {
    padding: 16px;
  }

  .dash-heading h1 {
    font-size: 20px;
  }

  .dash-finding {
    font-size: 13px;
  }

  .dash-tools {
    width: 100%;
  }

  .dash-tools .segmented {
    flex: 1;
    width: auto;
  }

  .dash-tools .segmented button {
    flex: 1;
  }

  .stamp {
    display: none;
  }

  .kpi {
    padding: 12px 14px;
  }

  .kpi.lead .kpi-value,
  .kpi-value {
    font-size: 26px;
  }

  .kpi-delta {
    font-size: 12px;
  }

  .desktop-table {
    display: none;
  }

  .mobile-cards {
    display: grid;
  }

  .mobile-card {
    padding: 10px 0;
    border-bottom: 1px solid var(--rule);
  }

  .mobile-card:first-child {
    padding-top: 2px;
  }

  .mobile-card-top {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
  }

  .mobile-card-top strong {
    font-size: 13px;
    font-weight: 500;
  }

  .mobile-card-top .num {
    font-size: 13px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  .mobile-card-sub {
    margin-top: 3px;
    color: var(--faint);
    font-size: 13px;
    line-height: 1.55;
    overflow-wrap: anywhere;
  }

  .mobile-card.hot .mobile-card-sub {
    color: var(--negative);
  }

  .mobile-card.total-card {
    border-bottom: 0;
    font-weight: 600;
  }

  .mobile-card.total-card .mobile-card-sub {
    color: var(--muted);
    font-weight: 400;
  }

  .tool-success-delta {
    margin-left: 0;
    flex-basis: 100%;
  }
}
</style>
