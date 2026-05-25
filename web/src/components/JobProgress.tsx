import { useEffect, useRef } from 'react'
import clsx from 'clsx'
import type { JobLive } from '../lib/useJobEvents'

const STEPS = [
  { key: 'extract', label: '1. 解压' },
  { key: 'parse', label: '2. 解析' },
  { key: 'store', label: '3. 入库' },
  { key: 'index', label: '4. 索引' },
] as const

export function JobProgress({ live }: { live: JobLive }) {
  const logRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = logRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [live.logs.length])

  const pct = live.total > 0 ? Math.min(100, ((live.parsed + live.failed) / live.total) * 100) : live.done ? 100 : 5
  const eta = computeEta(live)

  return (
    <div className="mt-6 rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 overflow-hidden">
      {/* header */}
      <div className="px-6 py-4 border-b border-gray-100 dark:border-zinc-800 flex items-center gap-4">
        <span className="relative flex h-2.5 w-2.5">
          {!live.done ? (
            <>
              <span className="absolute inline-flex h-full w-full rounded-full bg-sky-400 opacity-75 animate-pulse-dot" />
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-sky-500" />
            </>
          ) : live.ok ? (
            <span className="inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
          ) : (
            <span className="inline-flex rounded-full h-2.5 w-2.5 bg-amber-500" />
          )}
        </span>
        <div className="flex-1 min-w-0">
          <div className="font-serif text-lg">job #{live.jobId.slice(0, 6)}</div>
          <div className="text-xs text-gray-500 dark:text-zinc-400 mt-0.5">
            {phaseLabel(live)} · 已解析 <b className="text-gray-900 dark:text-zinc-100">{live.parsed}</b> /{' '}
            <span className="tabular-nums">{live.total || '—'}</span>
            {live.failed > 0 && (
              <>
                {' · '}失败 <b className="text-rose-500">{live.failed}</b>
              </>
            )}
          </div>
        </div>
        <span className={statusBadge(live)}>{statusText(live)}</span>
      </div>

      {/* progress + now-processing + steps */}
      <div className="px-6 pt-5">
        <div className="flex items-end justify-between text-xs text-gray-500 dark:text-zinc-400 mb-2">
          <div>
            已解析 <b className="text-gray-900 dark:text-zinc-100 tabular-nums">{live.parsed}</b> /{' '}
            <span className="tabular-nums">{live.total}</span> · 失败{' '}
            <b className="text-rose-500 tabular-nums">{live.failed}</b>
          </div>
          <div className="tabular-nums">{eta}</div>
        </div>
        <div className="h-2 rounded-full bg-gray-100 dark:bg-zinc-800 overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-sky-400 to-sky-500 transition-all duration-200"
            style={{ width: `${pct}%` }}
          />
        </div>

        <div className="mt-4 rounded-xl bg-stone-50 dark:bg-zinc-800/50 border border-gray-100 dark:border-zinc-800 px-4 py-3 flex items-center gap-3 text-sm">
          <span className="text-sky-500">▸</span>
          <span className="text-gray-500 dark:text-zinc-400 shrink-0">正在处理</span>
          <span className="font-mono text-[13px] truncate text-gray-900 dark:text-zinc-100 flex-1">
            {live.currentFile ?? '—'}
          </span>
          <span className="text-xs text-gray-500 dark:text-zinc-500 tabular-nums">
            {live.currentSize != null ? `${(live.currentSize / 1024).toFixed(0)} KB` : '—'}
          </span>
        </div>

        <div className="mt-4 grid grid-cols-4 gap-2 text-xs">
          {STEPS.map((s) => {
            const active = live.phase === s.key
            const done = (() => {
              if (live.done) return true
              const order = STEPS.map((x) => x.key) as string[]
              return order.indexOf(live.phase || '') > order.indexOf(s.key)
            })()
            return (
              <div
                key={s.key}
                className="rounded-lg border border-gray-100 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-3"
              >
                <div className="flex items-center gap-2">
                  <span
                    className={clsx(
                      'w-1.5 h-1.5 rounded-full',
                      done ? 'bg-emerald-500' : active ? 'bg-sky-500 animate-pulse-dot' : 'bg-gray-300 dark:bg-zinc-700',
                    )}
                  />
                  <span className="text-gray-500 dark:text-zinc-400">{s.label}</span>
                </div>
                <div className="mt-1 text-gray-900 dark:text-zinc-100 font-medium">
                  {s.key === 'parse' ? `${live.parsed} 封` : s.key === 'extract' && live.total ? `${live.total} 封` : '—'}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* live log */}
      <div className="mt-5 mx-6 mb-6 rounded-xl bg-zinc-950 text-zinc-100 border border-zinc-800 overflow-hidden">
        <div className="px-4 py-2 border-b border-zinc-800 flex items-center text-xs">
          <span className="text-zinc-400">处理日志</span>
          <span className="ml-auto text-zinc-500">
            实时 · <span>{live.logs.length}</span> 行
          </span>
        </div>
        <div ref={logRef} className="font-mono text-[12px] leading-[18px] px-4 py-3 h-56 overflow-y-auto scroll-y">
          {live.logs.length === 0 && <div className="text-zinc-500">等待事件…</div>}
          {live.logs.map((l) => (
            <div
              key={l.id}
              className={clsx(
                'animate-log-in',
                l.kind === 'good' && 'text-emerald-400',
                l.kind === 'warn' && 'text-amber-400',
                l.kind === 'err' && 'text-rose-400',
                l.kind === 'muted' && 'text-zinc-500',
                l.kind === 'info' && 'text-zinc-300',
              )}
            >
              <span className="text-zinc-500 mr-2">{l.ts}</span>
              <span dangerouslySetInnerHTML={{ __html: l.text }} />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function phaseLabel(l: JobLive) {
  if (l.done) return '完成'
  if (l.phase === 'extract') return '解压中…'
  if (l.phase === 'parse') return '解析中…'
  if (l.phase === 'store') return '入库中…'
  if (l.phase === 'index') return '建索引…'
  return '准备中…'
}
function statusText(l: JobLive) {
  if (!l.done) return '进行中'
  return l.ok ? '完成' : '部分失败'
}
function statusBadge(l: JobLive) {
  const base = 'text-xs px-2.5 py-1 rounded-full'
  if (!l.done) return `${base} bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300`
  if (l.ok) return `${base} bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300`
  return `${base} bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300`
}
function computeEta(l: JobLive) {
  if (l.done) return l.durationMs != null ? `用时 ${(l.durationMs / 1000).toFixed(1)}s` : ''
  return '处理中…'
}
