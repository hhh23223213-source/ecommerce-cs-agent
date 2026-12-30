<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  Circle,
  CircleCheck,
  CircleDot,
  PanelRight,
  PhoneCall,
  Plus,
  ShieldCheck,
  X,
} from '@lucide/vue'
import BrandMark from '@/components/BrandMark.vue'
import ProductThumb from '@/components/ProductThumb.vue'
import ChatComposer from '@/components/chat/ChatComposer.vue'
import MessageItem from '@/components/chat/MessageItem.vue'
import { useChatStore } from '@/stores/chat'
import { useCatalogStore } from '@/stores/catalog'
import { useUiStore } from '@/stores/ui'
import { DECISION_LABEL, INTENT_LABEL, type EligibilityDecision } from '@/types/domain'
import { CURRENT_CUSTOMER_NAME } from '@/domain/constants'
import { dateTimeOf, formatMoney } from '@/domain/format'
import { orderStatusTone, type PillTone } from '@/domain/display'

const chat = useChatStore()
const catalog = useCatalogStore()
const ui = useUiStore()

const customerName = computed(() => catalog.profile?.name ?? CURRENT_CUSTOMER_NAME)

const draft = ref('')
const asideOpen = ref(false)
const threadEl = ref<HTMLDivElement | null>(null)

const quickPrompts = ['耳机拆封了还能退吗？', '我的双肩包到哪了？', '退款怎么还没到账？', '转人工客服']

const headerSubtitle = computed(() => {
  switch (chat.mode) {
    case 'handoff':
      return '已转交人工客服，正在排队等待接入'
    case 'human':
      return `人工客服 ${chat.linkedTicket?.assignedTo ?? '周予安'} 正在处理，Agent 自动回复已暂停`
    case 'resolved':
      return '工单已解决，可开始新的会话'
    default:
      return chat.session.pending ? '澄舟 Agent 正在接待 · 还差一项信息需要确认' : '澄舟 Agent 正在接待 · 仅可查询本人订单与已生效政策'
  }
})

const stateChip = computed<{ label: string; tone: PillTone }>(() => {
  switch (chat.mode) {
    case 'handoff':
      return { label: '已转人工', tone: 'warn' }
    case 'human':
      return { label: '人工处理中', tone: 'accent' }
    case 'resolved':
      return { label: '已解决', tone: 'pos' }
    default:
      return { label: 'Agent 接待中', tone: 'accent' }
  }
})

const lastEligibility = computed(() => {
  for (let index = chat.messages.length - 1; index >= 0; index -= 1) {
    const message = chat.messages[index]
    const block = message?.blocks?.find((entry) => entry.type === 'eligibility')
    if (block && block.type === 'eligibility') return block.result.decision
  }
  return null
})

const lastIntentLabel = computed(() => {
  for (let index = chat.messages.length - 1; index >= 0; index -= 1) {
    const message = chat.messages[index]
    if (message?.role === 'assistant' && message.intent) return INTENT_LABEL[message.intent]
  }
  return '待识别'
})

const citationCount = computed(() => {
  const keys = new Set<string>()
  for (const message of chat.messages) {
    for (const citation of message.citations ?? []) keys.add(`${citation.docId}/${citation.chunkId}`)
  }
  return keys.size
})

interface ChainStep {
  label: string
  detail: string
  state: 'done' | 'active' | 'todo'
}

