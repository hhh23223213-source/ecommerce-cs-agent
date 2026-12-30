<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ChevronRight, MessageSquareText } from '@lucide/vue'
import ProductThumb from '@/components/ProductThumb.vue'
import RichBlocks from '@/components/chat/RichBlocks.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import type { AfterSalesStatus, MessageBlock, Order } from '@/types/domain'
import { CURRENT_CUSTOMER_ID, CURRENT_CUSTOMER_NAME } from '@/domain/constants'
import { dateTimeOf, formatMoney, fullDateTimeOf } from '@/domain/format'
import { orderStatusTone, type PillTone } from '@/domain/display'

type FilterKey = 'all' | 'open' | 'signed'

const route = useRoute()
const router = useRouter()
const catalog = useCatalogStore()
const ticketStore = useTicketStore()

const orders = computed<Order[]>(() => catalog.customerOrders(CURRENT_CUSTOMER_ID))
const filter = ref<FilterKey>('all')
const selectedId = ref<string>('')
const detailEl = ref<HTMLElement | null>(null)

const filters = computed<Array<{ key: FilterKey; label: string; count: number }>>(() => [
  { key: 'all', label: '全部', count: orders.value.length },
  { key: 'open', label: '待收货', count: orders.value.filter((order) => order.status === '待发货' || order.status === '运输中').length },
  { key: 'signed', label: '已签收', count: orders.value.filter((order) => Boolean(order.signedAt)).length },
])

const filteredOrders = computed<Order[]>(() => {
  if (filter.value === 'open') return orders.value.filter((order) => order.status === '待发货' || order.status === '运输中')
  if (filter.value === 'signed') return orders.value.filter((order) => Boolean(order.signedAt))
  return orders.value
})

const detailOrder = computed<Order | null>(
  () => orders.value.find((order) => order.id === selectedId.value) ?? null,
)

const detailBlocks = computed<MessageBlock[]>(() =>
  detailOrder.value?.logistics ? [{ type: 'logistics', orderId: detailOrder.value.id }] : [],
)

const relatedTicket = computed(() => {
  if (!detailOrder.value) return null
  return (
    ticketStore
      .ticketsOfCustomer(CURRENT_CUSTOMER_ID)
      .find((ticket) => ticket.orderId === detailOrder.value?.id && ticket.intent !== 'OTHER') ?? null
  )
})

const goodsSubtotal = computed(() => {
  const order = detailOrder.value
  if (!order) return 0
  return order.items.reduce((sum, item) => sum + item.qty * item.unitPrice, 0)
})

function afterSalesTone(status: AfterSalesStatus): PillTone {
  if (status === '已完成') return 'pos'
  if (status === '已驳回') return 'neg'
  if (status === '退款处理中') return 'accent'
  return 'warn'
}

function readQueryOrder(): string | null {
  const value = route.query.order
  return typeof value === 'string' ? value : null
}

function syncFromQuery(): void {
  const wanted = readQueryOrder()
  if (wanted && orders.value.some((order) => order.id === wanted)) {
    selectedId.value = wanted
    if (filter.value !== 'all' && !filteredOrders.value.some((order) => order.id === wanted)) {
      filter.value = 'all'
    }
    return
  }
  if (!filteredOrders.value.some((order) => order.id === selectedId.value)) {
    const preferred = filteredOrders.value.find((order) => order.id === 'o-1004')
    selectedId.value = (preferred ?? filteredOrders.value[0])?.id ?? ''
  }
}

function selectFilter(key: FilterKey): void {
  filter.value = key
  if (!filteredOrders.value.some((order) => order.id === selectedId.value)) {
    const first = filteredOrders.value[0]
    if (first) selectOrder(first.id, false)
  }
}

