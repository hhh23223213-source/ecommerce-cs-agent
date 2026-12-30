<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { ChevronRight, Clock3, MapPin, PhoneCall, ShieldCheck, Ticket as TicketIcon, Truck } from '@lucide/vue'
import type { ChoiceOption, MessageBlock, Order, Ticket, TicketPriority, TicketStatus } from '@/types/domain'
import { AFTER_SALES_TYPE_LABEL, DECISION_LABEL } from '@/types/domain'
import ProductThumb from '@/components/ProductThumb.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import { dateTimeOf, formatMoney, hoursSince } from '@/domain/format'
import { decisionTone, ticketPriorityTone, ticketStatusTone, orderStatusTone, type PillTone } from '@/domain/display'

function orderStatusToneFor(order: Order): PillTone {
  return orderStatusTone(order.status)
}

const props = withDefaults(
  defineProps<{
    blocks: MessageBlock[]
    interactive?: boolean
    selectedChoice?: string
    linkTickets?: boolean
  }>(),
  { interactive: true, linkTickets: true },
)

const emit = defineEmits<{
  choose: [option: ChoiceOption]
  'pick-order': [orderId: string]
}>()

const catalog = useCatalogStore()
const ticketStore = useTicketStore()

function orderOf(orderId: string): Order | null {
  return catalog.findOrder(orderId) ?? null
}

function liveTicket(ticketNo: string): Ticket | null {
  return ticketStore.byNo(ticketNo)
}

function ticketBlockStatus(block: Extract<MessageBlock, { type: 'ticket' }>): TicketStatus {
  return liveTicket(block.ticketNo)?.status ?? block.status
}

function ticketBlockPriority(block: Extract<MessageBlock, { type: 'ticket' }>): TicketPriority {
  return liveTicket(block.ticketNo)?.priority ?? block.priority
}

function signDayText(order: Order): string {
  if (order.signedAt) {
    const days = Math.floor(hoursSince(order.signedAt) / 24)
    return `签收 ${dateTimeOf(order.signedAt)} · 已签收 ${days} 天`
  }
  if (order.paidAt) return `付款 ${dateTimeOf(order.paidAt)} · 等待发货`
  return `下单 ${dateTimeOf(order.placedAt)}`
}

function isChoiceSelected(option: ChoiceOption): boolean {
  return props.selectedChoice === option.label || props.selectedChoice === option.value
}

function handoffText(block: Extract<MessageBlock, { type: 'handoff' }>): string {
  const ticket = liveTicket(block.ticketNo)
  if (ticket?.assignedTo) return `客服 ${ticket.assignedTo} 已接管，Agent 自动回复已暂停`
  if (ticket?.status === '已解决') return '工单已解决'
  return `当前排队第 ${block.position} 位 · 预计 ${block.etaMinutes} 分钟内接入`
}

const choiceBlocks = computed(() =>
  props.blocks.filter((block): block is Extract<MessageBlock, { type: 'choices' }> => block.type === 'choices'),
)
</script>