const steps = computed<ChainStep[]>(() => {
  const messages = chat.messages
  const usedTool = (tool: string): boolean => messages.some((message) => message.traces?.some((trace) => trace.tool === tool))
  const hasPolicy = citationCount.value > 0 || usedTool('search_policy')
  const orderChecked = Boolean(chat.contextOrder) || usedTool('get_order_detail') || usedTool('get_my_orders')
  const eligibilitySeen = lastEligibility.value !== null || usedTool('check_after_sales_eligibility')
  const linked = chat.linkedTicket

  const orderItem = chat.contextOrder?.items[0]
  const eligibilityPending =
    Boolean(chat.session.pending) ||
    Boolean(chat.session.readyToApply) ||
    lastEligibility.value === 'NEED_MORE_INFO'

  let eligibilityDetail = '按需触发规则引擎'
  if (lastEligibility.value) eligibilityDetail = `预判结果：${DECISION_LABEL[lastEligibility.value as EligibilityDecision]}`
  if (chat.session.pending) eligibilityDetail = '等待确认商品状态'
  if (chat.session.readyToApply) eligibilityDetail = '初步符合，等待确认是否提交'

  let ticketDetail = '尚未创建'
  let ticketState: ChainStep['state'] = 'todo'
  if (linked) {
    ticketDetail = `${linked.ticketNo} · ${linked.status}`
    ticketState = linked.status === '已解决' ? 'done' : 'active'
  }

  return [
    {
      label: '核对订单',
      detail: orderChecked && orderItem ? `${orderItem.shortName} · 归属校验通过` : '等待识别订单',
      state: orderChecked ? 'done' : 'todo',
    },
    {
      label: '检索政策',
      detail: hasPolicy ? `已引用 ${citationCount.value} 条已生效政策片段` : '等待识别问题意图',
      state: hasPolicy ? 'done' : 'todo',
    },
    {
      label: '资格预判',
      detail: eligibilityDetail,
      state: eligibilitySeen || eligibilityPending ? (eligibilityPending ? 'active' : 'done') : 'todo',
    },
    {
      label: '工单 / 人工',
      detail: ticketDetail,
      state: ticketState,
    },
  ]
})

const asideOrder = computed(() => chat.contextOrder)

function handleSend(text: string): void {
  void chat.sendMessage(text)
}

function handleQuick(text: string): void {
  if (chat.isThinking || !chat.canSend || chat.mode !== 'agent') return
  void chat.sendMessage(text)
}

async function handleNewSession(): Promise<void> {
  const created = await chat.newSession()
  draft.value = ''
  asideOpen.value = false
  if (created) {
    ui.notify('已开始新的会话', 'info')
    await nextTick()
    scrollToTop()
  } else if (chat.error) {
    ui.notify(chat.error, 'error')
  }
}

function prefersReducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

function scrollToBottom(smooth: boolean): void {
  const el = threadEl.value
  if (!el) return
  el.scrollTo({ top: el.scrollHeight, behavior: smooth && !prefersReducedMotion() ? 'smooth' : 'auto' })
}

/** Align the latest customer turn to the top of the thread so the question and its answer read together. */
function alignLatestExchange(smooth: boolean): boolean {
  const el = threadEl.value
  if (!el) return false
  const nodes = el.querySelectorAll<HTMLElement>('.msg.role-customer')
  const target = nodes.length > 0 ? nodes[nodes.length - 1] : undefined
  if (!target) return false
  if (el.scrollHeight <= el.clientHeight + 4) return true
  const top = target.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop
  el.scrollTo({ top: Math.max(0, top - 6), behavior: smooth && !prefersReducedMotion() ? 'smooth' : 'auto' })
  return true
}

function scrollToTop(): void {
  threadEl.value?.scrollTo({ top: 0, behavior: 'auto' })
}

async function scrollAfterUpdate(): Promise<void> {
  await nextTick()
  const list = chat.messages
  if (list.length <= 1) {
    // Fresh session: keep the greeting + welcome panel anchored at the top so nothing is cut off.
    scrollToTop()
    return
  }
  const last = list[list.length - 1]
  const previous = list[list.length - 2]
  if (!chat.isThinking && last?.role === 'assistant' && previous?.role === 'customer' && alignLatestExchange(true)) {
    return
  }
  scrollToBottom(true)
}

watch(
  () => [chat.messages.length, chat.isThinking, chat.mode, chat.linkedTicket?.status],
  () => {
    void scrollAfterUpdate()
  },
  { flush: 'post' },
)

function settleScroll(): void {
  if (chat.messages.length <= 1) scrollToTop()
  else if (!alignLatestExchange(false)) scrollToBottom(false)
}

async function retryLoad(): Promise<void> {
  await chat.ensureLoaded(true)
  if (!chat.loaded) return
  chat.startPolling(4000)
  await nextTick()
  settleScroll()
}

onMounted(async () => {
  await chat.ensureLoaded(true)
  if (!chat.loaded) return
  chat.startPolling(4000)
  await nextTick()
  settleScroll()
})

onUnmounted(() => {
  chat.stopPolling()
})
</script>

