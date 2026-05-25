import { useEffect, useState } from 'react'
import clsx from 'clsx'
import { AlertTriangle } from 'lucide-react'

type Props = {
  open: boolean
  count: number
  preview: string[]
  onCancel: () => void
  onConfirm: () => void
  destructive?: boolean
  title?: string
  body?: string
  confirmText?: string
}

export function ConfirmDialog({
  open,
  count,
  preview,
  onCancel,
  onConfirm,
  destructive = true,
  title = '确认删除？',
  body,
  confirmText = '确认删除',
}: Props) {
  const [mounted, setMounted] = useState(false)
  useEffect(() => {
    if (open) setMounted(true)
  }, [open])

  // close on Esc
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCancel()
      if (e.key === 'Enter') onConfirm()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onCancel, onConfirm])

  if (!mounted) return null

  return (
    <div
      className={clsx(
        'fixed inset-0 z-40 flex items-center justify-center bg-black/40 backdrop-blur-sm transition',
        open ? 'opacity-100' : 'pointer-events-none opacity-0',
      )}
      onClick={onCancel}
    >
      <div
        className={clsx(
          'bg-white dark:bg-zinc-900 rounded-2xl shadow-2xl w-[440px] p-6 border border-gray-100 dark:border-zinc-800 transition',
          open ? 'translate-y-0' : 'translate-y-3',
        )}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3">
          {destructive && (
            <div className="w-9 h-9 rounded-full bg-rose-50 dark:bg-rose-500/10 text-rose-600 dark:text-rose-400 flex items-center justify-center shrink-0">
              <AlertTriangle className="w-4 h-4" />
            </div>
          )}
          <div className="flex-1">
            <h2 className="font-serif text-xl">{title}</h2>
            <p className="text-sm text-gray-600 dark:text-zinc-300 mt-2">
              {body ?? `将删除选中的 ${count} 封邮件，可在回收站内 30 天恢复。`}
            </p>
          </div>
        </div>
        {preview.length > 0 && (
          <div className="mt-4 rounded-xl bg-stone-50 dark:bg-zinc-800/50 p-3 text-xs text-gray-600 dark:text-zinc-400 max-h-40 overflow-y-auto scroll-y border border-gray-100 dark:border-zinc-800">
            {preview.slice(0, 8).map((line, i) => (
              <div key={i} className="truncate py-0.5">
                · {line}
              </div>
            ))}
            {preview.length > 8 && <div className="text-gray-400 py-0.5">…还有 {preview.length - 8} 封</div>}
          </div>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <button
            onClick={onCancel}
            className="px-4 py-1.5 rounded-full border border-gray-200 dark:border-zinc-700 text-sm hover:bg-gray-100 dark:hover:bg-zinc-800"
          >
            取消
          </button>
          <button
            onClick={onConfirm}
            className={clsx(
              'px-4 py-1.5 rounded-full text-sm font-medium text-white',
              destructive ? 'bg-rose-500 hover:bg-rose-600' : 'bg-sky-500 hover:bg-sky-600',
            )}
          >
            {confirmText}
          </button>
        </div>
      </div>
    </div>
  )
}
