<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    name: string
    tint?: string
    size?: number
  }>(),
  { tint: '#1d5fbf', size: 32 },
)

const initial = computed(() => props.name.trim().slice(0, 1) || '客')
</script>

<template>
  <span
    class="person-avatar"
    :style="{
      width: `${size}px`,
      height: `${size}px`,
      fontSize: `${Math.max(11, Math.round(size * 0.4))}px`,
      color: tint,
      background: `${tint}1a`,
      boxShadow: `inset 0 0 0 1px ${tint}29`,
    }"
    aria-hidden="true"
  >
    {{ initial }}
  </span>
</template>

<style scoped>
.person-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  border-radius: 50%;
  font-weight: 600;
  line-height: 1;
  letter-spacing: 0;
}
</style>
