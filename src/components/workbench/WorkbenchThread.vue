<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ChevronLeft, CircleCheck, PanelRight, RotateCcw, Send, UserCheck } from '@lucide/vue'
import MessageItem from '@/components/chat/MessageItem.vue'
import PersonAvatar from '@/components/PersonAvatar.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import { useUiStore } from '@/stores/ui'
import type { Ticket } from '@/types/domain'
import { INTENT_LABEL } from '@/types/domain'
import { STAFF_USER } from '@/domain/constants'
import { dateTimeOf } from '@/domain/format'
import { ticketPriorityTone, ticketStatusTone } from '@/domain/display'

const props = defineProps<{ ticket: Ticket | null }>()
const emit = defineEmits<{ back: []; 'open-context': [] }>()

const catalog = useCatalogStore()
const ticketStore = useTicketStore()
const ui = useUiStore()

const draft = ref('')
const busy = ref(false)
const scrollEl = ref<HTMLDivElement | null>(null)
const textareaEl = ref<HTMLTextAreaElement | null>(null)

const cannedReplies = ['已收到你的补充，正在为你核对。', '已为你登记，稍后在这里同步处理结果。']

const staffName = computed(() => catalog.profile?.name ?? STAFF_USER.name)
const isMine = computed(() => Boolean(props.ticket && props.ticket.assignedTo === staffName.value))
const isResolved = computed(() => props.ticket?.status === '已解决')
const canReply = computed(() => Boolean(props.ticket && !isResolved.value && isMine.value && !busy.value))

function scrollToBottom(smooth: boolean): void {
  const el = scrollEl.value
  if (!el) return
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
  el.scrollTo({ top: el.scrollHeight, behavior: smooth && !reduce ? 'smooth' : 'auto' })
}

watch(
  () => props.ticket?.id,
  () => {
    draft.value = ''
    void nextTick(() => scrollToBottom(false))
  },
)

watch(
  () => props.ticket?.messages.length,
  () => {
    void nextTick(() => scrollToBottom(true))
  },
  { flush: 'post' },
)

async function takeOver(): Promise<void> {
  const ticket = props.ticket
  if (!ticket || busy.value) return
  busy.value = true
  try {
    await ticketStore.takeOver(ticket.id)
    ui.notify(`已接管 ${ticket.ticketNo}，Agent 自动回复已暂停`, 'success')
    void nextTick(() => textareaEl.value?.focus())
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '接管失败，请重试', 'error')
  } finally {
    busy.value = false
  }
}

function useCanned(text: string): void {
  draft.value = text
  void nextTick(() => textareaEl.value?.focus())
}

async function sendReply(): Promise<void> {
  const ticket = props.ticket
  if (!ticket || !canReply.value) return
  const text = draft.value.trim()
  if (!text) return
  busy.value = true
  try {
    await ticketStore.replyAsAgent(ticket.id, text)
    draft.value = ''
    void nextTick(() => textareaEl.value?.focus())
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '回复未发送，请先接管这张工单', 'error')
  } finally {
    busy.value = false
  }
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    sendReply()
  }
}

async function resolveTicket(): Promise<void> {
  const ticket = props.ticket
  if (!ticket || ticket.status === '已解决' || busy.value) return
  busy.value = true
  try {
    await ticketStore.resolveTicket(ticket.id)
    ui.notify(`${ticket.ticketNo} 已标记为解决，客户会在在线售后看到`, 'success')
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '标记解决失败', 'error')
  } finally {
    busy.value = false
  }
}

