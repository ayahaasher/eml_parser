import { useEffect, useRef, useState } from 'react'

/** Returns a value that lags the input by `delay` ms. */
export function useDebounce<T>(value: T, delay = 300): T {
  const [v, setV] = useState(value)
  const t = useRef<number | undefined>(undefined)
  useEffect(() => {
    if (t.current) window.clearTimeout(t.current)
    t.current = window.setTimeout(() => setV(value), delay)
    return () => {
      if (t.current) window.clearTimeout(t.current)
    }
  }, [value, delay])
  return v
}
