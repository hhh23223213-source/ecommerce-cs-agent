<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import { ArrowUpRight } from '@lucide/vue'
import BrandMark from '@/components/BrandMark.vue'
import PersonAvatar from '@/components/PersonAvatar.vue'
import ToastHost from '@/components/ToastHost.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import { CURRENT_CUSTOMER_ID, CURRENT_CUSTOMER_NAME } from '@/domain/constants'

const route = useRoute()
const catalog = useCatalogStore()
const tickets = useTicketStore()

const isFixed = computed(() => Boolean(route.meta.portalFixed))
const customerName = computed(() => catalog.profile?.name ?? CURRENT_CUSTOMER_NAME)
const customerTint = computed(() => catalog.profile?.customer?.tint ?? '#1d5fbf')
const openTickets = computed(
  () => tickets.ticketsOfCustomer(CURRENT_CUSTOMER_ID).filter((ticket) => ticket.status !== '已解决').length,
)

onMounted(() => {
  void catalog.ensurePortal()
})

const navs = [
  { to: '/portal/chat', label: '在线售后' },
  { to: '/portal/orders', label: '我的订单' },
  { to: '/portal/tickets', label: '我的工单' },
]
</script>

<template>
  <div class="portal" :class="{ 'is-fixed': isFixed }">
    <header class="portal-head">
      <RouterLink to="/portal/chat" class="portal-brand" aria-label="栖岸优选售后中心">
        <BrandMark :size="28" />
        <span class="store-name">栖岸优选</span>
        <span class="brand-sep" aria-hidden="true"></span>
        <span class="section-name">售后中心</span>
      </RouterLink>

      <nav class="portal-nav" aria-label="顾客端导航">
        <RouterLink
          v-for="item in navs"
          :key="item.to"
          :to="item.to"
          class="portal-tab"
          active-class="is-active"
          :aria-current="route.path === item.to ? 'page' : undefined"
        >
          {{ item.label }}
          <span v-if="item.to === '/portal/tickets' && openTickets > 0" class="tab-count">{{ openTickets }}</span>
        </RouterLink>
      </nav>

      <div class="portal-user">
        <span class="user-chip">
          <PersonAvatar :name="customerName" :tint="customerTint" :size="26" />
          <span>{{ customerName }}</span>
        </span>
        <RouterLink to="/workbench" class="portal-switch">
          客服工作台
          <ArrowUpRight :size="14" aria-hidden="true" />
        </RouterLink>
      </div>
    </header>

    <main class="portal-sheet">
      <div v-if="!catalog.ready" class="area-state" role="status" aria-live="polite">
        <template v-if="catalog.error">
          <strong>暂时无法连接售后中心</strong>
          <p>{{ catalog.error }}</p>
          <button type="button" class="btn sm" @click="catalog.retry()">重新连接</button>
        </template>
        <template v-else>
          <span class="spinner" aria-hidden="true"></span>
          <p>正在加载订单与售后数据…</p>
        </template>
      </div>
      <RouterView v-else />
    </main>

    <ToastHost />
  </div>
</template>

<style scoped>
.portal {
  min-height: 100svh;
  display: flex;
  flex-direction: column;
  background: var(--ground);
}

.portal.is-fixed {
  height: 100svh;
  overflow: hidden;
}

.portal-head {
  flex: none;
  display: flex;
  align-items: center;
  gap: 28px;
  min-height: 56px;
  padding: 0 24px;
  background: var(--ground);
}

.portal-brand {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  flex: none;
}

.store-name {
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.01em;
}

.brand-sep {
  width: 1px;
  height: 14px;
  margin: 0 3px;
  background: var(--control);
}

.section-name {
  color: var(--muted);
  font-size: 13px;
}

.portal-nav {
  display: flex;
  align-items: stretch;
  gap: 24px;
  align-self: stretch;
}

.portal-tab {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--muted);
  font-size: 14px;
  font-weight: 500;
  white-space: nowrap;
  transition: color var(--t-hover) ease;
}

.portal-tab:hover {
  color: var(--text);
}

.portal-tab.is-active {
  color: var(--text);
  font-weight: 600;
}

.portal-tab.is-active::after {
  content: '';
  position: absolute;
  left: 0;
  right: -6px;
  bottom: 0;
  height: 2px;
  border-radius: 1px;
  background: var(--accent);
}

.tab-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-strong);
  font-size: 11px;
  font-weight: 600;
  line-height: 1;
}

.portal-user {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-left: auto;
  flex: none;
}

.user-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--text);
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
}

.portal-switch {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface);
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
  transition:
    border-color var(--t-hover) ease,
    color var(--t-hover) ease;
}

.portal-switch:hover {
  border-color: var(--control);
  color: var(--text);
}

.portal-sheet {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  margin: 0 var(--sheet-inset) var(--sheet-inset);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-sheet);
  overflow: hidden;
}

@media (max-width: 860px) {
  .portal-head {
    flex-wrap: wrap;
    gap: 0 12px;
    padding: 0 16px;
  }

  .portal-brand {
    height: 52px;
  }

  .portal-user {
    height: 52px;
    gap: 10px;
  }

  .portal-nav {
    order: 3;
    width: 100%;
    height: 42px;
    gap: 22px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .portal-nav::-webkit-scrollbar {
    display: none;
  }

  .portal-tab {
    flex: none;
  }

  .portal-sheet {
    margin: 0 var(--sheet-inset) var(--sheet-inset);
  }
}

@media (max-width: 480px) {
  .section-name,
  .brand-sep {
    display: none;
  }

  .portal-nav {
    gap: 20px;
  }

  .portal-tab {
    font-size: 13px;
  }

  .user-chip span:last-child {
    display: none;
  }
}
</style>
