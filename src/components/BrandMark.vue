<script setup lang="ts">
withDefaults(defineProps<{ size?: number }>(), { size: 28 })
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 32 32"
    fill="none"
    aria-hidden="true"
    class="brand-mark"
  >
    <rect width="32" height="32" rx="8" fill="#1d5fbf" />
    <path
      d="M7 19.5c3.2 0 4.2-2.4 5.6-5.2C13.9 11.6 15.5 9 19 9c2.6 0 4.6 1.4 5.8 3.6l-2.6 1.4c-.9-1.4-1.9-2-3.2-2-2.1 0-3.1 1.6-4.2 3.7C13.3 18.5 11.6 22 7 22z"
      fill="#ffffff"
    />
    <path d="M9 24h16c-1.2 2.3-4 3.8-8 3.8S10.2 26.3 9 24z" fill="#ffffff" opacity=".86" />
  </svg>
</template>

<style scoped>
.brand-mark {
  flex: none;
}
</style>