<template>
  <div class="blocks">
    <template v-for="(block, index) in blocks" :key="index">
      <!-- single order summary -->
      <article v-if="block.type === 'order' && orderOf(block.orderId)" class="inline-card order-card">
        <template v-for="order in [orderOf(block.orderId)]" :key="order!.id">
          <div v-if="order" class="order-main">
            <ProductThumb :art="order.items[0]!.art" :size="44" />
            <div class="order-copy">
              <strong>{{ order.items[0]!.shortName }}<template v-if="order.items.length > 1"> 等 {{ order.items.length }} 件</template></strong>
              <span>{{ order.items[0]!.spec }} · ×{{ order.items[0]!.qty }}</span>
              <code>{{ order.orderNo }}</code>
            </div>
            <div class="order-side">
              <span class="order-price">{{ formatMoney(order.total) }}</span>
              <span class="pill" :class="orderStatusToneFor(order)">{{ order.status }}</span>
            </div>
          </div>
          <div v-if="order" class="order-foot">
            <Clock3 :size="13" aria-hidden="true" />
            <span>{{ signDayText(order) }}</span>
            <span class="foot-sep" aria-hidden="true">·</span>
            <MapPin :size="13" aria-hidden="true" />
            <span class="foot-address">{{ order.addressMasked }}</span>
          </div>
        </template>
      </article>

      <!-- order picker / list -->
      <div v-else-if="block.type === 'orders'" class="picker">
        <p v-if="block.note" class="picker-note">{{ block.note }}</p>
        <ul class="picker-list">
          <template v-for="orderId in block.orderIds" :key="orderId">
            <li v-if="orderOf(orderId)">
              <component
                :is="interactive ? 'button' : 'div'"
                v-for="order in [orderOf(orderId)]"
                :key="order!.id"
                class="pick-row"
                :class="{ clickable: interactive }"
                :type="interactive ? 'button' : undefined"
                @click="interactive && order && emit('pick-order', order.id)"
              >
                <ProductThumb v-if="order" :art="order.items[0]!.art" :size="38" />
                <span v-if="order" class="pick-copy">
                  <strong>{{ order.items[0]!.shortName }}<template v-if="order.items.length > 1"> 等 {{ order.items.length }} 件</template></strong>
                  <span>{{ order.orderNo }} · {{ signDayText(order) }}</span>
                </span>
                <span v-if="order" class="pick-side">
                  <span class="pick-price">{{ formatMoney(order.total) }}</span>
                  <span class="pill sm" :class="orderStatusToneFor(order)">{{ order.status }}</span>
                </span>
                <ChevronRight v-if="interactive" :size="15" class="pick-chevron" aria-hidden="true" />
              </component>
            </li>
          </template>
        </ul>
      </div>

      <!-- logistics timeline -->
      <article v-else-if="block.type === 'logistics' && orderOf(block.orderId)?.logistics" class="inline-card logistics-card">
        <template v-for="order in [orderOf(block.orderId)]" :key="order!.id">
          <template v-if="order?.logistics">
            <header class="logi-head">
              <Truck :size="15" aria-hidden="true" />
              <strong>{{ order.logistics.company }}</strong>
              <code>{{ order.logistics.trackingNo }}</code>
              <span class="pill sm" :class="orderStatusToneFor(order)">{{ order.logistics.status }}</span>
            </header>
            <ol class="logi-events">
              <li
                v-for="(event, eventIndex) in [...order.logistics.events].reverse()"
                :key="`${event.at}-${eventIndex}`"
                :class="{ latest: eventIndex === 0 }"
              >
                <time>{{ dateTimeOf(event.at) }}</time>
                <span class="logi-dot" aria-hidden="true"></span>
                <span class="logi-copy">
                  <strong>{{ event.text }}</strong>
                  <span v-if="event.location">{{ event.location }}</span>
                </span>
              </li>
            </ol>
          </template>
        </template>
      </article>

      <!-- eligibility result -->
      <article v-else-if="block.type === 'eligibility'" class="inline-card elig-card">
        <header class="elig-head">
          <span class="card-kicker">资格预判 · {{ AFTER_SALES_TYPE_LABEL[block.afterSalesType] }}</span>
          <span class="pill" :class="decisionTone(block.result.decision)">
            <ShieldCheck :size="12" aria-hidden="true" />
            {{ DECISION_LABEL[block.result.decision] }}
          </span>
        </header>
        <p class="elig-text">{{ block.result.explanation }}</p>
        <footer class="elig-foot">
          <span v-for="code in block.result.reasonCodes" :key="code" class="code-chip">{{ code }}</span>
          <span class="elig-version">{{ block.result.ruleVersion }}</span>
        </footer>
      </article>

      <!-- ticket card -->
      <article v-else-if="block.type === 'ticket'" class="inline-card ticket-card">
        <header class="ticket-head">
          <span class="card-kicker"><TicketIcon :size="13" aria-hidden="true" /> 售后工单</span>
          <span class="pill sm" :class="ticketStatusTone(ticketBlockStatus(block))">{{ ticketBlockStatus(block) }}</span>
        </header>
        <code class="ticket-no">{{ block.ticketNo }}</code>
        <p class="ticket-title">{{ liveTicket(block.ticketNo)?.title ?? block.title }}</p>
        <footer class="ticket-foot">
          <span v-if="liveTicket(block.ticketNo)?.assignedTo" class="ticket-owner">
            处理人 {{ liveTicket(block.ticketNo)?.assignedTo }}
          </span>
          <span v-else-if="liveTicket(block.ticketNo)?.status === '已解决'" class="ticket-owner">已解决并归档</span>
          <span v-else class="ticket-owner">等待客服接手</span>
          <span v-if="ticketBlockPriority(block) !== '普通'" class="pill sm" :class="ticketPriorityTone(ticketBlockPriority(block))">
            {{ ticketBlockPriority(block) }}优先级
          </span>
          <RouterLink
            v-if="linkTickets && liveTicket(block.ticketNo)"
            class="link ticket-link"
            :to="{ path: '/portal/tickets', query: { ticket: liveTicket(block.ticketNo)?.id } }"
          >
            查看工单
            <ChevronRight :size="13" aria-hidden="true" />
          </RouterLink>
        </footer>
      </article>

      <!-- handoff card -->
      <article v-else-if="block.type === 'handoff'" class="inline-card handoff-card">
        <PhoneCall :size="16" class="handoff-icon" aria-hidden="true" />
        <div class="handoff-copy">
          <strong>已转接人工客服</strong>
          <span><code>{{ block.ticketNo }}</code> · {{ handoffText(block) }}</span>
          <span class="handoff-reason">转接原因：{{ block.reason }}</span>
        </div>
      </article>
    </template>

    <!-- choices are rendered last so they sit under cards regardless of block order -->
    <div v-for="(block, index) in choiceBlocks" :key="`choice-${index}`" class="choice-group">
      <p class="choice-prompt">{{ block.prompt }}</p>
      <div class="choice-row">
        <button
          v-for="option in block.options"
          :key="option.id"
          type="button"
          class="choice-btn"
          :class="{ primary: option.primary && !selectedChoice, selected: isChoiceSelected(option) }"
          :disabled="!interactive || Boolean(selectedChoice)"
          :aria-pressed="isChoiceSelected(option)"
          @click="emit('choose', option)"
        >
          {{ option.label }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.blocks {
  display: grid;
  gap: 8px;
  width: 100%;
  margin-top: 10px;
}

.inline-card {
  width: 100%;
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.card-kicker {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--faint);
  font-size: 13px;
  font-weight: 500;
}

.order-main {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.order-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 1px;
}

.order-copy strong {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.order-copy span {
  color: var(--muted);
  font-size: 13px;
}

.order-copy code {
  margin-top: 1px;
  color: var(--faint);
  font-size: 12px;
}

.order-side {
  flex: none;
  display: grid;
  justify-items: end;
  gap: 5px;
}

.order-price {
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.order-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 5px;
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px solid var(--rule);
  color: var(--faint);
  font-size: 12px;
  line-height: 1.5;
}

.order-foot svg {
  flex: none;
}

.foot-address {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* order picker */
.picker {
  display: grid;
  gap: 6px;
}

.picker-note {
  color: var(--faint);
  font-size: 13px;
}

.picker-list {
  display: grid;
  gap: 6px;
}

.pick-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 9px 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
  text-align: left;
  transition:
    border-color var(--t-hover) ease,
    background-color var(--t-hover) ease;
}

.pick-row.clickable {
  cursor: pointer;
}

.pick-row.clickable:hover {
  border-color: #b9c8df;
  background: var(--raised);
}

.pick-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}

.pick-copy strong {
  overflow: hidden;
  font-size: 13px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pick-copy span {
  overflow: hidden;
  color: var(--faint);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pick-side {
  flex: none;
  display: flex;
  align-items: center;
  gap: 7px;
}

.pick-price {
  font-size: 13px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.pick-chevron {
  flex: none;
  color: var(--faint);
}

/* logistics */
.logi-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 7px;
  color: var(--muted);
  font-size: 13px;
}

.logi-head strong {
  color: var(--text);
  font-weight: 600;
}

.logi-head code {
  flex: 1;
  min-width: 0;
  color: var(--faint);
  overflow: hidden;
  text-overflow: ellipsis;
}

.logi-events {
  display: grid;
  gap: 9px;
  margin-top: 11px;
  padding-top: 11px;
  border-top: 1px solid var(--rule);
}

.logi-events li {
  display: grid;
  grid-template-columns: 74px 10px minmax(0, 1fr);
  gap: 7px;
  align-items: start;
}

.logi-events time {
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  line-height: 1.6;
  white-space: nowrap;
}

.logi-dot {
  width: 7px;
  height: 7px;
  margin-top: 5px;
  border-radius: 50%;
  background: var(--control);
}

.logi-events li.latest .logi-dot {
  background: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.logi-copy {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 6px;
  min-width: 0;
}

.logi-copy strong {
  color: var(--muted);
  font-size: 13px;
  font-weight: 400;
  line-height: 1.55;
}

.logi-events li.latest .logi-copy strong {
  color: var(--text);
  font-weight: 500;
}

.logi-copy span {
  color: var(--faint);
  font-size: 12px;
  line-height: 1.7;
}

/* eligibility */
.elig-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.elig-text {
  margin-top: 8px;
  color: var(--text);
  font-size: 13px;
  line-height: 1.65;
}

.elig-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 10px;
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

.elig-version {
  margin-left: auto;
  color: var(--faint);
  font-family: var(--mono);
  font-size: 11.5px;
  white-space: nowrap;
}

/* ticket */
.ticket-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ticket-no {
  display: block;
  margin-top: 7px;
  color: var(--accent-strong);
  font-size: 13px;
  font-weight: 500;
}

.ticket-title {
  margin-top: 2px;
  color: var(--text);
  font-size: 13.5px;
  font-weight: 500;
  line-height: 1.5;
}

.ticket-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 8px;
  margin-top: 9px;
}

.ticket-owner {
  color: var(--faint);
  font-size: 13px;
}

.ticket-link {
  margin-left: auto;
  font-size: 12px;
}

/* handoff */
.handoff-card {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  background: #fbfcfe;
}

.handoff-icon {
  flex: none;
  margin-top: 2px;
  color: var(--accent);
}

.handoff-copy {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.handoff-copy strong {
  font-size: 13px;
  font-weight: 600;
}

.handoff-copy span {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.handoff-copy code {
  color: var(--accent-strong);
  font-size: 12.5px;
}

.handoff-reason {
  color: var(--faint) !important;
}

/* choices */
.choice-group {
  display: grid;
  gap: 7px;
  padding-top: 2px;
}

.choice-prompt {
  color: var(--faint);
  font-size: 13px;
}

.choice-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.choice-btn {
  min-height: 34px;
  padding: 0 13px;
  border: 1px solid var(--control);
  border-radius: 999px;
  background: var(--surface);
  color: var(--text);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.2;
  transition:
    background-color var(--t-hover) ease,
    border-color var(--t-hover) ease,
    color var(--t-hover) ease,
    transform var(--t-press) var(--ease-out);
}

.choice-btn:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent-strong);
  background: var(--accent-soft);
}

.choice-btn:active:not(:disabled) {
  transform: translateY(1px);
}

.choice-btn.primary {
  border-color: var(--accent);
  background: var(--accent);
  color: #fff;
}

.choice-btn.primary:hover:not(:disabled) {
  background: var(--accent-strong);
  border-color: var(--accent-strong);
  color: #fff;
}

.choice-btn.selected,
.choice-btn:disabled.selected {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-strong);
  opacity: 1;
}

.choice-btn:disabled:not(.selected) {
  opacity: 0.55;
}

@media (max-width: 480px) {
  .order-main {
    gap: 8px;
  }

  .order-side {
    gap: 4px;
  }

  .elig-version {
    margin-left: 0;
  }
}
</style>
