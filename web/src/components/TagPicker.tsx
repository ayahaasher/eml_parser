import { useEffect, useRef, useState } from 'react'
import clsx from 'clsx'
import { Plus, Tag as TagIcon } from 'lucide-react'
import { api, type TagInfo } from '../lib/api'
import { TagChip, TAG_DOT_CLS } from './TagChip'

const COLORS = ['sky', 'rose', 'amber', 'emerald', 'violet', 'indigo', 'stone']

export function TagPicker({
  attached,
  onAttach,
  onDetach,
}: {
  attached: TagInfo[]
  onAttach: (t: TagInfo) => Promise<void>
  onDetach: (t: TagInfo) => Promise<void>
}) {
  const [open, setOpen] = useState(false)
  const [all, setAll] = useState<TagInfo[]>([])
  const [filter, setFilter] = useState('')
  const [creating, setCreating] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  // load all tags when opening
  useEffect(() => {
    if (!open) return
    api.listTags().then((r) => setAll(r.items)).catch(() => {})
  }, [open])

  // close on outside click
  useEffect(() => {
    if (!open) return
    const onClick = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    window.addEventListener('mousedown', onClick)
    return () => window.removeEventListener('mousedown', onClick)
  }, [open])

  const attachedIds = new Set(attached.map((t) => t.id))
  const filtered = all.filter((t) => t.name.toLowerCase().includes(filter.toLowerCase()))
  const exact = filtered.find((t) => t.name === filter.trim())

  async function handleCreate() {
    const name = filter.trim()
    if (!name || creating) return
    setCreating(true)
    try {
      const created = await api.createTag(name, pickColor())
      setAll((arr) => (arr.find((t) => t.id === created.id) ? arr : [...arr, created]))
      await onAttach(created)
      setFilter('')
    } finally {
      setCreating(false)
    }
  }

  function pickColor() {
    return COLORS[all.length % COLORS.length]
  }

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="px-3 py-1.5 rounded-full border border-gray-200 dark:border-zinc-700 hover:bg-gray-100 dark:hover:bg-zinc-800 text-xs flex items-center gap-1"
      >
        <TagIcon className="w-3.5 h-3.5" />
        管理标签
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-72 rounded-2xl bg-white dark:bg-zinc-900 shadow-2xl border border-gray-100 dark:border-zinc-800 z-30">
          <div className="p-2 border-b border-gray-100 dark:border-zinc-800">
            <input
              autoFocus
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !exact && filter.trim()) {
                  e.preventDefault()
                  handleCreate()
                }
              }}
              placeholder="搜索或新建标签…"
              className="w-full px-3 py-1.5 rounded-lg bg-stone-50 dark:bg-zinc-800 outline-none text-sm placeholder:text-gray-400"
            />
          </div>
          <div className="max-h-60 overflow-y-auto scroll-y py-1">
            {filtered.length === 0 && filter.trim() && (
              <button
                onClick={handleCreate}
                disabled={creating}
                className="w-full text-left px-3 py-2 text-sm hover:bg-stone-50 dark:hover:bg-zinc-800 flex items-center gap-2"
              >
                <Plus className="w-3.5 h-3.5 text-sky-500" />
                新建 <b>{filter.trim()}</b>
              </button>
            )}
            {filtered.map((t) => {
              const isOn = attachedIds.has(t.id)
              return (
                <button
                  key={t.id}
                  onClick={async () => {
                    if (isOn) {
                      await onDetach(t)
                    } else {
                      await onAttach(t)
                    }
                  }}
                  className={clsx(
                    'w-full text-left px-3 py-2 text-sm hover:bg-stone-50 dark:hover:bg-zinc-800 flex items-center gap-2',
                    isOn && 'bg-sky-50/50 dark:bg-sky-500/5',
                  )}
                >
                  <span className={clsx('w-2 h-2 rounded-full', TAG_DOT_CLS[t.color] ?? TAG_DOT_CLS.sky)} />
                  <span className="flex-1">{t.name}</span>
                  {isOn && <span className="text-xs text-sky-600">已选</span>}
                </button>
              )
            })}
          </div>
          {attached.length > 0 && (
            <div className="p-2 border-t border-gray-100 dark:border-zinc-800 flex flex-wrap gap-1">
              {attached.map((t) => (
                <TagChip key={t.id} tag={t} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
