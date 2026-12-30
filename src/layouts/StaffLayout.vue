<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import {
  ArrowUpRight,
  BookOpenText,
  ChevronRight,
  LayoutDashboard,
  Menu,
  MessagesSquare,
  RotateCcw,
  Scale,
  ScrollText,
  Search,
  Store,
  X,
} from '@lucide/vue'
import BrandMark from '@/components/BrandMark.vue'
import PersonAvatar from '@/components/PersonAvatar.vue'
import CommandPalette from '@/components/CommandPalette.vue'
import ToastHost from '@/components/ToastHost.vue'
import AppModal from '@/components/AppModal.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useTicketStore } from '@/stores/tickets'
import { useUiStore } from '@/stores/ui'
import { STAFF_USER, WORKSPACE_SCOPE } from '@/domain/constants'

const route = useRoute()
const catalog = useCatalogStore()
const tickets = useTicketStore()
const ui = useUiStore()
const resetOpen = ref(false)

const staffName = computed(() => catalog.profile?.name ?? STAFF_USER.name)
const staffAvatar = computed(() => catalog.profile?.avatarText ?? STAFF_USER.avatarText)
const staffMeta = computed(() => {
  const profile = catalog.profile
  return profile ? `${profile.title ?? STAFF_USER.role} · ${profile.team ?? STAFF_USER.team}` : `${STAFF_USER.role} · ${STAFF_USER.team}`
})

const operations = [
  { to: '/admin', label: '数据看板', icon: LayoutDashboard },
  { to: '/admin/knowledge', label: '知识库', icon: BookOpenText },
  { to: '/admin/rules', label: '售后规则', icon: Scale },
  { to: '/admin/audit', label: '工具审计', icon: ScrollText },
]

const pageTitle = computed(() => String(route.meta.title ?? '会话工作台'))
const isFill = computed(() => Boolean(route.meta.fill))
const isActive = (path: string): boolean => route.path === path

function closeNav(): void {
  ui.mobileNavOpen = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') closeNav()
}

function confirmReset(): void {
  resetOpen.value = false
  void ui.resetDemo()
}

