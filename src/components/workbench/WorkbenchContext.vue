<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CircleAlert, CircleCheck, CircleX, ShieldCheck, Truck, X } from '@lucide/vue'
import ProductThumb from '@/components/ProductThumb.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import { useUiStore } from '@/stores/ui'
import type { Ticket } from '@/types/domain'
import { AFTER_SALES_TYPE_LABEL, DECISION_LABEL } from '@/types/domain'
import { dateTimeOf, formatMoney } from '@/domain/format'
import { decisionTone, orderStatusTone } from '@/domain/display'

const props = defineProps<{ ticket: Ticket | null }>()
const emit = defineEmits<{ close: [] }>()

const catalog = useCatalogStore()
const ticketStore = useTicketStore()
const ui = useUiStore()

const noteDraft = ref('')

const order = computed(() => (props.ticket?.orderId ? (catalog.findOrder(props.ticket.orderId) ?? null) : null))
const eligibility = computed(() => props.ticket?.eligibility ?? null)
const citations = computed(() => props.ticket?.citations ?? [])
const traces = computed(() => props.ticket?.traces ?? [])
const notes = computed(() => props.ticket?.notes ?? [])

const logisticsEvents = computed(() => {
  const events = order.value?.logistics?.events ?? []
  return [...events].reverse()
})

watch(
  () => props.ticket?.id,
  () => {
    noteDraft.value = ''
  },
)

const noteBusy = ref(false)

async function addNote(): Promise<void> {
  const ticket = props.ticket
  const text = noteDraft.value.trim()
  if (!ticket || !text || noteBusy.value) return
  noteBusy.value = true
  try {
    await ticketStore.addNote(ticket.id, text)
    noteDraft.value = ''
    ui.notify('内部备注已保存，仅客服可见', 'success')
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '备注保存失败', 'error')
  } finally {
    noteBusy.value = false
  }
}
</script>

