import { useEffect, useRef, useState } from 'react'

export type LogKind = 'info' | 'good' | 'warn' | 'err' | 'muted'
export type LogEntry = { id: number; ts: string; text: string; kind: LogKind }

export type Phase = 'extract' | 'parse' | 'store' | 'index' | 'done' | null

export type JobLive = {
  jobId: string
  phase: Phase
  parsed: number
  failed: number
  total: number
  currentFile: string | null
  currentSize: number | null
  logs: LogEntry[]
  done: boolean
  ok: boolean
  durationMs: number | null
  error: string | null
}

const initial = (jobId: string): JobLive => ({
  jobId,
  phase: null,
  parsed: 0,
  failed: 0,
  total: 0,
  currentFile: null,
  currentSize: null,
  logs: [],
  done: false,
  ok: true,
  durationMs: null,
  error: null,
})

function escape(s: string) {
  return s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!))
}

const PHASE_LABEL: Record<string, string> = {
  extract: '解压',
  parse: '解析',
  store: '入库',
  index: '索引',
  done: '完成',
}

export function useJobEvents(jobId: string | null): JobLive | null {
  const [state, setState] = useState<JobLive | null>(null)
  const logSeqRef = useRef(0)

  useEffect(() => {
    if (!jobId) {
      setState(null)
      return
    }
    setState(initial(jobId))
    const es = new EventSource(`/api/jobs/${jobId}/events`)

    const pushLog = (s: JobLive, text: string, kind: LogKind): JobLive => {
      const ts = new Date().toLocaleTimeString('en-GB')
      const id = ++logSeqRef.current
      const next = s.logs.concat({ id, ts, text, kind })
      return { ...s, logs: next.length > 500 ? next.slice(-500) : next }
    }

    const apply = (data: Record<string, unknown>) => {
      setState((prev) => {
        if (!prev) return prev
        const t = String(data.type)
        if (t === 'phase') {
          const phase = data.phase as Phase
          const label = PHASE_LABEL[String(data.phase)] ?? String(data.phase)
          return pushLog({ ...prev, phase }, `▸ 进入 <b>${label}</b> 阶段`, 'info')
        }
        if (t === 'progress') {
          return {
            ...prev,
            parsed: Number(data.parsed) || 0,
            failed: Number(data.failed) || 0,
            total: Number(data.total) || 0,
          }
        }
        if (t === 'file') {
          const action = String(data.action)
          const path = String(data.path ?? '')
          if (action === 'parsing') {
            return { ...prev, currentFile: path, currentSize: typeof data.size === 'number' ? data.size : null }
          }
          if (action === 'parsed') {
            const sz =
              typeof data.size === 'number'
                ? ` <span class="text-zinc-500">(${(data.size / 1024).toFixed(1)} KB)</span>`
                : ''
            const idx = prev.parsed + 1
            const last = prev.total > 0 && idx === prev.total
            if (idx % 5 === 0 || last) {
              return pushLog(prev, `✓ 解析 <span class="text-zinc-300">${escape(path)}</span>${sz}`, 'good')
            }
            return prev
          }
          if (action === 'failed') {
            return pushLog(prev, `✗ <b class="text-white">${escape(path)}</b> — ${escape(String(data.reason ?? ''))}`, 'err')
          }
          if (action === 'extracting') {
            return pushLog(prev, `▸ 解压 <span class="text-zinc-300">${escape(path)}</span>`, 'info')
          }
          if (action === 'extracted') {
            const f = typeof data.files === 'number' ? ` (${data.files} 文件)` : ''
            return pushLog(prev, `✓ 解压完成 <span class="text-zinc-300">${escape(path)}</span>${f}`, 'good')
          }
          return prev
        }
        if (t === 'done') {
          const parsed = Number(data.parsed) || 0
          const failed = Number(data.failed) || 0
          const ms = Number(data.duration_ms) || 0
          const ok = Boolean(data.ok)
          return pushLog(
            {
              ...prev,
              done: true,
              ok,
              durationMs: ms,
              parsed,
              failed,
              phase: 'done',
              error: typeof data.error === 'string' ? data.error : null,
            },
            `▸ 完成 · 成功 <b class="text-white">${parsed}</b> · 失败 <b class="text-white">${failed}</b> · 用时 <b class="text-white">${(ms / 1000).toFixed(1)}s</b>`,
            ok ? 'good' : 'warn',
          )
        }
        return prev
      })
    }

    const handle = (e: MessageEvent) => {
      try {
        apply(JSON.parse(e.data))
      } catch {
        /* ignore */
      }
    }

    const evts = ['phase', 'progress', 'file', 'done']
    evts.forEach((t) => es.addEventListener(t, handle as EventListener))
    es.onerror = () => {
      // browser auto-retries; we close once 'done' arrived
      setState((s) => {
        if (s?.done) es.close()
        return s
      })
    }

    return () => es.close()
  }, [jobId])

  return state
}
