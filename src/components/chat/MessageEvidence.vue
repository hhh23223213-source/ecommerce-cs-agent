<script setup lang="ts">
import { computed } from 'vue'
import { CircleCheck, CircleX, ChevronDown, ShieldCheck } from '@lucide/vue'
import type { ChatMessage } from '@/types/domain'

const props = withDefaults(defineProps<{ message: ChatMessage; defaultOpen?: boolean }>(), {
  defaultOpen: false,
})

const citations = computed(() => props.message.citations ?? [])
const traces = computed(() => props.message.traces ?? [])
const hasEvidence = computed(() => citations.value.length > 0 || traces.value.length > 0)
const summaryParts = computed(() => {
  const parts: string[] = []
  if (citations.value.length > 0) parts.push(`政策 ${citations.value.length} 条`)
  if (traces.value.length > 0) parts.push(`工具 ${traces.value.length} 次`)
  return parts.join(' · ')
})
</script>

<template>
  <details v-if="hasEvidence" class="evidence" :open="defaultOpen">
    <summary>
      <ShieldCheck :size="14" aria-hidden="true" />
      <span class="evidence-title">依据与执行过程</span>
      <span class="evidence-count">{{ summaryParts }}</span>
      <ChevronDown :size="14" class="chevron" aria-hidden="true" />
    </summary>
    <div class="evidence-body">
      <section v-if="citations.length > 0" class="evidence-section">
        <p class="evidence-label">政策依据</p>
        <ul class="citation-list">
          <li v-for="citation in citations" :key="`${citation.docId}-${citation.chunkId}`" class="citation-item">
            <div class="citation-head">
              <span class="citation-title">《{{ citation.docTitle }}》{{ citation.version }}</span>
              <span class="mono citation-score" :title="`相关度 ${citation.score.toFixed(2)}`">{{ citation.score.toFixed(2) }}</span>
            </div>
            <p class="citation-section">{{ citation.section }} · 生效 {{ citation.effectiveAt }}</p>
            <p class="citation-snippet">{{ citation.snippet }}</p>
          </li>
        </ul>
      </section>

      <section v-if="traces.length > 0" class="evidence-section">
        <p class="evidence-label">工具调用</p>
        <ul class="trace-list">
          <li v-for="trace in traces" :key="trace.id" class="trace-item">
            <CircleCheck v-if="trace.status === 'ok'" :size="14" class="trace-icon ok" aria-hidden="true" />
            <CircleX v-else :size="14" class="trace-icon bad" aria-hidden="true" />
            <div class="trace-copy">
              <div class="trace-head">
                <span class="trace-name">{{ trace.label }}</span>
                <code class="trace-tool">{{ trace.tool }}</code>
                <span class="trace-output">{{ trace.output }}</span>
                <span class="trace-time">{{ trace.durationMs }} ms</span>
              </div>
              <p class="trace-input"><span>入参</span>{{ trace.input }}</p>
            </div>
          </li>
        </ul>
      </section>
    </div>
  </details>
</template>

<style scoped>
.evidence {
  margin-top: 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.evidence summary {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 34px;
  padding: 6px 10px;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  list-style: none;
  user-select: none;
}

.evidence summary::-webkit-details-marker {
  display: none;
}

.evidence summary > svg:first-child {
  color: var(--accent);
  flex: none;
}

.evidence-title {
  white-space: nowrap;
}

.evidence-count {
  color: var(--faint);
  font-weight: 400;
  white-space: nowrap;
}

.evidence .chevron {
  margin-left: auto;
  flex: none;
  transition: transform var(--t-hover) ease;
}

.evidence[open] .chevron {
  transform: rotate(180deg);
}

.evidence-body {
  display: grid;
  gap: 12px;
  padding: 4px 10px 12px;
  border-top: 1px solid var(--rule);
}

.evidence-section {
  display: grid;
  gap: 6px;
  padding-top: 8px;
}

.evidence-label {
  color: var(--faint);
  font-size: 12px;
  font-weight: 500;
}

.citation-list {
  display: grid;
  gap: 8px;
}

.citation-item {
  padding: 9px 10px;
  border-radius: 6px;
  background: var(--raised);
}

.citation-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}

.citation-title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.citation-score {
  flex: none;
  color: var(--accent-strong);
  font-size: 12px;
}

.citation-section {
  margin-top: 2px;
  color: var(--faint);
  font-size: 12px;
}

.citation-snippet {
  margin-top: 5px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.trace-list {
  display: grid;
  gap: 8px;
}

.trace-item {
  display: flex;
  align-items: flex-start;
  gap: 7px;
}

.trace-icon {
  flex: none;
  margin-top: 2px;
}

.trace-icon.ok {
  color: var(--positive);
}

.trace-icon.bad {
  color: var(--negative);
}

.trace-copy {
  min-width: 0;
  flex: 1;
}

.trace-head {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 7px;
  font-size: 13px;
  line-height: 1.5;
}

.trace-name {
  font-weight: 500;
  white-space: nowrap;
}

.trace-tool {
  color: var(--muted);
  font-size: 13px;
}

.trace-output {
  flex: 1;
  min-width: 0;
  color: var(--muted);
  font-size: 13px;
  overflow-wrap: anywhere;
}

.trace-time {
  flex: none;
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.trace-input {
  margin-top: 2px;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.trace-input span {
  margin-right: 6px;
  color: var(--faint);
  font-weight: 500;
}
</style>