watch(
  () => route.fullPath,
  () => {
    closeNav()
  },
)

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  void catalog.ensureStaff()
})
onUnmounted(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <div class="frame">
    <a class="skip-link" href="#main-sheet">跳到主要内容</a>

    <aside class="sidebar" :class="{ open: ui.mobileNavOpen }" aria-label="主导航">
      <div class="brand-row">
        <RouterLink to="/workbench" class="brand" @click="closeNav">
          <BrandMark :size="28" />
          <span class="brand-name">澄舟售后</span>
        </RouterLink>
        <button type="button" class="icon-btn sidebar-close" aria-label="关闭导航" @click="closeNav">
          <X />
        </button>
      </div>

      <div class="scope" :title="WORKSPACE_SCOPE">
        <span class="scope-dot" aria-hidden="true"></span>
        <span class="scope-text">
          <strong>栖岸优选</strong>
          <span>售后中心 · 演示环境</span>
        </span>
      </div>

      <nav class="nav" aria-label="工作区导航">
        <p class="group-label">工作台</p>
        <RouterLink
          to="/workbench"
          class="nav-item"
          :class="{ 'is-active': isActive('/workbench') }"
          :aria-current="isActive('/workbench') ? 'page' : undefined"
          @click="closeNav"
        >
          <MessagesSquare :size="16" :stroke-width="1.6" aria-hidden="true" />
          <span class="nav-label">会话工作台</span>
          <span v-if="tickets.waitingCount > 0" class="count" :title="`${tickets.waitingCount} 张待处理工单`">
            {{ tickets.waitingCount }}
          </span>
        </RouterLink>

        <p class="group-label">运营</p>
        <RouterLink
          v-for="item in operations"
          :key="item.to"
          :to="item.to"
          class="nav-item"
          :class="{ 'is-active': isActive(item.to) }"
          :aria-current="isActive(item.to) ? 'page' : undefined"
          @click="closeNav"
        >
          <component :is="item.icon" :size="16" :stroke-width="1.6" aria-hidden="true" />
          <span class="nav-label">{{ item.label }}</span>
        </RouterLink>
      </nav>

      <div class="sidebar-bottom">
        <p class="group-label">顾客端</p>
        <RouterLink to="/portal/chat" class="nav-item" @click="closeNav">
          <Store :size="16" :stroke-width="1.6" aria-hidden="true" />
          <span class="nav-label">在线售后入口</span>
          <ArrowUpRight :size="14" class="nav-arrow" aria-hidden="true" />
        </RouterLink>

        <div class="user-row">
          <PersonAvatar :name="staffAvatar" tint="#1d5fbf" :size="32" />
          <span class="user-copy">
            <strong>{{ staffName }}</strong>
            <span>{{ staffMeta }}</span>
          </span>
          <button
            type="button"
            class="icon-btn sm"
            aria-label="重置演示数据"
            title="重置演示数据"
            :disabled="ui.resetting"
            @click="resetOpen = true"
          >
            <RotateCcw />
          </button>
        </div>
      </div>
    </aside>

    <header class="topbar">
      <button
        type="button"
        class="icon-btn menu-btn"
        aria-label="打开导航"
        :aria-expanded="ui.mobileNavOpen"
        @click="ui.mobileNavOpen = true"
      >
        <Menu />
      </button>
      <div class="crumb" aria-hidden="true">
        <span>售后中心</span>
        <ChevronRight :size="13" />
        <strong>{{ pageTitle }}</strong>
      </div>
      <button type="button" class="top-search" aria-label="搜索：工单、订单号、文档或页面" @click="ui.commandOpen = true">
        <Search :size="15" aria-hidden="true" />
        <span class="search-placeholder">搜索会话、订单号或文档</span>
        <kbd class="kbd">Ctrl K</kbd>
      </button>
      <div class="top-right">
        <span class="demo-chip"><span class="dot" aria-hidden="true"></span>演示环境 · 本地数据</span>
        <RouterLink to="/portal/chat" class="top-link">
          顾客端
          <ArrowUpRight :size="14" aria-hidden="true" />
        </RouterLink>
      </div>
    </header>

    <main id="main-sheet" class="sheet" :class="{ fill: isFill }">
      <div v-if="!catalog.ready" class="area-state" role="status" aria-live="polite">
        <template v-if="catalog.error">
          <strong>暂时无法连接售后工作区</strong>
          <p>{{ catalog.error }}</p>
          <button type="button" class="btn sm" @click="catalog.retry()">重新连接</button>
        </template>
        <template v-else>
          <span class="spinner" aria-hidden="true"></span>
          <p>正在连接后端并加载工单、知识库与规则…</p>
        </template>
      </div>
      <RouterView v-else />
    </main>

    <CommandPalette />
    <ToastHost />

    <AppModal
      v-if="resetOpen"
      title="重置演示数据"
      subtitle="把本机演示状态恢复为初始快照，方便重新走一遍完整流程。"
      @close="resetOpen = false"
    >
      <div class="reset-copy">
        <p>将清空后端 SQLite 数据库并用种子快照重建，以下数据会恢复初始状态：</p>
        <ul>
          <li>消费者会话、待确认选项与已关联工单</li>
          <li>工单队列、人工回复、内部备注与处理状态</li>
          <li>知识库文档 / 切片 / 向量、售后规则开关与审计日志</li>
        </ul>
        <p class="muted">页面随后自动刷新，回到初始演示快照：林知夏的耳机咨询待确认、许星野的破损工单待接管。</p>
      </div>
      <template #footer>
        <button type="button" class="btn" @click="resetOpen = false">取消</button>
        <button type="button" class="btn danger" :disabled="ui.resetting" @click="confirmReset">
          <RotateCcw :size="14" aria-hidden="true" />
          {{ ui.resetting ? '正在重置…' : '确认重置' }}
        </button>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.frame {
  display: grid;
  grid-template-columns: var(--sidebar-width) minmax(0, 1fr);
  grid-template-rows: var(--topbar-height) minmax(0, 1fr);
  min-height: 100svh;
  background: var(--ground);
}

.skip-link {
  position: fixed;
  top: -48px;
  left: 12px;
  z-index: 100;
  padding: 8px 12px;
  border-radius: 6px;
  background: var(--accent);
  color: #fff;
  font-size: 13px;
}

.skip-link:focus {
  top: 8px;
}

/* ---------- sidebar ---------- */
.sidebar {
  position: sticky;
  top: 0;
  grid-row: 1 / -1;
  height: 100svh;
  display: flex;
  flex-direction: column;
  padding: 14px 12px 12px;
  background: var(--ground);
  overflow-y: auto;
}

.brand-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 8px;
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.brand-name {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.01em;
  color: var(--text);
}

.sidebar-close {
  display: none;
}

.scope {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 14px 4px 6px;
  padding: 8px 9px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.62);
}

.scope-dot {
  width: 7px;
  height: 7px;
  flex: none;
  margin-top: 5px;
  border-radius: 50%;
  background: var(--accent);
}

