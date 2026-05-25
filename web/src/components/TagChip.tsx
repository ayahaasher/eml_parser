import type { TagInfo } from '../lib/api'
import clsx from 'clsx'
import { X } from 'lucide-react'

export const TAG_COLOR_CLS: Record<string, string> = {
  sky: 'bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 border-sky-200 dark:border-sky-500/30',
  rose: 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300 border-rose-200 dark:border-rose-500/30',
  amber: 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300 border-amber-200 dark:border-amber-500/30',
  emerald: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300 border-emerald-200 dark:border-emerald-500/30',
  violet: 'bg-violet-50 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300 border-violet-200 dark:border-violet-500/30',
  indigo: 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300 border-indigo-200 dark:border-indigo-500/30',
  stone: 'bg-stone-100 text-stone-700 dark:bg-stone-500/15 dark:text-stone-300 border-stone-300 dark:border-stone-500/30',
}
export const TAG_DOT_CLS: Record<string, string> = {
  sky: 'bg-sky-400',
  rose: 'bg-rose-400',
  amber: 'bg-amber-400',
  emerald: 'bg-emerald-400',
  violet: 'bg-violet-400',
  indigo: 'bg-indigo-400',
  stone: 'bg-stone-400',
}

export function TagChip({
  tag,
  onRemove,
  className,
  size = 'sm',
}: {
  tag: TagInfo
  onRemove?: () => void
  className?: string
  size?: 'sm' | 'md'
}) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded-full border',
        size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs',
        TAG_COLOR_CLS[tag.color] ?? TAG_COLOR_CLS.sky,
        className,
      )}
    >
      <span className={clsx('w-1.5 h-1.5 rounded-full', TAG_DOT_CLS[tag.color] ?? TAG_DOT_CLS.sky)} />
      {tag.name}
      {onRemove && (
        <button
          onClick={(e) => {
            e.preventDefault()
            e.stopPropagation()
            onRemove()
          }}
          className="ml-0.5 opacity-60 hover:opacity-100"
          title="移除标签"
        >
          <X className="w-3 h-3" />
        </button>
      )}
    </span>
  )
}