<template>
  <aside class="context-pane" aria-label="订单与依据">
    <header class="context-head">
      <h2>订单与依据</h2>
      <button type="button" class="icon-btn sm context-close" aria-label="关闭订单与依据" @click="emit('close')">
        <X />
      </button>
    </header>

    <div v-if="!ticket" class="context-empty">
      <EmptyState title="暂无可展示的上下文" description="选择一张工单后，这里会出现订单、规则判断与工具轨迹。" />
    </div>

    <div v-else class="context-body">
      <!-- handover summary -->
      <section class="ctx-section" aria-labelledby="ctx-summary">
        <h3 id="ctx-summary" class="ctx-title">交接摘要</h3>
        <div class="summary-block">
          <div class="fact-group">
            <span class="ctx-label">客户诉求</span>
            <p class="need-text">{{ ticket.summary.need }}</p>
          </div>
          <div class="fact-group">
            <span class="ctx-label">已确认事实</span>
            <ul class="facts">
              <li v-for="line in ticket.summary.confirmed" :key="line">
                <CircleCheck :size="13" aria-hidden="true" />
                <span>{{ line }}</span>
              </li>
            </ul>
          </div>
          <div v-if="ticket.summary.missing.length > 0" class="fact-group">
            <span class="ctx-label warn-label">仍需补充</span>
            <ul class="facts missing">
              <li v-for="line in ticket.summary.missing" :key="line">
                <CircleAlert :size="13" aria-hidden="true" />
                <span>{{ line }}</span>
              </li>
            </ul>
          </div>
          <div class="fact-group">
            <span class="ctx-label">建议下一步</span>
            <p class="next-text">{{ ticket.summary.next }}</p>
          </div>
        </div>
      </section>

      <!-- order + logistics -->
      <section class="ctx-section" aria-labelledby="ctx-order">
        <div class="ctx-title-row">
          <h3 id="ctx-order" class="ctx-title">订单与物流</h3>
          <span v-if="order" class="ctx-owner-note">
            <ShieldCheck :size="12" aria-hidden="true" />
            归属校验通过
          </span>
        </div>

        <template v-if="order">
          <div class="ctx-order">
            <div class="ctx-order-top">
              <ProductThumb :art="order.items[0]!.art" :size="42" />
              <div class="ctx-order-copy">
                <strong>{{ order.items[0]!.shortName }}<template v-if="order.items.length > 1"> 等 {{ order.items.length }} 件</template></strong>
                <code>{{ order.orderNo }}</code>
                <span>{{ order.items[0]!.spec }} · ×{{ order.items[0]!.qty }}</span>
              </div>
              <div class="ctx-order-side">
                <span class="ctx-price">{{ formatMoney(order.total) }}</span>
                <span class="pill sm" :class="orderStatusTone(order.status)">{{ order.status }}</span>
              </div>
            </div>

            <dl class="ctx-kv">
              <div>
                <dt>时间</dt>
                <dd>
                  {{ order.signedAt ? `签收 ${dateTimeOf(order.signedAt)}` : `付款 ${dateTimeOf(order.paidAt ?? order.placedAt)}` }}
                </dd>
              </div>
              <div>
                <dt>收货</dt>
                <dd>{{ order.receiverMasked }} · {{ order.addressMasked }}</dd>
              </div>
              <div v-if="order.afterSales">
                <dt>售后</dt>
                <dd>{{ order.afterSales.type }} · {{ order.afterSales.status }} · {{ formatMoney(order.afterSales.refundAmount ?? order.total) }}</dd>
              </div>
            </dl>
            <p v-if="order.afterSales" class="ctx-aftersale-note">{{ order.afterSales.note }}。</p>

            <div v-if="order.logistics" class="ctx-logi">
              <Truck :size="14" aria-hidden="true" />
              <div class="ctx-logi-copy">
                <strong>{{ order.logistics.company }} · {{ order.logistics.status }}</strong>
                <code>{{ order.logistics.trackingNo }}</code>
              </div>
            </div>
            <details v-if="logisticsEvents.length > 0" class="ctx-logi-details">
              <summary>查看 {{ logisticsEvents.length }} 条物流轨迹</summary>
              <ol class="ctx-logi-list">
                <li v-for="(event, index) in logisticsEvents" :key="`${event.at}-${index}`" :class="{ latest: index === 0 }">
                  <time>{{ dateTimeOf(event.at) }}</time>
                  <span>{{ event.text }}<template v-if="event.location"> · {{ event.location }}</template></span>
                </li>
              </ol>
            </details>
          </div>
        </template>
        <p v-else class="ctx-muted">这张工单没有关联订单，可能来自通用咨询或客户主动转人工。</p>
      </section>

      <!-- eligibility -->
      <section class="ctx-section" aria-labelledby="ctx-elig">
        <h3 id="ctx-elig" class="ctx-title">规则预判</h3>
        <div v-if="eligibility" class="ctx-elig">
          <div class="ctx-elig-head">
            <span class="ctx-label">{{ AFTER_SALES_TYPE_LABEL[eligibility.afterSalesType] }}资格</span>
            <span class="pill sm" :class="decisionTone(eligibility.decision)">{{ DECISION_LABEL[eligibility.decision] }}</span>
          </div>
          <p>{{ eligibility.explanation }}</p>
          <div class="ctx-codes">
            <span v-for="code in eligibility.reasonCodes" :key="code" class="code-chip">{{ code }}</span>
            <span class="ctx-version">{{ eligibility.ruleVersion }}</span>
          </div>
        </div>
        <p v-else class="ctx-muted">本工单没有触发资格预判（如发票重开、退款进度查询或客户主动转人工）。</p>
      </section>

      <!-- citations -->
      <section class="ctx-section" aria-labelledby="ctx-policy">
        <div class="ctx-title-row">
          <h3 id="ctx-policy" class="ctx-title">政策依据</h3>
          <span class="ctx-count">{{ citations.length }} 条</span>
        </div>
        <ul v-if="citations.length > 0" class="ctx-citations">
          <li v-for="citation in citations" :key="`${citation.docId}-${citation.chunkId}`" class="ctx-citation">
            <div class="citation-top">
              <strong>《{{ citation.docTitle }}》{{ citation.version }}</strong>
              <span class="mono">{{ citation.score.toFixed(2) }}</span>
            </div>
            <p class="citation-section">{{ citation.section }} · 生效 {{ citation.effectiveAt }}</p>
            <p class="citation-text">{{ citation.snippet }}</p>
          </li>
        </ul>
        <p v-else class="ctx-muted">这张工单没有引用政策片段。</p>
      </section>

      <!-- tool traces -->
      <section class="ctx-section" aria-labelledby="ctx-traces">
        <div class="ctx-title-row">
          <h3 id="ctx-traces" class="ctx-title">工具调用轨迹</h3>
          <span class="ctx-count">{{ traces.length }} 次</span>
        </div>
        <ul v-if="traces.length > 0" class="ctx-traces">
          <li v-for="item in traces" :key="item.id" class="ctx-trace">
            <CircleCheck v-if="item.status === 'ok'" :size="14" class="trace-ok" aria-hidden="true" />
            <CircleX v-else :size="14" class="trace-bad" aria-hidden="true" />
            <div class="trace-body">
              <div class="trace-head">
                <strong>{{ item.label }}</strong>
                <code>{{ item.tool }}</code>
                <span class="trace-ms">{{ item.durationMs }} ms</span>
              </div>
              <p class="trace-out">{{ item.output }}</p>
              <p class="trace-in"><span>入参</span>{{ item.input }}</p>
            </div>
          </li>
        </ul>
        <p v-else class="ctx-muted">这张工单没有工具调用记录。</p>
      </section>

      <!-- internal notes -->
      <section class="ctx-section" aria-labelledby="ctx-notes">
        <div class="ctx-title-row">
          <h3 id="ctx-notes" class="ctx-title">内部备注</h3>
          <span class="ctx-count">{{ notes.length }} 条</span>
        </div>
        <ul v-if="notes.length > 0" class="notes-list">
          <li v-for="note in notes" :key="note.id" class="note-item">
            <div class="note-head">
              <strong>{{ note.author }}</strong>
              <time>{{ dateTimeOf(note.at) }}</time>
            </div>
            <p>{{ note.text }}</p>
          </li>
        </ul>
        <p v-else class="ctx-muted">还没有内部备注。</p>
        <form class="note-form" @submit.prevent="addNote">
          <label class="sr-only" for="note-input">添加内部备注</label>
          <textarea
            id="note-input"
            v-model="noteDraft"
            rows="2"
            placeholder="记录判断依据或后续跟进；仅客服可见，不会发给客户。"
          ></textarea>
          <div class="note-foot">
            <span>仅客服可见</span>
            <button type="submit" class="btn sm" :disabled="!noteDraft.trim()">添加备注</button>
          </div>
        </form>
      </section>

      <p class="ctx-footnote">工单状态：{{ ticket.status }} · 创建于 {{ dateTimeOf(ticket.createdAt) }} · 最近更新 {{ dateTimeOf(ticket.updatedAt) }}</p>
    </div>
  </aside>
