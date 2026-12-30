import { describe, expect, it } from 'vitest'
import {
  addMinutes,
  dateOf,
  dateTimeOf,
  formatMoney,
  formatSignedPercent,
  formatSignedPoints,
  nowIso,
  relativeFromNow,
} from '@/domain/format'
import { decisionTone, orderStatusTone, ticketPriorityTone, ticketStatusTone, toolStatusTone } from '@/domain/display'
import { TOOL_LABEL, TOOL_RISK } from '@/domain/tools'

describe('format helpers', () => {
  it('formats money with two decimals and thousands separators', () => {
    expect(formatMoney(239)).toBe('¥239.00')
    expect(formatMoney(1280.5)).toBe('¥1,280.50')
    expect(formatMoney(-12)).toBe('-¥12.00')
  })

  it('slices ISO timestamps without timezone math', () => {
    const iso = '2026-12-29T20:52:16+08:00'
    expect(dateOf(iso)).toBe('12-29')
    expect(dateTimeOf(iso)).toBe('12-29 20:52')
    expect(addMinutes(iso, 125)).toBe('2026-12-29T22:57:16+08:00')
  })

  it('describes recent timestamps relative to the real clock', () => {
    const now = nowIso()
    expect(relativeFromNow(now)).toBe('刚刚')
    expect(relativeFromNow(addMinutes(now, -180))).toBe('3 小时前')
    expect(relativeFromNow('2026-01-01T09:00:00+08:00')).toBe('01-01')
  })

  it('formats percentage-point deltas for the dashboard', () => {
    expect(formatSignedPoints(0.012)).toBe('+1.2 pt')
    expect(formatSignedPoints(-0.0002)).toBe('0.0 pt')
    expect(formatSignedPercent(-0.034)).toBe('−3.4%')
  })
})

describe('display tones and tool metadata', () => {
  it('maps statuses to pill tones', () => {
    expect(orderStatusTone('运输中')).toBe('accent')
    expect(ticketStatusTone('已解决')).toBe('pos')
    expect(ticketPriorityTone('紧急')).toBe('neg')
    expect(decisionTone('PRELIMINARY_ELIGIBLE')).toBe('pos')
    expect(decisionTone('NEED_HUMAN_REVIEW')).toBe('warn')
    expect(toolStatusTone('ok')).toBe('pos')
    expect(toolStatusTone('denied')).toBe('neg')
  })

  it('labels every tool including the LLM generation step', () => {
    expect(TOOL_LABEL.llm_generate).toBe('生成回复')
    expect(TOOL_RISK.llm_generate).toBe('低')
    expect(TOOL_LABEL.handoff_to_human).toBe('转接人工客服')
  })
})
