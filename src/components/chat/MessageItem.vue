<script setup lang="ts">
import { computed } from 'vue'
import type { ChatMessage, ChoiceOption } from '@/types/domain'
import BrandMark from '@/components/BrandMark.vue'
import PersonAvatar from '@/components/PersonAvatar.vue'
import RichBlocks from '@/components/chat/RichBlocks.vue'
import MessageEvidence from '@/components/chat/MessageEvidence.vue'
import { nowIso } from '@/domain/format'
import { dateTimeOf, timeOf } from '@/domain/format'
import { messageStatusTone } from '@/domain/display'

const props = withDefaults(
  defineProps<{
    message: ChatMessage
    perspective?: 'consumer' | 'staff'
    customerName?: string
    customerTint?: string
    interactiveChoices?: boolean
  }>(),
  { perspective: 'consumer', customerTint: '#1d5fbf', interactiveChoices: false },
)

const emit = defineEmits<{
  choose: [option: ChoiceOption]
  'pick-order': [orderId: string]
}>()

const paragraphs = computed(() => props.message.content.split(/\n{2,}/).map((part) => part.trim()).filter(Boolean))

const authorLabel = computed(() => {
  if (props.message.role === 'assistant') return '澄舟 Agent'
  if (props.message.role === 'agent') return `${props.message.authorName ?? '人工客服'} · 人工客服`
  if (props.message.role === 'customer') return props.perspective === 'staff' ? (props.customerName ?? '客户') : ''
  return ''
})

const timeLabel = computed(() => {
  const isToday = props.message.at.slice(0, 10) === nowIso().slice(0, 10)
  return isToday ? timeOf(props.message.at) : dateTimeOf(props.message.at)
})

const showAvatar = computed(() => {
  if (props.perspective === 'staff') return true
  return props.message.role === 'assistant' || props.message.role === 'agent'
})

const showHead = computed(() => {
  if (props.perspective === 'staff') return true
  return props.message.role !== 'customer'
})

function avatarFor(): { name: string; tint: string } {
  if (props.message.role === 'agent') return { name: props.message.authorName ?? '客', tint: '#1d5fbf' }
  return { name: props.customerName ?? '客', tint: props.customerTint }
}
</script>

<template>
  <div v-if="message.role === 'system'" class="msg-system">
    <span>{{ message.content }}</span>
  </div>

  <div v-else class="msg" :class="[`role-${message.role}`, `p-${perspective}`]">
    <div v-if="showAvatar" class="msg-avatar" aria-hidden="true">
      <BrandMark v-if="message.role === 'assistant'" :size="24" />
      <PersonAvatar v-else :name="avatarFor().name" :tint="avatarFor().tint" :size="26" />
    </div>

    <div class="msg-body">
      <div v-if="showHead" class="msg-head">
        <span class="msg-author">{{ authorLabel }}</span>
        <span v-if="message.status" class="pill sm" :class="messageStatusTone(message.status)">{{ message.status }}</span>
      </div>

      <div class="msg-bubble">
        <p v-for="(paragraph, index) in paragraphs" :key="index">{{ paragraph }}</p>
      </div>

      <RichBlocks
        v-if="message.blocks && message.blocks.length > 0"
        :blocks="message.blocks"
        :interactive="interactiveChoices && message.role === 'assistant'"
        :selected-choice="message.selectedChoice"
        :link-tickets="perspective === 'consumer'"
        @choose="emit('choose', $event)"
        @pick-order="emit('pick-order', $event)"
      />

      <MessageEvidence
        v-if="(perspective === 'consumer' && message.role === 'assistant') || (perspective === 'staff' && message.traces?.length)"
        :message="message"
      />

      <time class="msg-time" :datetime="message.at">{{ timeLabel }}</time>
    </div>
  </div>
</template>

<style scoped>
.msg-system {
  display: flex;
  justify-content: center;
  padding: 2px 0;
}

.msg-system span {
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--raised);
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.5;
  text-align: center;
}

.msg {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
  width: 100%;
}

.msg-avatar {
  flex: none;
  margin-top: 1px;
}

.msg-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}

.msg-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-height: 24px;
  margin-bottom: 3px;
}

.msg-author {
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.5;
}

.role-assistant .msg-author {
  color: var(--text);
}

.msg-bubble {
  max-width: 100%;
  color: var(--text);
  font-size: 14px;
  line-height: 1.68;
  overflow-wrap: anywhere;
}

.msg-bubble p {
  white-space: pre-line;
}

.msg-bubble p + p {
  margin-top: 8px;
}

.msg-time {
  margin-top: 5px;
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  line-height: 1.4;
}

/* ---------- consumer perspective ---------- */
.p-consumer .msg-body {
  max-width: 680px;
}

.p-consumer.role-customer {
  flex-direction: row-reverse;
}

.p-consumer.role-customer .msg-body {
  flex: 0 1 auto;
  max-width: 84%;
  align-items: flex-end;
}

.p-consumer.role-customer .msg-bubble {
  padding: 9px 13px;
  border-radius: 14px 14px 4px 14px;
  background: var(--accent-soft);
}

.p-consumer.role-agent .msg-bubble {
  padding: 10px 13px;
  border: 1px solid var(--border);
  border-radius: 14px 14px 14px 4px;
  background: var(--raised);
}

.p-consumer.role-assistant .msg-time,
.p-consumer.role-customer .msg-time {
  margin-left: 0;
}

/* ---------- staff perspective: flush thread, no nested bubbles ---------- */
.p-staff .msg-body {
  padding-bottom: 2px;
}

.p-staff.role-customer .msg-bubble {
  padding: 9px 12px;
  border-radius: 4px 10px 10px 10px;
  background: var(--raised);
}

.p-staff .msg-head {
  margin-bottom: 4px;
}

.p-staff .msg-avatar {
  margin-top: 0;
}

@media (max-width: 480px) {
  .p-consumer.role-customer .msg-body {
    max-width: 90%;
  }
}
</style>