function selectOrder(orderId: string, shouldScroll = true): void {
  selectedId.value = orderId
  if (readQueryOrder() !== orderId) {
    void router.replace({ path: '/portal/orders', query: { order: orderId } })
  }
  if (shouldScroll && typeof window !== 'undefined' && window.innerWidth <= 900) {
    void nextTick(() => detailEl.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }
}

watch(
  () => route.query.order,
  () => syncFromQuery(),
  { immediate: true },
)
</script>

<template>
  <section class="orders-view" aria-labelledby="orders-title">
    <header class="page-head">
      <div>
        <h1 id="orders-title">我的订单</h1>
        <p class="page-sub">{{ CURRENT_CUSTOMER_NAME }}的 {{ orders.length }} 笔订单 · 仅展示当前账号数据</p>
      </div>
      <RouterLink to="/portal/chat" class="btn">
        <MessageSquareText :size="15" aria-hidden="true" />
        咨询在线售后
      </RouterLink>
    </header>

    <div class="orders-grid">
      <section class="orders-panel" aria-label="订单列表">
        <div class="tabs order-tabs" role="tablist" aria-label="订单状态筛选">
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

        <ul v-if="filteredOrders.length > 0" class="order-list">
          <li v-for="order in filteredOrders" :key="order.id">
            <button
              type="button"
              class="order-row"
              :class="{ selected: order.id === selectedId }"
              :aria-pressed="order.id === selectedId"
              @click="selectOrder(order.id)"
            >
              <ProductThumb :art="order.items[0]!.art" :size="46" />
              <span class="row-copy">
                <strong>{{ order.items[0]!.shortName }}<template v-if="order.items.length > 1"> 等 {{ order.items.length }} 件</template></strong>
                <span class="row-meta">
                  <code>{{ order.orderNo }}</code>
                  <span class="row-sep" aria-hidden="true">·</span>
                  <span>{{ order.signedAt ? `签收 ${dateTimeOf(order.signedAt)}` : `付款 ${dateTimeOf(order.paidAt ?? order.placedAt)}` }}</span>
                </span>
              </span>
              <span class="row-side">
                <span class="row-price">{{ formatMoney(order.total) }}</span>
                <span class="pill sm" :class="orderStatusTone(order.status)">{{ order.status }}</span>
              </span>
              <ChevronRight :size="16" class="row-chevron" aria-hidden="true" />
            </button>
          </li>
        </ul>
        <EmptyState
          v-else
          title="这个筛选下没有订单"
          description="切换到「全部」查看你账号下的全部订单。"
        />
      </section>

      <aside ref="detailEl" class="order-detail" aria-label="订单详情">
        <template v-if="detailOrder">
          <header class="detail-head">
            <div class="detail-title">
              <span class="detail-kicker">订单详情</span>
              <h2>{{ detailOrder.orderNo }}</h2>
              <span class="pill" :class="orderStatusTone(detailOrder.status)">{{ detailOrder.status }}</span>
            </div>
            <p class="detail-total">
              实付 <strong>{{ formatMoney(detailOrder.total) }}</strong>
            </p>
          </header>

          <section class="detail-section" aria-labelledby="items-title">
            <h3 id="items-title" class="detail-section-title">商品与金额</h3>
            <ul class="item-list">
              <li v-for="item in detailOrder.items" :key="`${detailOrder.id}-${item.productId}`" class="item-row">
                <ProductThumb :art="item.art" :size="42" />
                <div class="item-copy">
                  <strong>{{ item.name }}</strong>
                  <span>{{ item.spec }} · ×{{ item.qty }}</span>
                </div>
                <span class="item-price">{{ formatMoney(item.unitPrice * item.qty) }}</span>
              </li>
            </ul>
            <dl class="amount-list">
              <div>
                <dt>商品合计</dt>
                <dd>{{ formatMoney(goodsSubtotal) }}</dd>
              </div>
              <div>
                <dt>运费</dt>
                <dd>{{ detailOrder.shippingFee === 0 ? '免运费' : formatMoney(detailOrder.shippingFee) }}</dd>
              </div>
              <div v-if="detailOrder.discount > 0">
                <dt>优惠</dt>
                <dd>−{{ formatMoney(detailOrder.discount) }}</dd>
              </div>
              <div class="amount-total">
                <dt>实付金额</dt>
                <dd>{{ formatMoney(detailOrder.total) }}</dd>
              </div>
            </dl>
          </section>

          <section class="detail-section" aria-labelledby="logistics-title">
            <h3 id="logistics-title" class="detail-section-title">物流轨迹</h3>
            <div v-if="detailOrder.logistics" class="logistics-embed">
              <RichBlocks :blocks="detailBlocks" :interactive="false" :link-tickets="false" />
            </div>
            <p v-else class="detail-empty">
              仓库备货中，尚未生成快递单号。发出后物流轨迹会显示在这里。
            </p>
          </section>

          <section class="detail-section" aria-labelledby="info-title">
            <h3 id="info-title" class="detail-section-title">收货与时间</h3>
            <dl class="kv">
              <div class="kv-row">
                <dt>收货人</dt>
                <dd>{{ detailOrder.receiverMasked }}</dd>
              </div>
              <div class="kv-row">
                <dt>收货地址</dt>
                <dd>{{ detailOrder.addressMasked }}</dd>
              </div>
              <div class="kv-row">
                <dt>下单时间</dt>
                <dd>{{ fullDateTimeOf(detailOrder.placedAt) }}</dd>
              </div>
              <div class="kv-row">
                <dt>付款时间</dt>
                <dd>{{ detailOrder.paidAt ? fullDateTimeOf(detailOrder.paidAt) : '—' }}</dd>
              </div>
              <div class="kv-row">
                <dt>签收时间</dt>
                <dd>{{ detailOrder.signedAt ? fullDateTimeOf(detailOrder.signedAt) : '—' }}</dd>
              </div>
            </dl>
          </section>

          <section class="detail-section" aria-labelledby="aftersales-title">
            <h3 id="aftersales-title" class="detail-section-title">售后状态</h3>
            <div v-if="detailOrder.afterSales" class="aftersale-box">
              <div class="aftersale-head">
                <strong>{{ detailOrder.afterSales.type }}申请</strong>
                <span class="pill sm" :class="afterSalesTone(detailOrder.afterSales.status)">{{ detailOrder.afterSales.status }}</span>
              </div>
              <p>{{ detailOrder.afterSales.note }}。</p>
              <div class="aftersale-foot">
                <span>申请于 {{ dateTimeOf(detailOrder.afterSales.appliedAt) }}</span>
                <span>退款金额 {{ formatMoney(detailOrder.afterSales.refundAmount ?? detailOrder.total) }}</span>
                <RouterLink
                  v-if="relatedTicket"
                  class="link"
                  :to="{ path: '/portal/tickets', query: { ticket: relatedTicket.id } }"
                >
                  查看工单
                  <ChevronRight :size="13" aria-hidden="true" />
                </RouterLink>
              </div>
            </div>
            <div v-else class="aftersale-empty">
              <p>这笔订单暂时没有售后申请。如果商品有退换货或质量问题，可以先让澄舟帮你判断。</p>
              <RouterLink to="/portal/chat" class="btn sm">
                <MessageSquareText :size="14" aria-hidden="true" />
                去问在线售后
              </RouterLink>
            </div>
          </section>
        </template>
        <EmptyState v-else title="请选择一笔订单" description="从左侧列表选择订单后，这里会显示商品、物流与售后状态。" />
      </aside>
    </div>
  </section>
</template>

<style scoped>
.orders-view {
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

.orders-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 416px;
  gap: 24px;
  align-items: start;
}

.orders-panel {
  min-width: 0;
}

.order-tabs {
  padding: 0 4px;
}

.order-list {
  padding: 6px 0;
}

.order-row {
  position: relative;
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 76px;
  padding: 11px 12px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text);
  text-align: left;
  transition: background-color var(--t-hover) ease;
}