.scope-text {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.scope-text strong {
  font-size: 13px;
  font-weight: 600;
  color: var(--text);
}

.scope-text span {
  color: var(--faint);
  font-size: 12px;
  line-height: 1.35;
}

.nav {
  display: grid;
  gap: 2px;
}

.group-label {
  margin: 20px 8px 6px;
  color: var(--faint);
  font-size: 13px;
  line-height: 1.4;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  height: var(--nav-row);
  padding: 0 8px;
  border-radius: 8px;
  color: var(--muted);
  font-size: 14px;
  line-height: 1;
  transition:
    background-color var(--t-hover) ease,
    color var(--t-hover) ease;
}

.nav-item > svg {
  flex: none;
  color: var(--faint);
  transition: color var(--t-hover) ease;
}

.nav-item:hover {
  background: rgba(255, 255, 255, 0.7);
  color: var(--text);
}

.nav-item.is-active {
  background: var(--active);
  color: var(--text);
  font-weight: 500;
}

.nav-item.is-active > svg {
  color: var(--accent);
}

.nav-label {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
}

.nav-arrow {
  color: var(--faint) !important;
}

.sidebar-bottom {
  margin-top: auto;
  padding-top: 10px;
}

.user-row {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-top: 14px;
  padding: 10px 8px 4px;
  border-top: 1px solid rgba(207, 214, 226, 0.55);
}

.user-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 1px;
}

.user-copy strong {
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-copy span {
  overflow: hidden;
  color: var(--faint);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ---------- topbar ---------- */
.topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  grid-column: 2;
  grid-row: 1;
  display: flex;
  align-items: center;
  gap: 16px;
  height: var(--topbar-height);
  padding: 0 24px 0 20px;
  background: var(--ground);
}

.menu-btn {
  display: none;
}

.crumb {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--faint);
  font-size: 13px;
  white-space: nowrap;
}

.crumb strong {
  overflow: hidden;
  color: var(--text);
  font-weight: 500;
  text-overflow: ellipsis;
}

.top-search {
  display: flex;
  align-items: center;
  gap: 8px;
  width: min(440px, 38vw);
  height: 32px;
  padding: 0 8px 0 11px;
  border: 1px solid var(--border);
  border-radius: 7px;
  background: var(--surface);
  color: var(--faint);
  font-size: 13px;
  text-align: left;
  transition: border-color var(--t-hover) ease;
}

.top-search:hover {
  border-color: var(--control);
}

.top-search > svg {
  flex: none;
}

.search-placeholder {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.top-right {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 14px;
  min-width: 0;
}

.demo-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--faint);
  font-size: 13px;
  white-space: nowrap;
}

.demo-chip .dot {
  background: var(--positive);
}

.top-link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
}

.top-link:hover {
  color: var(--accent);
}

/* ---------- sheet ---------- */
.sheet {
  grid-column: 2;
  grid-row: 2;
  min-width: 0;
  min-height: calc(100svh - var(--topbar-height) - var(--sheet-inset));
  margin: 0 var(--sheet-inset) var(--sheet-inset) 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-sheet);
  overflow: hidden;
}

.sheet.fill {
  height: calc(100svh - var(--topbar-height) - var(--sheet-inset));
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.reset-copy {
  display: grid;
  gap: 10px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.65;
}

.reset-copy ul {
  display: grid;
  gap: 4px;
  padding-left: 18px;
  list-style: disc;
}

.reset-copy .muted {
  color: var(--faint);
}

@media (max-width: 1120px) {
  .demo-chip {
    display: none;
  }
}

@media (max-width: 1000px) {
  .frame {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: var(--topbar-height) minmax(0, 1fr);
  }

  .sidebar {
    position: fixed;
    inset: 0;
    z-index: 80;
    width: 100%;
    height: 100svh;
    padding: 14px 16px 16px;
    background: var(--surface);
    transform: translateX(-100%);
    visibility: hidden;
    transition:
      transform var(--t-ui) var(--ease-out),
      visibility 0s linear var(--t-ui);
  }

  .sidebar.open {
    transform: none;
    visibility: visible;
    transition:
      transform var(--t-ui) var(--ease-out),
      visibility 0s linear 0s;
  }

  .sidebar-close {
    display: inline-flex;
  }

  .scope {
    background: var(--raised);
    margin-top: 16px;
  }

  .nav {
    margin-top: 4px;
  }

  .nav-item {
    height: 44px;
    font-size: 15px;
  }

  .group-label {
    margin-top: 24px;
  }

  .topbar {
    grid-column: 1;
    padding: 0 12px;
    gap: 8px;
  }

  .menu-btn {
    display: inline-flex;
  }

  .crumb {
    display: none;
  }

  .top-search {
    flex: 1;
    width: auto;
    min-width: 0;
    height: 34px;
  }

  .top-right {
    flex: none;
  }

  .sheet {
    grid-column: 1;
    grid-row: 2;
    min-height: calc(100svh - var(--topbar-height) - var(--sheet-inset));
    margin: 0 var(--sheet-inset) var(--sheet-inset) var(--sheet-inset);
  }

  .sheet.fill {
    height: calc(100svh - var(--topbar-height) - var(--sheet-inset));
  }
}

@media (max-width: 560px) {
  .search-placeholder {
    display: none;
  }

  .top-search {
    flex: 1;
    justify-content: flex-start;
  }

  .top-search .kbd {
    display: none;
  }
}
</style>
