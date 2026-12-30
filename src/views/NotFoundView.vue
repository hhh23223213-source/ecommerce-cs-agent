<script setup lang="ts">
import { RouterLink } from 'vue-router'
import BrandMark from '@/components/BrandMark.vue'
</script>

<template>
  <main class="not-found">
    <BrandMark :size="40" />
    <p class="code">404</p>
    <h1>没有找到这个页面</h1>
    <p class="copy">链接可能已经变更。可以回到在线售后，或者前往客服工作台继续处理工单。</p>
    <div class="actions">
      <RouterLink to="/portal/chat" class="btn primary">前往在线售后</RouterLink>
      <RouterLink to="/workbench" class="btn">打开客服工作台</RouterLink>
    </div>
  </main>
</template>

<style scoped>
.not-found {
  min-height: 100svh;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 10px;
  padding: 24px;
  background: var(--ground);
  text-align: center;
}

.code {
  margin-top: 10px;
  color: var(--accent);
  font-family: var(--mono);
  font-size: 13px;
}

.not-found h1 {
  font-size: 24px;
  font-weight: 600;
}

.copy {
  max-width: 42ch;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.65;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px;
  margin-top: 8px;
}
</style>