<template>
  <section class="chat-view" aria-labelledby="chat-title">
    <div v-if="!chat.loaded" class="area-state chat-loading" role="status" aria-live="polite">
      <template v-if="chat.error">
        <strong>暂时无法加载会话</strong>
        <p>{{ chat.error }}</p>
        <button type="button" class="btn sm" @click="retryLoad">重新连接</button>
      </template>
      <template v-else>
        <span class="spinner" aria-hidden="true"></span>
        <p>正在连接售后助手…</p>
      </template>
    </div>

    <template v-else>
    <div class="chat-main">
      <header class="chat-head">
        <div class="chat-heading">
          <div class="title-line">
            <h1 id="chat-title">在线售后</h1>
            <span class="pill" :class="stateChip.tone">{{ stateChip.label }}</span>
          </div>
          <p class="chat-sub">{{ headerSubtitle }}</p>
        </div>
        <div class="chat-actions">
          <button
            type="button"
            class="btn ghost sm aside-toggle"
            aria-label="打开订单与依据"
            :aria-expanded="asideOpen"
            @click="asideOpen = true"
          >
            <PanelRight :size="15" aria-hidden="true" />
            订单与依据
          </button>
          <button type="button" class="btn ghost sm" @click="handleNewSession">
            <Plus :size="15" aria-hidden="true" />
            新会话
          </button>
        </div>
      </header>

      <div ref="threadEl" class="chat-thread" role="log" aria-live="polite" aria-label="售后对话记录">
        <div class="thread-inner">
          <p class="thread-note">
            <ShieldCheck :size="13" aria-hidden="true" />
            本次对话仅可访问 {{ customerName }} 本人的订单与工单
          </p>

          <MessageItem
            v-for="message in chat.messages"
            :key="message.id"
            :message="message"
            perspective="consumer"
            :customer-name="customerName"
            :interactive-choices="chat.mode === 'agent' && !chat.isThinking"
            @choose="chat.choose"
            @pick-order="chat.pickOrder"
          />

          <section
            v-if="chat.mode === 'agent' && chat.messages.length <= 1 && !chat.isThinking"
            class="chat-welcome"
            aria-label="可以这样开始"
          >
            <div class="welcome-copy">
              <p class="welcome-label">澄舟 Agent · 受控售后助手</p>
              <h2>今天需要处理哪一笔订单的售后？</h2>
              <p class="welcome-sub">
                我会先核对你的订单，再检索已生效的售后政策；资格预判由规则引擎给出，质量争议与资金操作交由人工处理。
              </p>
            </div>
            <div class="welcome-grid">
              <button type="button" class="welcome-card" @click="handleQuick('耳机拆封了还能退吗？')">
                <strong>退换货资格预判</strong>
                <span>拆封、激活、超期，逐条按规则判断</span>
              </button>
              <button type="button" class="welcome-card" @click="handleQuick('我的双肩包到哪了？')">
                <strong>查订单与物流</strong>
                <span>只读本人订单，展示最新物流节点</span>
              </button>
              <button type="button" class="welcome-card" @click="handleQuick('退款怎么还没到账？')">
                <strong>退款进度</strong>
                <span>说明当前真实节点，不承诺已到账</span>
              </button>
            </div>
          </section>

          <div v-if="chat.isThinking" class="thinking-row" role="status" aria-live="polite">
            <BrandMark :size="24" />
            <div class="thinking-copy">
              <span class="thinking-dots" aria-hidden="true"><i></i><i></i><i></i></span>
              <span>{{ chat.thinkingLabel }}</span>
            </div>
          </div>
        </div>
      </div>

      <footer class="chat-foot">
        <div class="chat-foot-inner">
          <div v-if="chat.mode === 'agent'" class="quick-row" aria-label="快捷提问">
            <span class="quick-label">快捷提问</span>
            <button
              v-for="prompt in quickPrompts"
              :key="prompt"
              type="button"
              class="quick-chip"
              :disabled="chat.isThinking"
              @click="handleQuick(prompt)"
            >
              {{ prompt }}
            </button>
          </div>

          <div v-if="chat.mode === 'resolved'" class="state-panel" role="status">
            <CircleCheck :size="17" aria-hidden="true" />
            <div class="state-copy">
              <strong>这张工单已经解决</strong>
              <p>如果问题再次出现，或者还有其他订单需要处理，可以开始一个新的会话。</p>
            </div>
            <button type="button" class="btn primary sm" @click="handleNewSession">
              <Plus :size="14" aria-hidden="true" />
              开始新会话
            </button>
          </div>

          <template v-else>
            <div v-if="chat.mode === 'handoff' || chat.mode === 'human'" class="state-panel compact" role="status">
              <PhoneCall :size="16" aria-hidden="true" />
              <div class="state-copy">
                <strong>{{ chat.mode === 'handoff' ? '已转接人工客服，正在等待接入' : `人工客服 ${chat.linkedTicket?.assignedTo} 正在处理` }}</strong>
                <p>
                  {{
                    chat.mode === 'handoff'
                      ? '当前排队第 1 位，预计 2 分钟内接入；你可以继续补充信息，人工客服会看到。'
                      : '人工客服已接管，Agent 自动回复已暂停；你的消息会直接进入工单。'
                  }}
                </p>
              </div>
            </div>

            <ChatComposer
              v-model="draft"
              :disabled="chat.isThinking || !chat.canSend"
              :placeholder="
                chat.mode === 'agent'
                  ? '描述你遇到的售后问题…'
                  : chat.mode === 'handoff'
                    ? '补充信息，人工客服接入后可见…'
                    : '回复人工客服…'
              "
              @send="handleSend"
            />
            <p class="foot-note">
              澄舟 Agent 依据订单数据与已生效政策答复；资格预判不等于最终审核结果，质量争议与资金操作会转人工处理。
            </p>
          </template>
        </div>
      </footer>

      <button
        v-if="asideOpen"
        type="button"
        class="aside-scrim"
        aria-label="关闭订单与依据"
        @click="asideOpen = false"
      ></button>
    </div>

    <aside class="chat-aside" :class="{ open: asideOpen }" aria-label="订单与依据">
      <header class="aside-head">
        <h2>订单与依据</h2>
        <button type="button" class="icon-btn sm aside-close" aria-label="关闭订单与依据" @click="asideOpen = false">
          <X />
        </button>
      </header>

      <section class="aside-section" aria-labelledby="chain-title">
        <p id="chain-title" class="aside-kicker">处理链</p>
        <ol class="chain">
          <li v-for="step in steps" :key="step.label" :class="step.state">
            <CircleCheck v-if="step.state === 'done'" :size="17" class="chain-icon" aria-hidden="true" />
            <CircleDot v-else-if="step.state === 'active'" :size="17" class="chain-icon" aria-hidden="true" />
            <Circle v-else :size="17" class="chain-icon" aria-hidden="true" />
            <div class="chain-copy">
              <strong>{{ step.label }}</strong>
              <span>{{ step.detail }}</span>
            </div>
          </li>
        </ol>
      </section>

      <section class="aside-section" aria-labelledby="order-title">
        <p id="order-title" class="aside-kicker">正在核对的订单</p>
        <div v-if="asideOrder" class="context-order">
          <div class="context-main">
            <ProductThumb :art="asideOrder.items[0]!.art" :size="42" />
            <div class="context-copy">
              <strong>{{ asideOrder.items[0]!.shortName }}<template v-if="asideOrder.items.length > 1"> 等 {{ asideOrder.items.length }} 件</template></strong>
              <code>{{ asideOrder.orderNo }}</code>
            </div>
            <span class="context-price">{{ formatMoney(asideOrder.total) }}</span>
          </div>
          <div class="context-foot">
            <span class="pill sm" :class="orderStatusTone(asideOrder.status)">{{ asideOrder.status }}</span>
            <span v-if="asideOrder.signedAt">签收 {{ dateTimeOf(asideOrder.signedAt) }}</span>
            <span v-else-if="asideOrder.paidAt">付款 {{ dateTimeOf(asideOrder.paidAt) }}</span>
          </div>
        </div>
        <p v-else class="aside-empty">暂未关联订单。告诉我是哪件商品或订单号后，这里会显示核对到的订单。</p>
      </section>

      <section class="aside-section" aria-labelledby="session-title">
        <p id="session-title" class="aside-kicker">本次会话</p>
        <dl class="kv">
          <div class="kv-row">
            <dt>关联工单</dt>
            <dd>{{ chat.linkedTicket ? chat.linkedTicket.ticketNo : '尚未创建' }}</dd>
          </div>
          <div class="kv-row">
            <dt>当前意图</dt>
            <dd>{{ lastIntentLabel }}</dd>
          </div>
          <div class="kv-row">
            <dt>已引用政策</dt>
            <dd>{{ citationCount }} 条</dd>
          </div>
          <div class="kv-row">
            <dt>处理状态</dt>
            <dd>{{ stateChip.label }}</dd>
          </div>
        </dl>
      </section>

      <div class="aside-note">
        <ShieldCheck :size="15" aria-hidden="true" />
        <p>订单查询由后端会话注入当前用户并校验归属；退款、赔付等资金操作不会由 Agent 直接执行。</p>
      </div>
    </aside>
    </template>
  </section>
