import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { Plus, Tag as TagIcon, Trash2 } from 'lucide-react'
import { api, type TagInfo } from '../lib/api'
import { useToast } from '../lib/toast'
import { TAG_DOT_CLS } from '../components/TagChip'
import { ConfirmDialog } from '../components/ConfirmDialog'

const COLORS = ['sky', 'rose', 'amber', 'emerald', 'violet', 'indigo', 'stone']

export function TagsPage() {
  const [tags, setTags] = useState<TagInfo[] | null>(null)
  const [newName, setNewName] = useState('')
  const [color, setColor] = useState('sky')
  const [editing, setEditing] = useState<number | null>(null)
  const [pendingDelete, setPendingDelete] = useState<TagInfo | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const toast = useToast()
  const nav = useNavigate()

  async function refresh() {
    try {
      const r = await api.listTags()
      setTags(r.items)
    } catch (e) {
      toast.push({ msg: `加载失败：${(e as Error).message}`, kind: 'danger' })
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  async function create() {
    const name = newName.trim()
    if (!name) return
    try {
      await api.createTag(name, color)
      setNewName('')
      inputRef.current?.focus()
      refresh()
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  async function rename(t: TagInfo, name: string) {
    setEditing(null)
    if (name === t.name) return
    try {
      await api.updateTag(t.id, { name })
      refresh()
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  async function recolor(t: TagInfo, c: string) {
    try {
      await api.updateTag(t.id, { color: c })
      refresh()
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  async function doDelete() {
    if (!pendingDelete) return
    const t = pendingDelete
    setPendingDelete(null)
    try {
      await api.deleteTag(t.id)
      toast.push({ msg: `已删除标签 ${t.name}`, kind: 'success' })
      refresh()
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  return (
    <div>
      <h1 className="font-serif text-3xl font-semibold">标签</h1>
      <p className="text-sm text-gray-500 dark:text-zinc-400 mt-1">
        给邮件打标签便于归类和筛选 · 一封邮件可以有多个标签
      </p>

      <div className="mt-6 rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-5">
        <div className="flex items-center gap-3">
          <input
            ref={inputRef}
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && create()}
            placeholder="新建标签名…"
            className="flex-1 px-3 py-2 rounded-lg bg-stone-50 dark:bg-zinc-800 outline-none text-sm"
          />
          <div className="flex items-center gap-1">
            {COLORS.map((c) => (
              <button
                key={c}
                onClick={() => setColor(c)}
                className={clsx(
                  'w-5 h-5 rounded-full border-2',
                  color === c ? 'border-gray-700 dark:border-zinc-100' : 'border-transparent hover:border-gray-200',
                  TAG_DOT_CLS[c],
                )}
                title={c}
              />
            ))}
          </div>
          <button
            onClick={create}
            disabled={!newName.trim()}
            className="px-4 py-2 rounded-lg bg-sky-500 hover:bg-sky-600 disabled:opacity-50 text-white text-sm font-medium flex items-center gap-1"
          >
            <Plus className="w-3.5 h-3.5" />
            新建
          </button>
        </div>
      </div>

      <div className="mt-6">
        <h2 className="text-sm font-semibold text-gray-700 dark:text-zinc-300 mb-3">
          所有标签 {tags && <span className="text-gray-400 font-normal">({tags.length})</span>}
        </h2>
        {tags === null ? (
          <div className="text-sm text-gray-400">加载中…</div>
        ) : tags.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-gray-200 dark:border-zinc-800 p-12 text-center text-sm text-gray-400">
            还没有任何标签
          </div>
        ) : (
          <div className="space-y-2">
            {tags.map((t) => (
              <div
                key={t.id}
                className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-4 flex items-center gap-4 group"
              >
                <div className="flex items-center gap-1">
                  {COLORS.map((c) => (
                    <button
                      key={c}
                      onClick={() => recolor(t, c)}
                      className={clsx(
                        'w-4 h-4 rounded-full border-2 transition',
                        t.color === c ? 'border-gray-700 dark:border-zinc-100 scale-125' : 'border-transparent opacity-30 hover:opacity-100',
                        TAG_DOT_CLS[c],
                      )}
                      title={c}
                    />
                  ))}
                </div>
                {editing === t.id ? (
                  <input
                    autoFocus
                    defaultValue={t.name}
                    onBlur={(e) => rename(t, e.target.value.trim())}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
                      if (e.key === 'Escape') setEditing(null)
                    }}
                    className="flex-1 px-2 py-1 rounded bg-stone-50 dark:bg-zinc-800 outline-none text-sm font-serif"
                  />
                ) : (
                  <button
                    onClick={() => setEditing(t.id)}
                    className="flex-1 text-left font-serif text-base hover:underline"
                  >
                    {t.name}
                  </button>
                )}
                <button
                  onClick={() => nav(`/mails?tags=${t.id}`)}
                  className="text-xs text-gray-500 hover:text-sky-600 px-2 flex items-center gap-1"
                >
                  <TagIcon className="w-3 h-3" />
                  {t.count ?? 0} 封
                </button>
                <button
                  onClick={() => setPendingDelete(t)}
                  className="opacity-0 group-hover:opacity-100 transition text-gray-400 hover:text-rose-500 px-2"
                  title="删除标签"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={pendingDelete !== null}
        count={1}
        preview={pendingDelete ? [`${pendingDelete.name}（${pendingDelete.count ?? 0} 封邮件将被解除标记）`] : []}
        onCancel={() => setPendingDelete(null)}
        onConfirm={doDelete}
        title="删除标签？"
        body="标签会被删除，关联的邮件不会受影响。"
        confirmText="删除"
      />
    </div>
  )
}
