<script setup lang="ts">
import type { ProductArt } from '@/types/domain'

const props = withDefaults(defineProps<{ art: ProductArt; size?: number }>(), { size: 40 })
</script>

<template>
  <span
    class="product-thumb"
    :style="{ width: `${props.size}px`, height: `${props.size}px`, borderRadius: `${Math.max(6, Math.round(props.size * 0.18))}px` }"
    aria-hidden="true"
  >
    <svg v-if="art === 'earbuds'" viewBox="0 0 48 48" fill="none">
      <path d="M15 13c4-1.8 8.4.4 8.8 4.8.3 3.4-1.7 5.8-4.8 6.4l-1.1 9.4c-.3 2.6-3.9 2.7-4.3.1L12.4 22C9.6 19.4 10.7 14.7 15 13Z" fill="#fff" stroke="#334155" stroke-width="1.7" stroke-linejoin="round" />
      <path d="M33 13c-4-1.8-8.4.4-8.8 4.8-.3 3.4 1.7 5.8 4.8 6.4l1.1 9.4c.3 2.6 3.9 2.7 4.3.1L35.6 22c2.8-2.6 1.7-7.3-2.6-9Z" fill="#fff" stroke="#334155" stroke-width="1.7" stroke-linejoin="round" />
      <path d="M24 33.5v5" stroke="#1d5fbf" stroke-width="2" stroke-linecap="round" />
      <circle cx="24" cy="26" r="2.2" fill="#1d5fbf" />
    </svg>

    <svg v-else-if="art === 'kettle'" viewBox="0 0 48 48" fill="none">
      <path d="M16 17h14l6-4v9" stroke="#334155" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
      <path d="M15 17h17l2 18a3 3 0 0 1-3 3.4H16a3 3 0 0 1-3-3.4l2-18Z" fill="#fff" stroke="#334155" stroke-width="1.7" stroke-linejoin="round" />
      <path d="M14 18.5H9.5l1.2 10.2" stroke="#334155" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
      <path d="M17.5 24h12" stroke="#1d5fbf" stroke-width="2.2" stroke-linecap="round" />
      <circle cx="23.5" cy="29.5" r="2.1" fill="#1d5fbf" />
      <path d="M15 39h18" stroke="#334155" stroke-width="1.7" stroke-linecap="round" />
    </svg>

    <svg v-else-if="art === 'pillow'" viewBox="0 0 48 48" fill="none">
      <path d="M11.5 16.5c5-3 20-3 25 0 3.5 4.5 3.5 11 0 15.5-5 3-20 3-25 0-3.5-4.5-3.5-11 0-15.5Z" fill="#fff" stroke="#334155" stroke-width="1.7" stroke-linejoin="round" />
      <path d="M12.5 22.5c4 1.4 19 1.4 23 0" stroke="#b7c3d4" stroke-width="1.5" stroke-linecap="round" />
      <path d="M12.5 27c4-1.2 19-1.2 23 0" stroke="#b7c3d4" stroke-width="1.5" stroke-linecap="round" />
      <path d="M19 15.7c1.4 5.2 1.4 11.4 0 16.6" stroke="#1d5fbf" stroke-width="1.8" stroke-linecap="round" opacity=".65" />
    </svg>

    <svg v-else-if="art === 'backpack'" viewBox="0 0 48 48" fill="none">
      <path d="M19 14v-2.2a5 5 0 0 1 10 0V14" stroke="#334155" stroke-width="1.7" stroke-linecap="round" />
      <rect x="12" y="14" width="24" height="26" rx="8" fill="#fff" stroke="#334155" stroke-width="1.7" />
      <path d="M17.5 14.5c-1 8.6-1 17.4.3 25" stroke="#b7c3d4" stroke-width="1.5" stroke-linecap="round" />
      <path d="M30.5 14.5c1 8.6 1 17.4-.3 25" stroke="#b7c3d4" stroke-width="1.5" stroke-linecap="round" />
      <rect x="17" y="26" width="14" height="9" rx="3" fill="#eef3fa" stroke="#1d5fbf" stroke-width="1.6" />
      <path d="M22 30.5h4" stroke="#1d5fbf" stroke-width="1.8" stroke-linecap="round" />
    </svg>

    <svg v-else-if="art === 'diffuser'" viewBox="0 0 48 48" fill="none">
      <path d="M20 16h8l1.6 6.5c1 4.2 1.6 8.4 1.6 12.6 0 2.2-1.8 3.9-4 3.9h-6.4c-2.2 0-4-1.7-4-3.9 0-4.2.6-8.4 1.6-12.6L20 16Z" fill="#fff" stroke="#334155" stroke-width="1.7" stroke-linejoin="round" />
      <path d="M21 16v-3h6v3" stroke="#334155" stroke-width="1.7" stroke-linecap="round" />
      <path d="M23 12 16 6M26 12l3-7M28 13l7-4" stroke="#1d5fbf" stroke-width="1.8" stroke-linecap="round" />
      <rect x="19.5" y="26" width="9" height="6.5" rx="1.6" fill="#eef3fa" stroke="#1d5fbf" stroke-width="1.4" />
    </svg>

    <svg v-else viewBox="0 0 48 48" fill="none">
      <rect x="16" y="11" width="16" height="28" rx="5" fill="#fff" stroke="#334155" stroke-width="1.7" />
      <path d="M20 11V8.5h8V11" stroke="#334155" stroke-width="1.7" stroke-linecap="round" />
      <path d="M16 21h16" stroke="#334155" stroke-width="1.6" />
      <path d="M20.5 27h7" stroke="#1d5fbf" stroke-width="2.2" stroke-linecap="round" />
    </svg>
  </span>
</template>

<style scoped>
.product-thumb {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  overflow: hidden;
  background: #eef0f2;
  border: 1px solid #e2e6ec;
}

.product-thumb svg {
  width: 82%;
  height: 82%;
}
</style>
