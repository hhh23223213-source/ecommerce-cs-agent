<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { formatInteger } from '@/domain/format'

interface SeriesInput {
  name: string
  values: Array<number | null>
  colour?: string
}

const props = withDefaults(
  defineProps<{
    labels: string[]
    series: SeriesInput[]
    height?: number
    format?: (value: number) => string
    tickFormat?: (value: number) => string
    xAt?: number[]
    annotations?: Array<Record<string, unknown>>
    reference?: Record<string, unknown> | Array<Record<string, unknown>>
    today?: number
    todayLabel?: string
    endLabel?: boolean
    min?: number
    max?: number
    yTicks?: number[]
  }>(),
  { height: 228, format: formatInteger, endLabel: false, todayLabel: '今天' },
)

const el = ref<HTMLDivElement | null>(null)

function draw(): void {
  const node = el.value
  if (!node || !window.Charts?.line) return
  const options: Record<string, unknown> = {
    labels: props.labels,
    series: props.series,
    height: props.height,
    format: props.format,
    endLabel: props.endLabel,
    todayLabel: props.todayLabel,
  }
  if (props.tickFormat) options.tickFormat = props.tickFormat
  if (props.xAt) options.xAt = props.xAt
  if (props.annotations) options.annotations = props.annotations
  if (props.reference) options.reference = props.reference
  if (props.today !== undefined) options.today = props.today
  if (props.min !== undefined) options.min = props.min
  if (props.max !== undefined) options.max = props.max
  if (props.yTicks) options.yTicks = props.yTicks
  window.Charts.line(node, options)
}

onMounted(() => {
  void nextTick(draw)
})

watch(
  () => [props.labels, props.series, props.height, props.today, props.endLabel, props.max, props.min],
  () => {
    void nextTick(draw)
  },
  { deep: true },
)
</script>

<template>
  <div ref="el" class="chart line-chart" />
</template>

<style scoped>
.line-chart {
  width: 100%;
  min-height: 120px;
}
</style>