async function reopenTicket(): Promise<void> {
  const ticket = props.ticket
  if (!ticket || busy.value) return
  busy.value = true
  try {
    await ticketStore.reopenTicket(ticket.id)
    ui.notify(`${ticket.ticketNo} 已重新打开`, 'info')
    void nextTick(() => textareaEl.value?.focus())
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '重新打开失败', 'error')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="thread-pane" aria-label="会话线程">
    <EmptyState
      v-if="!ticket"
      class="thread-empty"
      title="选择一张工单查看对话"
      description="从左侧队列选择工单后，这里会显示客户消息、Agent 回复与人工接管操作。"
    />

    <template v-else>
      <header class="thread-head">
        <div class="thread-id">
          <button type="button" class="icon-btn sm mobile-back" aria-label="返回会话队列" @click="emit('back')">
            <ChevronLeft />
          </button>
          <PersonAvatar :name="ticket.customerName" :tint="ticket.customerTint" :size="34" />
          <div class="thread-title">
            <div class="thread-name-row">
              <h2>{{ ticket.customerName }}</h2>
              <span class="pill sm" :class="ticketStatusTone(ticket.status)">{{ ticket.status }}</span>
              <span
                v-if="ticket.priority !== '普通'"
                class="pill sm"
                :class="ticketPriorityTone(ticket.priority)"
              >
                {{ ticket.priority }}优先级
              </span>
            </div>
            <p class="thread-sub">
              <code>{{ ticket.ticketNo }}</code>
              <span aria-hidden="true">·</span>
              <span>{{ INTENT_LABEL[ticket.intent] }}</span>
              <template v-if="ticket.assignedTo">
                <span aria-hidden="true">·</span>
                <span>{{ ticket.assignedTo }}</span>
              </template>
            </p>
          </div>
        </div>
        <button type="button" class="btn sm context-toggle" @click="emit('open-context')">
          <PanelRight :size="14" aria-hidden="true" />
          订单与依据
        </button>
      </header>

      <div ref="scrollEl" class="thread-scroll" role="log" aria-live="polite" :aria-label="`${ticket.customerName} 的会话记录`">
        <div class="thread-inner">
          <MessageItem
            v-for="message in ticket.messages"
            :key="message.id"
            :message="message"
            perspective="staff"
            :customer-name="ticket.customerName"
            :customer-tint="ticket.customerTint"
            :interactive-choices="false"
          />
        </div>
      </div>

      <footer class="thread-foot">
        <template v-if="isResolved">
          <div class="resolved-box">
            <CircleCheck :size="18" aria-hidden="true" />
            <div class="resolved-copy">
              <strong>工单已解决</strong>
              <p>解决时间 {{ ticket.resolvedAt ? dateTimeOf(ticket.resolvedAt) : '—' }} · 客户会在在线售后看到结果</p>
            </div>
            <button type="button" class="btn sm" @click="reopenTicket">
              <RotateCcw :size="14" aria-hidden="true" />
              重新打开
            </button>
          </div>
        </template>

        <template v-else-if="!isMine">
          <div class="takeover-box">
            <div class="takeover-copy">
              <strong>{{ ticket.assignedTo ? `${ticket.assignedTo} 正在处理` : '等待人工接手' }}</strong>
              <p v-if="ticket.assignedTo">这张工单由其他客服跟进，你可以在右侧查看订单、依据与工具轨迹。</p>
              <p v-else>Agent 已整理好摘要、订单与政策依据。接管后 Agent 自动回复暂停，由你直接回复客户。</p>
            </div>
            <button v-if="!ticket.assignedTo" type="button" class="btn primary" @click="takeOver">
              <UserCheck :size="15" aria-hidden="true" />
              接管会话
            </button>
          </div>
        </template>

        <template v-else>
          <div class="canned-row">
            <span class="canned-label">常用回复</span>
            <button
              v-for="phrase in cannedReplies"
              :key="phrase"
              type="button"
              class="canned-chip"
              @click="useCanned(phrase)"
            >
              {{ phrase }}
            </button>
          </div>
          <form class="reply-composer" @submit.prevent="sendReply">
            <label class="sr-only" :for="`reply-${ticket.id}`">以客服身份回复客户</label>
            <textarea
              :id="`reply-${ticket.id}`"
              ref="textareaEl"
              v-model="draft"
              rows="2"
              placeholder="以客服身份回复客户…"
              @keydown="onKeydown"
            ></textarea>
            <div class="reply-foot">
              <span class="reply-hint">Enter 发送 · Shift + Enter 换行</span>
              <div class="reply-actions">
                <button type="button" class="btn ghost sm" @click="resolveTicket">
                  <CircleCheck :size="14" aria-hidden="true" />
                  标记已解决
                </button>
                <button type="submit" class="btn primary sm" :disabled="!draft.trim()">
                  <Send :size="14" aria-hidden="true" />
                  发送回复
                </button>
              </div>
            </div>
          </form>
        </template>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.thread-pane {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border-left: 1px solid var(--border);
  background: var(--surface);
}

.thread-empty {
  margin: auto 20px;
}

.thread-head {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--rule);
}

