import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import clsx from 'clsx'

type Kind = 'info' | 'success' | 'danger'
type Toast = {
  id: number
  msg: string
  kind: Kind
  actionText?: string
  onAction?: () => void
}

const Ctx = createContext<{ push: (t: Omit<Toast, 'id'>) => void }>({ push: () => {} })

export function ToastProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<Toast[]>([])
  const push = useCallback((t: Omit<Toast, 'id'>) => {
    const id = Date.now() + Math.random()
    setList((l) => [...l, { ...t, id }])
    setTimeout(() => setList((l) => l.filter((x) => x.id !== id)), 6000)
  }, [])
  const remove = (id: number) => setList((l) => l.filter((x) => x.id !== id))

  return (
    <Ctx.Provider value={{ push }}>
      {children}
      <div className="fixed bottom-6 right-6 z-50 space-y-2">
        {list.map((t) => (
          <div
            key={t.id}
            className={clsx(
              'animate-toast-in rounded-full pl-5 pr-2 py-2 shadow-xl text-sm flex items-center gap-3 max-w-sm',
              t.kind === 'success' && 'bg-emerald-600 text-white',
              t.kind === 'danger' && 'bg-rose-600 text-white',
              t.kind === 'info' && 'bg-zinc-900 text-white',
            )}
          >
            <span className="flex-1">{t.msg}</span>
            {t.actionText && (
              <button
                className="px-3 py-1 rounded-full bg-white/15 hover:bg-white/25 text-xs font-medium"
                onClick={() => {
                  t.onAction?.()
                  remove(t.id)
                }}
              >
                {t.actionText}
              </button>
            )}
            <button className="px-2 text-white/70 hover:text-white" onClick={() => remove(t.id)}>
              ✕
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export const useToast = () => useContext(Ctx)
