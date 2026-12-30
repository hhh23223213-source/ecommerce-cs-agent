export function formatMoney(value: number): string {
  const sign = value < 0 ? '-' : ''
  return `${sign}¥${Math.abs(value).toLocaleString('zh-CN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

export function formatInteger(value: number): string {
  return value.toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}

export function formatPercent(ratio: number, digits = 1): string {
  return `${(ratio * 100).toFixed(digits)}%`
}

export function formatSigned(value: number, digits = 0): string {
  const abs = Math.abs(value).toLocaleString('zh-CN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
  return value > 0 ? `+${abs}` : value < 0 ? `−${abs}` : abs
}

export function formatSignedPercent(ratio: number, digits = 1): string {
  const points = Math.abs(ratio * 100)
  if (points < 0.05) return '0.0%'
  return `${ratio > 0 ? '+' : '−'}${points.toFixed(digits)}%`
}

/** Difference between two percentages, expressed in percentage points. */
export function formatSignedPoints(pointsRatio: number, digits = 1): string {
  const points = Math.abs(pointsRatio * 100)
  if (points < 0.05) return '0.0 pt'
  return `${pointsRatio > 0 ? '+' : '−'}${points.toFixed(digits)} pt`
}

export function dateOf(iso: string): string {
  return iso.slice(5, 10)
}

export function timeOf(iso: string): string {
  return iso.slice(11, 16)
}

export function dateTimeOf(iso: string): string {
  return `${iso.slice(5, 10)} ${iso.slice(11, 16)}`
}

export function fullDateTimeOf(iso: string): string {
  return `${iso.slice(0, 10)} ${iso.slice(11, 16)}`
}

export function minutesBetween(fromIso: string, toIso: string): number {
  return Math.round((Date.parse(toIso) - Date.parse(fromIso)) / 60000)
}

export function addMinutes(iso: string, minutes: number): string {
  const base = Date.parse(iso) + minutes * 60000
  const date = new Date(base + 8 * 3600_000)
  return `${date.toISOString().slice(0, 19)}+08:00`
}

export function relativeFromNow(iso: string): string {
  const now = nowIso()
  const diff = minutesBetween(iso, now)
  if (diff < 1) return '刚刚'
  if (diff < 60) return `${diff} 分钟前`
  const sameDay = iso.slice(0, 10) === now.slice(0, 10)
  if (sameDay && diff < 600) return `${Math.floor(diff / 60)} 小时前`
  if (sameDay) return `今天 ${timeOf(iso)}`
  const dayDiff = Math.round((Date.parse(now.slice(0, 10)) - Date.parse(iso.slice(0, 10))) / 86_400_000)
  if (dayDiff === 1) return `昨天 ${timeOf(iso)}`
  if (dayDiff > 1 && dayDiff < 7) return `${dayDiff} 天前`
  return dateOf(iso)
}

export function hoursSince(iso: string, now = nowIso()): number {
  return (Date.parse(now) - Date.parse(iso)) / 3_600_000
}

/** Current wall-clock time in the demo's +08:00 offset, formatted like the seed data. */
export function nowIso(): string {
  const shifted = new Date(Date.now() + 8 * 3_600_000)
  return `${shifted.toISOString().slice(0, 19)}+08:00`
}

export function plural(n: number, unit: string): string {
  return `${formatInteger(n)} ${unit}`
}
