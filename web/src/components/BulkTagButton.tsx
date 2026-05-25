import { useEffect, useRef, useState } from 'react'
import clsx from 'clsx'
import { Plus, Tag as TagIcon } from 'lucide-react'
import { api, type TagInfo } from '../lib/api'
import { TAG_DOT_CLS } from './TagChip'

const COLORS = ['sky', 'rose', 'amber', 'emerald', 'violet', 'indigo', 'stone']

/** Bulk tag picker for the list page floating action bar.
 *
 * Renders a button that opens a popover; clicking a tag invokes onApply with that
 * tag and lets the parent attach it to all currently-selected mails. Supports
 * inline-creating a new tag.
 */
export function BulkTagButton({
  count,
  onApply,
}: {
  count: number
  onApply: (t: TagInfo) => Promise<void>
}) {
  const [open, setOpen] = useState(false)
  const [all, setAll] = useState<TagInfo[]>([])
  const [filter, setFilter] = useState('')
  const [busy, setBusy] = useState<number | 'new' | null>(null)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    api.listTags().then((r) => setAll(r.items)).catch(() => {})
  }, [open])

  useEffect(() => {
    if (!open) return
    const onClick = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    window.addEventListener('mousedown', onClick)
    return () => window.removeEventListener('mousedown', onClick)
  }, [open])

  const filtered = all.filter((t) => t.name.toLowerCase().includes(filter.toLowerCase()))
  const hasExact = filtered.some((t) => t.name === filter.trim())

  async function applyOne(tag: TagInfo) {
    setBusy(tag.id)
    try {
      await onApply(tag)
      setOpen(false)
    } finally {
      setBusy(null)
    }
  }

  async function createAndApply() {
    const name = filter.trim()
    if (!name || busy) return
    setBusy('new')
    try {
      const created = await api.createTag(name, COLORS[all.length % COLORS.length])
      setAll((arr) => (arr.find((t) => t.id === created.id) ? arr : [...arr, created]))
      await onApply(created)
      setFilter('')
      setOpen(false)
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="px-4 py-1.5 rounded-full bg-stone-100 dark:bg-zinc-800 hover:bg-stone-200 dark:hover:bg-zinc-700 text-xs font-medium flex items-center gap-1"
      >
        <TagIcon className="w-3.5 h-3.5" />
        打标签
      </button>
      {open && (
        <div className="absolute right-0 bottom-full mb-2 w-72 rounded-2xl bg-white dark:bg-zinc-900 shadow-2xl border border-gray-100 dark:border-zinc-800 z-30">
          <div className="p-2 border-b border-gray-100 dark:border-zinc-800">
            <input
              autoFocus
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !hasExact && filter.trim()) {
                  e.preventDefault()
                  createAndApply()
                }
              }}
              placeholder={`给 ${count} 封邮件添加标签…`}
              className="w-full px-3 py-1.5 rounded-lg bg-stone-50 dark:bg-zinc-800 outline-none text-sm placeholder:text-gray-400"
            />
          </div>
          <div className="max-h-60 overflow-y-auto scroll-y py-1">
            {filtered.length === 0 && filter.trim() && (
              <button
                onClick={createAndApply}
                disabled={busy !== null}
                className="w-full text-left px-3 py-2 text-sm hover:bg-stone-50 dark:hover:bg-zinc-800 flex items-center gap-2 disabled:opacity-50"
              >
                <Plus className="w-3.5 h-3.5 text-sky-500" />
                新建 <b>{filter.trim()}</b> 并应用到 {count} 封
              </button>
            )}
            {filtered.length === 0 && !filter.trim() && all.length === 0 && (
              <div className="px-3 py-3 text-xs text-gray-400">还没有任何标签 · 输入名称创建</div>
            )}
            {filtered.map((t) => (
              <button
                key={t.id}
                onClick={() => applyOne(t)}
                disabled={busy !== null}
                className="w-full text-left px-3 py-2 text-sm hover:bg-stone-50 dark:hover:bg-zinc-800 flex items-center gap-2 disabled:opacity-50"
              >
                <span className={clsx('w-2 h-2 rounded-full', TAG_DOT_CLS[t.color] ?? TAG_DOT_CLS.sky)} />
                <span className="flex-1 truncate">{t.name}</span>
                {busy === t.id ? (
                  <span className="text-xs text-gray-400">应用中…</span>
                ) : (
                  <span className="text-xs text-gray-400">{t.count ?? 0} 封</span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
