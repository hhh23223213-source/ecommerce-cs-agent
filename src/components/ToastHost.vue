<script setup lang="ts">
import { CircleAlert, CircleCheck, Info, X } from '@lucide/vue'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()

function iconFor(tone: 'info' | 'success' | 'error') {
  if (tone === 'success') return CircleCheck
  if (tone === 'error') return CircleAlert
  return Info
}
</script>

<template>
  <div class="toast-host" aria-live="polite" aria-atomic="false">
    <TransitionGroup name="toast">
      <div v-for="toast in ui.toasts" :key="toast.id" class="toast" :class="toast.tone" role="status">
        <component :is="iconFor(toast.tone)" aria-hidden="true" />
        <span class="grow">{{ toast.message }}</span>
        <button type="button" class="icon-btn sm" aria-label="关闭提示" @click="ui.dismissToast(toast.id)">
          <X />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition:
    opacity 180ms ease,
    transform 180ms var(--ease-out);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(6px);
}
</style>
