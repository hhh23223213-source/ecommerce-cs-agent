<script setup lang="ts">
withDefaults(defineProps<{ title: string; description?: string; compact?: boolean }>(), {
  compact: false,
})
</script>

<template>
  <div class="empty-state" :class="{ compact }">
    <strong>{{ title }}</strong>
    <p v-if="description">{{ description }}</p>
    <slot />
  </div>
</template>

<style scoped>
.empty-state.compact {
  padding: 16px;
}
</style>