.thread-id {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.mobile-back {
  display: none;
}

.thread-title {
  min-width: 0;
  display: grid;
  gap: 2px;
}

.thread-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.thread-name-row h2 {
  font-size: 16px;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
}

.thread-sub {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  color: var(--faint);
  font-size: 12.5px;
  line-height: 1.4;
}

.thread-sub code {
  color: var(--muted);
  font-size: 12.5px;
}

.context-toggle {
  display: none;
  flex: none;
}

.thread-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px;
}

.thread-inner {
  display: grid;
  gap: 18px;
  width: 100%;
  max-width: 660px;
  margin: 0 auto;
}

.thread-foot {
  flex: none;
  display: grid;
  gap: 8px;
  padding: 10px 16px 12px;
  border-top: 1px solid var(--rule);
  background: var(--surface);
}

.takeover-box,
.resolved-box {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--raised);
}

.takeover-copy,
.resolved-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}

.takeover-copy strong,
.resolved-copy strong {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.takeover-copy p,
.resolved-copy p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
}

.resolved-box > svg {
  flex: none;
  color: var(--positive);
}

.canned-row {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow-x: auto;
  scrollbar-width: none;
}

.canned-row::-webkit-scrollbar {
  display: none;
}

.canned-label {
  flex: none;
  color: var(--faint);
  font-size: 12px;
}

.canned-chip {
  flex: none;
  height: 26px;
  padding: 0 9px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface);
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1;
  white-space: nowrap;
  transition:
    border-color var(--t-hover) ease,
    color var(--t-hover) ease,
    background-color var(--t-hover) ease;
}

.canned-chip:hover {
  border-color: #b7c8e1;
  background: var(--accent-soft);
  color: var(--accent-strong);
}

.reply-composer {
  display: grid;
  gap: 5px;
  padding: 8px 9px 7px 11px;
  border: 1px solid var(--control);
  border-radius: 10px;
  background: var(--surface);
  transition:
    border-color var(--t-hover) ease,
    box-shadow var(--t-hover) ease;
}

.reply-composer:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(29, 95, 191, 0.11);
}

.reply-composer textarea {
  width: 100%;
  min-height: 42px;
  max-height: 120px;
  padding: 1px 2px 0 0;
  border: 0;
  outline: none;
  resize: vertical;
  background: transparent;
  color: var(--text);
  font-size: 14px;
  line-height: 1.6;
}

.reply-composer textarea::placeholder {
  color: var(--faint);
}

.reply-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.reply-hint {
  color: var(--faint);
  font-size: 12px;
}

.reply-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
}

@media (max-width: 1240px) {
  .context-toggle {
    display: inline-flex;
  }
}

@media (max-width: 999px) {
  .thread-pane {
    border-left: 0;
  }

  .mobile-back {
    display: inline-flex;
    margin-left: -6px;
  }

  .thread-head {
    padding: 10px 14px;
  }
}

@media (max-width: 560px) {
  .thread-scroll {
    padding: 14px 12px;
  }

  .thread-foot {
    padding: 8px 12px 10px;
  }

  .reply-hint {
    display: none;
  }

  .takeover-box,
  .resolved-box {
    flex-wrap: wrap;
  }

  .takeover-box .btn,
  .resolved-box .btn {
    margin-left: auto;
  }
}
</style>