</template>

<style scoped>
.chat-view {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 336px;
  height: 100%;
  min-height: 0;
  background: var(--surface);
}

.chat-loading {
  grid-column: 1 / -1;
}

.chat-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}

.chat-head {
  flex: none;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 24px 14px;
}

.title-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.chat-heading h1 {
  font-size: var(--fs-title);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.chat-sub {
  margin-top: 4px;
  color: var(--muted);
  font-size: 13px;
}

.chat-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: none;
}

.aside-toggle {
  display: none;
}

.chat-thread {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 4px 24px 10px;
  scroll-behavior: smooth;
}

.thread-inner {
  display: grid;
  gap: 20px;
  width: 100%;
  max-width: 720px;
  margin: 0 auto;
}

.thread-note {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  margin-top: 2px;
  color: var(--faint);
  font-size: 13px;
  text-align: center;
}

.thread-note svg {
  flex: none;
  color: var(--accent);
}

.thinking-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.thinking-copy {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 28px;
  color: var(--muted);
  font-size: 13px;
}

.thinking-dots {
  display: inline-flex;
  gap: 3px;
}

.thinking-dots i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--accent);
  animation: dot 1.1s infinite ease-in-out;
}

.thinking-dots i:nth-child(2) {
  animation-delay: 0.16s;
}

