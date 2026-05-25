/** UI preferences stored in localStorage. Lightweight reactive read via storage event. */
import { useEffect, useState } from 'react'

export type Density = 'compact' | 'standard' | 'comfortable'
export type PageSize = 25 | 50 | 100
export type DateFormat = 'iso' | 'cn' | 'relative'
export type Tz = 'local' | 'utc'

export type Prefs = {
  density: Density
  page_size: PageSize
  date_format: DateFormat
  tz: Tz
}

const DEFAULTS: Prefs = {
  density: 'standard',
  page_size: 50,
  date_format: 'iso',
  tz: 'local',
}

const KEY = 'eml-prefs-v1'

function read(): Prefs {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return DEFAULTS
    return { ...DEFAULTS, ...JSON.parse(raw) }
  } catch {
    return DEFAULTS
  }
}

let current: Prefs = read()
const listeners = new Set<(p: Prefs) => void>()

export function getPrefs(): Prefs {
  return current
}

export function setPrefs(patch: Partial<Prefs>): void {
  current = { ...current, ...patch }
  localStorage.setItem(KEY, JSON.stringify(current))
  listeners.forEach((l) => l(current))
}

export function usePrefs(): [Prefs, (p: Partial<Prefs>) => void] {
  const [val, setVal] = useState(current)
  useEffect(() => {
    listeners.add(setVal)
    return () => {
      listeners.delete(setVal)
    }
  }, [])
  return [val, setPrefs]
}

// shared formatters
export function formatDate(iso: string | null | undefined, prefs: Prefs = current): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return iso
  if (prefs.date_format === 'relative') {
    const diff = (d.getTime() - Date.now()) / 1000
    return formatRelative(diff)
  }
  if (prefs.date_format === 'cn') {
    return d.toLocaleString(prefs.tz === 'utc' ? 'zh-CN' : 'zh-CN', {
      timeZone: prefs.tz === 'utc' ? 'UTC' : undefined,
      year: 'numeric',
      month: 'long',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  }
  // iso
  const opts: Intl.DateTimeFormatOptions = {
    timeZone: prefs.tz === 'utc' ? 'UTC' : undefined,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }
  return d.toLocaleString('zh-CN', opts).replaceAll('/', '-')
}

function formatRelative(secondsFromNow: number): string {
  const abs = Math.abs(secondsFromNow)
  const sign = secondsFromNow < 0 ? '前' : '后'
  if (abs < 60) return `刚刚`
  if (abs < 3600) return `${Math.round(abs / 60)} 分钟${sign}`
  if (abs < 86400) return `${Math.round(abs / 3600)} 小时${sign}`
  if (abs < 86400 * 30) return `${Math.round(abs / 86400)} 天${sign}`
  if (abs < 86400 * 365) return `${Math.round(abs / 86400 / 30)} 个月${sign}`
  return `${Math.round(abs / 86400 / 365)} 年${sign}`
}

export function densityRowPad(d: Density): string {
  return d === 'compact' ? 'p-2.5' : d === 'comfortable' ? 'p-5' : 'p-4'
}
