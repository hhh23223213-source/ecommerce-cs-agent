<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import WorkbenchQueue from '@/components/workbench/WorkbenchQueue.vue'
import WorkbenchThread from '@/components/workbench/WorkbenchThread.vue'
import WorkbenchContext from '@/components/workbench/WorkbenchContext.vue'
import { useTicketStore } from '@/stores/tickets'

const route = useRoute()
const router = useRouter()
const ticketStore = useTicketStore()

const mobilePane = ref<'list' | 'thread'>('list')
const contextOpen = ref(false)

function selectTicket(ticketId: string): void {
  ticketStore.selectTicket(ticketId)
  contextOpen.value = false
  mobilePane.value = 'thread'
  if (route.query.ticket !== ticketId) {
    void router.replace({ path: '/workbench', query: { ticket: ticketId } })
  }
}

function backToList(): void {
  mobilePane.value = 'list'
  contextOpen.value = false
  if (route.query.ticket) {
    void router.replace({ path: '/workbench' })
  }
}

let pollTimer: number | null = null
let unmounted = false

function poll(): void {
  if (unmounted || document.visibilityState !== 'visible') return
  void ticketStore.refreshStaff()
}

onMounted(() => {
  // The open conversation is read the moment it is shown; other unread rows keep their dot.
  ticketStore.selectTicket(ticketStore.activeTicketId)
  void ticketStore.refreshStaff()
  pollTimer = window.setInterval(poll, 5000)
})

onUnmounted(() => {
  unmounted = true
  if (pollTimer !== null) window.clearInterval(pollTimer)
})

watch(
  () => route.query.ticket,
  (value) => {
    if (typeof value === 'string') {
      const ticket = ticketStore.byId(value)
      if (ticket) {
        ticketStore.selectTicket(ticket.id)
        mobilePane.value = 'thread'
        contextOpen.value = false
      }
    }
  },
  { immediate: true },
)
</script>

<template>
  <section class="workbench" :class="[`pane-${mobilePane}`, { 'context-open': contextOpen }]" aria-label="客服会话工作台">
    <WorkbenchQueue @select="selectTicket" />
    <WorkbenchThread
      :ticket="ticketStore.activeTicket"
      @back="backToList"
      @open-context="contextOpen = true"
    />
    <WorkbenchContext :ticket="ticketStore.activeTicket" @close="contextOpen = false" />
    <button
      v-if="contextOpen"
      type="button"
      class="context-scrim"
      aria-label="关闭订单与依据"
      @click="contextOpen = false"
    ></button>
  </section>
</template>

<style scoped>
.workbench {
  position: relative;
  flex: 1;
  display: grid;
  grid-template-columns: 316px minmax(0, 1fr) 332px;
  min-height: 0;
  height: 100%;
  overflow: hidden;
  background: var(--surface);
}

.workbench :deep(.queue-pane) {
  grid-column: 1;
}

.workbench :deep(.thread-pane) {
  grid-column: 2;
}

.workbench :deep(.context-pane) {
  grid-column: 3;
}

.context-scrim {
  display: none;
}

@media (max-width: 1240px) {
  .workbench {
    grid-template-columns: 300px minmax(0, 1fr);
  }

  .workbench :deep(.context-pane) {
    position: absolute;
    top: 0;
    right: 0;
    bottom: 0;
    z-index: 35;
    width: min(352px, 90%);
    box-shadow: -12px 0 32px rgba(16, 24, 40, 0.14);
    transform: translateX(105%);
    visibility: hidden;
    transition:
      transform var(--t-ui) var(--ease-out),
      visibility 0s linear var(--t-ui);
  }

  .workbench.context-open :deep(.context-pane) {
    transform: none;
    visibility: visible;
    transition:
      transform var(--t-ui) var(--ease-out),
      visibility 0s linear 0s;
  }

  .context-scrim {
    display: block;
    position: absolute;
    inset: 0;
    z-index: 30;
    border: 0;
    background: rgba(16, 24, 40, 0.28);
  }
}

@media (max-width: 999px) {
  .workbench {
    grid-template-columns: minmax(0, 1fr);
  }

  .workbench :deep(.queue-pane),
  .workbench :deep(.thread-pane) {
    grid-column: 1;
    grid-row: 1;
  }

  .workbench.pane-list :deep(.thread-pane) {
    display: none;
  }

  .workbench.pane-thread :deep(.queue-pane) {
    display: none;
  }

  .workbench.pane-list :deep(.context-pane) {
    display: none;
  }
}
</style>