.order-row + .order-row {
  margin-top: 2px;
}

.order-list li + li .order-row {
  border-top: 1px solid var(--rule);
  border-radius: 0;
}

.order-row:hover {
  background: var(--raised);
}

.order-row.selected {
  background: var(--active);
  border-top-color: transparent;
  border-radius: 8px;
}

.order-row.selected::before {
  content: '';
  position: absolute;
  top: 12px;
  bottom: 12px;
  left: 0;
  width: 2px;
  border-radius: 2px;
  background: var(--accent);
}

.order-list li + li .order-row.selected {
  border-top-color: transparent;
}

.row-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 4px;
}

.row-copy strong {
  overflow: hidden;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-meta {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  color: var(--faint);
  font-size: 13px;
  white-space: nowrap;
}

.row-meta code {
  font-size: 12.5px;
  color: var(--muted);
}

.row-sep {
  color: var(--control);
}

.row-side {
  flex: none;
  display: grid;
  justify-items: end;
  gap: 5px;
}

.row-price {
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.row-chevron {
  flex: none;
  color: var(--control);
}

.order-row.selected .row-chevron {
  color: var(--accent);
}

.order-detail {
  position: sticky;
  top: 68px;
  min-width: 0;
  display: grid;
  gap: 20px;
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
  padding-bottom: 14px;
  border-bottom: 1px solid var(--rule);
}

.detail-title {
  display: grid;
  justify-items: start;
  gap: 4px;
  min-width: 0;
}

.detail-kicker {
  color: var(--faint);
  font-size: 13px;
}

.detail-title h2 {
  font-family: var(--mono);
  font-size: 16px;
  font-weight: 500;
  letter-spacing: -0.01em;
  overflow-wrap: anywhere;
}

.detail-total {
  flex: none;
  color: var(--muted);
  font-size: 13px;
  white-space: nowrap;
}

.detail-total strong {
  display: block;
  margin-top: 1px;
  color: var(--text);
  font-size: 20px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.detail-section {
  display: grid;
  gap: 10px;
}

.detail-section + .detail-section {
  padding-top: 18px;
  border-top: 1px solid var(--rule);
}

.detail-section-title {
  color: var(--muted);
  font-size: 13px;
  font-weight: 600;
}

.item-list {
  display: grid;
  gap: 10px;
}

.item-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.item-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}

.item-copy strong {
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
}

.item-copy span {
  color: var(--faint);
  font-size: 13px;
}

.item-price {
  flex: none;
  font-size: 13px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.amount-list {
  display: grid;
  gap: 6px;
  margin-top: 2px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--raised);
}

.amount-list > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  color: var(--muted);
  font-size: 13px;
}

.amount-list dd {
  font-variant-numeric: tabular-nums;
}

.amount-list .amount-total {
  margin-top: 2px;
  padding-top: 7px;
  border-top: 1px solid var(--border);
  color: var(--text);
  font-size: 13px;
  font-weight: 600;
}

.logistics-embed :deep(.inline-card) {
  padding: 0;
  border: 0;
  background: transparent;
}

.logistics-embed :deep(.logi-events) {
  margin-top: 10px;
}

.detail-empty {
  padding: 14px;
  border: 1px dashed var(--control);
  border-radius: 8px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.kv {
  display: grid;
}

.kv-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  min-height: 30px;
  padding: 5px 0;
  border-bottom: 1px solid var(--rule);
  font-size: 13px;
  line-height: 1.5;
}

.kv-row:last-child {
  border-bottom: 0;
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

.aftersale-box {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--raised);
}

.aftersale-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.aftersale-head strong {
  font-size: 13px;
  font-weight: 600;
}

.aftersale-box p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.aftersale-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 10px;
  color: var(--faint);
  font-size: 12px;
}

.aftersale-foot .link {
  margin-left: auto;
  font-size: 12px;
}

.aftersale-empty {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px;
  border: 1px dashed var(--control);
  border-radius: 8px;
}

.aftersale-empty p {
  flex: 1;
  min-width: 180px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

@media (max-width: 980px) {
  .orders-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .order-detail {
    position: static;
    scroll-margin-top: 64px;
  }
}

@media (max-width: 600px) {
  .orders-view {
    padding: 16px;
  }

  .page-head h1 {
    font-size: 20px;
  }

  .order-row {
    flex-wrap: wrap;
    row-gap: 8px;
    padding: 12px 10px;
  }

  .row-copy {
    flex-basis: calc(100% - 60px);
  }

  .row-side {
    margin-left: 58px;
    grid-auto-flow: column;
    align-items: center;
    gap: 8px;
  }

  .row-chevron {
    margin-left: auto;
  }

  .order-detail {
    padding: 16px;
  }
}
</style>
