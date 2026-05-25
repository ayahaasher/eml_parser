import { useEffect, useState } from 'react'
import { api, type JobStatus } from './api'

/**
 * Poll-based job watcher. Phase 2 will swap this for SSE without changing
 * the consumer interface — same JobStatus shape comes back.
 */
export function useJobStatus(jobId: string | null, intervalMs = 800) {
  const [status, setStatus] = useState<JobStatus | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!jobId) {
      setStatus(null)
      return
    }
    let cancelled = false
    let timer: number | undefined

    const tick = async () => {
      try {
        const s = await api.getJob(jobId)
        if (cancelled) return
        setStatus(s)
        if (s.status === 'done' || s.status === 'failed' || s.status === 'cancelled') return
        timer = window.setTimeout(tick, intervalMs)
      } catch (e) {
        if (cancelled) return
        setError(e instanceof Error ? e.message : 'unknown error')
      }
    }
    tick()

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [jobId, intervalMs])

  return { status, error }
}