.thinking-dots i:nth-child(3) {
  animation-delay: 0.32s;
}

@keyframes dot {
  0%,
  80%,
  100% {
    opacity: 0.25;
    transform: translateY(0);
  }
  40% {
    opacity: 1;
    transform: translateY(-2px);
  }
}

.chat-foot {
  flex: none;
  padding: 10px 24px 12px;
  border-top: 1px solid var(--rule);
  background: var(--surface);
}

.chat-foot-inner {
  display: grid;
  gap: 8px;
  width: 100%;
  max-width: 720px;
  margin: 0 auto;
}

.quick-row {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow-x: auto;
  padding-bottom: 2px;
  scrollbar-width: none;
}

.quick-row::-webkit-scrollbar {
  display: none;
}

.quick-label {
  flex: none;
  margin-right: 2px;
  color: var(--faint);
  font-size: 13px;
}

.quick-chip {
  flex: none;
  height: 32px;
  padding: 0 11px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface);
  color: var(--muted);
  font-size: 13px;
  line-height: 1;
  white-space: nowrap;
  transition:
    border-color var(--t-hover) ease,
    background-color var(--t-hover) ease,
    color var(--t-hover) ease;
}

.quick-chip:hover:not(:disabled) {
  border-color: #b7c8e1;
  background: var(--accent-soft);
  color: var(--accent-strong);
}

.quick-chip:disabled {
  opacity: 0.55;
}

.foot-note {
  color: var(--faint);
  font-size: 12px;
  line-height: 1.55;
}

.state-panel {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--raised);
}

.state-panel > svg {
  flex: none;
  color: var(--accent);
}

.state-panel.compact {
  padding: 9px 12px;
}

.state-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 1px;
}

.state-copy strong {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.state-copy p {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.55;
}

/* ---------- aside ---------- */
.chat-aside {
  display: flex;
  flex-direction: column;
  gap: 22px;
  min-height: 0;
  padding: 18px 20px 20px;
  border-left: 1px solid var(--border);
  background: var(--surface);
  overflow-y: auto;
}

.aside-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.aside-head h2 {
  font-size: 14px;
  font-weight: 600;
}

.aside-close {
  display: none;
}

.aside-section {
  display: grid;
  gap: 9px;
}

.aside-kicker {
  color: var(--faint);
  font-size: 13px;
  font-weight: 500;
}

.chain {
  display: grid;
}

.chain li {
  position: relative;
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr);
  gap: 8px;
  padding: 6px 0;
}

.chain li:not(:last-child)::before {
  content: '';
  position: absolute;
  top: 25px;
  bottom: -8px;
  left: 8px;
  width: 1px;
  background: var(--rule);
}