</template>

<style scoped>
.context-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border-left: 1px solid var(--border);
  background: var(--surface);
}

.context-head {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 13px 16px 11px;
  border-bottom: 1px solid var(--rule);
}

.context-head h2 {
  font-size: 15px;
  font-weight: 600;
  line-height: 1.4;
}

.context-close {
  display: none;
}

.context-empty {
  padding: 20px 16px;
}

.context-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: grid;
  gap: 20px;
  padding: 14px 16px 20px;
  align-content: start;
}

.ctx-section {
  display: grid;
  gap: 8px;
  min-width: 0;
}

.ctx-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ctx-title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
}

.ctx-count,
.ctx-owner-note {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--faint);
  font-size: 12px;
  white-space: nowrap;
}

.ctx-owner-note svg {
  color: var(--positive);
}

.summary-block {
  display: grid;
  gap: 11px;
  padding: 12px;
  border-radius: 8px;
  background: var(--raised);
}

.fact-group {
  display: grid;
  gap: 4px;
}

.ctx-label {
  color: var(--faint);
  font-size: 12px;
  font-weight: 500;
}

.warn-label {
  color: var(--warning);
}

.need-text {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.55;
}

.next-text {
  font-size: 13px;
  line-height: 1.6;
}

.facts {
  display: grid;
  gap: 4px;
}

.facts li {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
}

.facts svg {
  flex: none;
  margin-top: 2px;
  color: var(--positive);
}

.facts.missing svg {
  color: var(--warning);
}

.facts.missing li {
  color: var(--text);
}

.ctx-order {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.ctx-order-top {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}

.ctx-order-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 1px;
}

