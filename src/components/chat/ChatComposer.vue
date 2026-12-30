<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { Send } from '@lucide/vue'

const props = withDefaults(
  defineProps<{
    disabled?: boolean
    placeholder?: string
  }>(),
  { disabled: false, placeholder: '描述你遇到的售后问题…' },
)

const emit = defineEmits<{ send: [text: string] }>()
const model = defineModel<string>({ default: '' })
const textarea = ref<HTMLTextAreaElement | null>(null)

function resize(): void {
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(120, Math.max(24, el.scrollHeight))}px`
}

function submit(): void {
  const text = model.value.trim()
  if (!text || props.disabled) return
  emit('send', text)
  model.value = ''
  void nextTick(resize)
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}

watch(model, () => void nextTick(resize))
onMounted(resize)
</script>

<template>
  <form class="composer" :class="{ disabled }" @submit.prevent="submit">
    <label class="sr-only" for="chat-composer">输入售后问题</label>
    <textarea
      id="chat-composer"
      ref="textarea"
      v-model="model"
      rows="1"
      :placeholder="placeholder"
      :disabled="disabled"
      aria-label="输入售后问题"
      @keydown="onKeydown"
    ></textarea>
    <div class="composer-foot">
      <span class="composer-hint">Enter 发送 · Shift + Enter 换行</span>
      <button type="submit" class="btn primary send-btn" :disabled="disabled || !model.trim()">
        <Send :size="14" aria-hidden="true" />
        发送
      </button>
    </div>
  </form>
</template>

<style scoped>
.composer {
  display: grid;
  gap: 4px;
  padding: 9px 10px 8px 13px;
  border: 1px solid var(--control);
  border-radius: 12px;
  background: var(--surface);
  transition:
    border-color var(--t-hover) ease,
    box-shadow var(--t-hover) ease;
}

.composer:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(29, 95, 191, 0.11);
}

.composer.disabled {
  background: var(--raised);
}

.composer textarea {
  width: 100%;
  min-height: 24px;
  max-height: 120px;
  padding: 1px 2px 0 0;
  border: 0;
  outline: none;
  resize: none;
  background: transparent;
  color: var(--text);
  font-size: 14px;
  line-height: 1.6;
}

.composer textarea::placeholder {
  color: var(--faint);
}

.composer-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.composer-hint {
  color: var(--faint);
  font-size: 11px;
}

.send-btn {
  height: 30px;
  padding: 0 12px;
}

@media (max-width: 560px) {
  .composer-hint {
    display: none;
  }

  .composer-foot {
    justify-content: flex-end;
  }

  .send-btn {
    height: 36px;
    padding: 0 14px;
  }
}
</style>