.chain-icon {
  margin-top: 2px;
  color: var(--control);
}

.chain li.done .chain-icon {
  color: var(--accent);
}

.chain li.active .chain-icon {
  color: var(--accent);
}

.chain-copy {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.chain-copy strong {
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
}

.chain li.done .chain-copy strong,
.chain li.active .chain-copy strong {
  color: var(--text);
}

.chain li.active .chain-copy strong {
  color: var(--accent-strong);
}

.chain-copy span {
  color: var(--faint);
  font-size: 13px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.context-order {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.context-main {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}

.context-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}

.context-copy strong {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.context-copy code {
  color: var(--faint);
  font-size: 12px;
}

.context-price {
  flex: none;
  font-size: 13px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.context-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  color: var(--faint);
  font-size: 12px;
}

.aside-empty {
  padding: 12px;
  border: 1px dashed var(--control);
  border-radius: 8px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

.kv {
  display: grid;
}

.kv-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  min-height: 31px;
  padding: 6px 0;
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
  color: var(--text);
  text-align: right;
  overflow-wrap: anywhere;
}

.aside-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: auto;
  padding: 12px;
  border-radius: 8px;
  background: var(--raised);
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.aside-note svg {
  flex: none;
  margin-top: 2px;
  color: var(--accent);
}

.aside-scrim {
  display: none;
}

@media (max-width: 960px) {
  .chat-view {
    grid-template-columns: minmax(0, 1fr);
  }

  .aside-toggle {
    display: inline-flex;
  }

  .aside-close {
    display: inline-flex;
  }

  .chat-aside {
    position: absolute;
    top: 0;
    right: 0;
    bottom: 0;
    z-index: 25;
    width: min(336px, 88%);
    border-left: 1px solid var(--border);
    box-shadow: -12px 0 32px rgba(16, 24, 40, 0.12);
    transform: translateX(105%);
    visibility: hidden;
    transition:
      transform var(--t-ui) var(--ease-out),
      visibility 0s linear var(--t-ui);
  }

  .chat-aside.open {
    transform: none;
    visibility: visible;
    transition:
      transform var(--t-ui) var(--ease-out),
      visibility 0s linear 0s;
  }

  .aside-scrim {
    display: block;
    position: absolute;
    inset: 0;
    z-index: 20;
    border: 0;
    background: rgba(16, 24, 40, 0.28);
  }
}

@media (max-width: 600px) {
  .chat-head {
    padding: 14px 16px 10px;
  }

  .chat-heading h1 {
    font-size: 20px;
  }

  .chat-sub {
    font-size: 12px;
  }

  .chat-thread {
    padding: 2px 16px 8px;
  }

  .thread-inner {
    gap: 16px;
  }

  .thread-note {
    display: none;
  }

  .chat-foot {
    padding: 8px 16px 10px;
  }

  .foot-note {
    display: none;
  }

  .chat-actions .btn {
    padding: 0 7px;
  }

  .state-panel {
    flex-wrap: wrap;
  }

  .state-panel .btn {
    margin-left: 26px;
  }
}

.chat-welcome {
  display: grid;
  gap: 14px;
  margin-top: 4px;
  padding: 20px 22px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--raised);
}

.welcome-copy {
  display: grid;
  gap: 6px;
}

.welcome-label {
  color: var(--accent-strong);
  font-size: 12.5px;
  font-weight: 600;
}

.welcome-copy h2 {
  color: var(--text);
  font-size: 18px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.welcome-sub {
  max-width: 64ch;
  color: var(--muted);
  font-size: 13.5px;
  line-height: 1.65;
}

.welcome-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.welcome-card {
  display: grid;
  gap: 4px;
  align-content: start;
  min-height: 68px;
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
  text-align: left;
  transition:
    border-color var(--t-hover) ease,
    background-color var(--t-hover) ease;
}

.welcome-card:hover {
  border-color: var(--accent);
  background: var(--active);
}

.welcome-card strong {
  color: var(--text);
  font-size: 13.5px;
  font-weight: 600;
}

.welcome-card span {
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.5;
}

@media (max-width: 860px) {
  .welcome-grid {
    grid-template-columns: 1fr;
  }

  .welcome-card {
    min-height: 0;
  }
}

@media (max-width: 560px) {
  .chat-welcome {
    padding: 16px;
  }
}
</style>