.ctx-order-copy strong {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.ctx-order-copy code {
  color: var(--accent-strong);
  font-size: 12px;
}

.ctx-order-copy span {
  color: var(--faint);
  font-size: 12.5px;
}

.ctx-order-side {
  flex: none;
  display: grid;
  justify-items: end;
  gap: 4px;
}

.ctx-price {
  font-size: 13px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.ctx-kv {
  display: grid;
  gap: 4px;
  padding-top: 8px;
  border-top: 1px solid var(--rule);
}

.ctx-kv > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  font-size: 12.5px;
  line-height: 1.5;
}

.ctx-kv dt {
  flex: none;
  color: var(--faint);
}

.ctx-kv dd {
  min-width: 0;
  text-align: right;
  overflow-wrap: anywhere;
}

.ctx-aftersale-note {
  padding: 7px 9px;
  border-radius: 6px;
  background: var(--raised);
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.55;
}

.ctx-logi {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding-top: 9px;
  border-top: 1px solid var(--rule);
  color: var(--muted);
}

.ctx-logi > svg {
  flex: none;
  margin-top: 2px;
  color: var(--muted);
}

.ctx-logi-copy {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.ctx-logi-copy strong {
  font-size: 13px;
  font-weight: 500;
  line-height: 1.5;
}

.ctx-logi-copy code {
  color: var(--faint);
  font-size: 12px;
}

.ctx-logi-details summary {
  color: var(--accent);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  list-style: none;
}

.ctx-logi-details summary::-webkit-details-marker {
  display: none;
}

.ctx-logi-details summary::after {
  content: '展开';
  margin-left: 4px;
  color: var(--faint);
  font-weight: 400;
}

.ctx-logi-details[open] summary::after {
  content: '收起';
}

.ctx-logi-list {
  display: grid;
  gap: 6px;
  margin-top: 8px;
  padding-left: 1px;
}

.ctx-logi-list li {
  display: grid;
  grid-template-columns: 74px minmax(0, 1fr);
  gap: 8px;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.5;
}

.ctx-logi-list time {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.ctx-logi-list li.latest span {
  color: var(--text);
  font-weight: 500;
}

.ctx-muted {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.ctx-elig {
  display: grid;
  gap: 7px;
  padding: 11px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.ctx-elig-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ctx-elig p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.62;
}

.ctx-codes {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.code-chip {
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--raised);
  color: var(--muted);
  font-family: var(--mono);
  font-size: 11.5px;
  line-height: 1.5;
}

.ctx-version {
  margin-left: auto;
  color: var(--faint);
  font-family: var(--mono);
  font-size: 11.5px;
  white-space: nowrap;
}

.ctx-citations {
  display: grid;
  gap: 8px;
}

.ctx-citation {
  display: grid;
  gap: 3px;
  padding: 10px;
  border-radius: 8px;
  background: var(--raised);
}

.citation-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.citation-top strong {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.citation-top span {
  flex: none;
  color: var(--accent-strong);
  font-size: 12px;
}

.citation-section {
  color: var(--faint);
  font-size: 12px;
}

.citation-text {
  margin-top: 2px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.ctx-traces {
  display: grid;
  gap: 9px;
}

.ctx-trace {
  display: flex;
  align-items: flex-start;
  gap: 7px;
}

.ctx-trace > svg {
  flex: none;
  margin-top: 2px;
}

.trace-ok {
  color: var(--positive);
}

.trace-bad {
  color: var(--negative);
}

.trace-body {
  flex: 1;
  min-width: 0;
}

.trace-head {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 3px 6px;
}

.trace-head strong {
  font-size: 12.5px;
  font-weight: 500;
}

.trace-head code {
  color: var(--faint);
  font-size: 11.5px;
}

.trace-ms {
  margin-left: auto;
  color: var(--faint);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.trace-out {
  margin-top: 2px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.trace-in {
  margin-top: 1px;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.trace-in span {
  margin-right: 5px;
  font-weight: 500;
}

.notes-list {
  display: grid;
  gap: 6px;
}

.note-item {
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--raised);
}

.note-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 2px;
}

.note-head strong {
  font-size: 13px;
  font-weight: 500;
}

.note-head time {
  color: var(--faint);
  font-size: 12px;
}

.note-item p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.note-form {
  display: grid;
  gap: 5px;
  padding: 8px 9px 6px;
  border: 1px solid var(--control);
  border-radius: 8px;
  background: var(--surface);
  transition:
    border-color var(--t-hover) ease,
    box-shadow var(--t-hover) ease;
}

.note-form:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(29, 95, 191, 0.11);
}

.note-form textarea {
  width: 100%;
  min-height: 40px;
  padding: 0;
  border: 0;
  outline: none;
  resize: vertical;
  background: transparent;
  color: var(--text);
  font-size: 13px;
  line-height: 1.55;
}

.note-form textarea::placeholder {
  color: var(--faint);
}

.note-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.note-foot span {
  color: var(--faint);
  font-size: 12px;
}

.ctx-footnote {
  padding-top: 10px;
  border-top: 1px solid var(--rule);
  color: var(--faint);
  font-size: 12px;
  line-height: 1.5;
}

@media (max-width: 1240px) {
  .context-close {
    display: inline-flex;
  }
}

@media (max-width: 600px) {
  .context-body {
    padding: 12px 14px 18px;
  }
}
</style>
