import { useEffect, useRef, useState } from 'react'
import clsx from 'clsx'
import { Paperclip, RotateCcw, Trash2 } from 'lucide-react'
import { api, type MailListItem } from '../lib/api'
import { useToast } from '../lib/toast'
import { ConfirmDialog } from '../components/ConfirmDialog'

export function TrashPage() {
  const [items, setItems] = useState<MailListItem[] | null>(null)
  const [total, setTotal] = useState(0)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [confirmEmpty, setConfirmEmpty] = useState(false)
  const [confirmPurge, setConfirmPurge] = useState(false)
  const [pendingPurge, setPendingPurge] = useState<MailListItem[]>([])
  const reqRef = useRef(0)
  const toast = useToast()

  async function refresh() {
    const seq = ++reqRef.current
    try {
      const d = await api.listTrash({ page: 1, page_size: 200 })
      if (seq !== reqRef.current) return
      setItems(d.items)
      setTotal(d.total)
    } catch (e) {
      toast.push({ msg: `加载失败：${(e as Error).message}`, kind: 'danger' })
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  function toggleAll(check: boolean) {
    if (!items) return
    const next = new Set(selected)
    items.forEach((m) => (check ? next.add(m.id) : next.delete(m.id)))
    setSelected(next)
  }

  function toggleOne(id: string) {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setSelected(next)
  }

  const allChecked = items != null && items.length > 0 && items.every((m) => selected.has(m.id))
  const someChecked = items != null && items.some((m) => selected.has(m.id))
  const selectAllRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (selectAllRef.current) selectAllRef.current.indeterminate = !allChecked && someChecked
  }, [allChecked, someChecked])

  async function doRestore(rows: MailListItem[]) {
    const ids = rows.map((r) => r.id)
    try {
      const r = await api.restoreMails(ids)
      toast.push({ msg: `已恢复 ${r.restored} 封到邮件库`, kind: 'success' })
      setSelected(new Set())
      refresh()
    } catch (e) {
      toast.push({ msg: `恢复失败：${(e as Error).message}`, kind: 'danger' })
    }
  }

  function startPurge(rows: MailListItem[]) {
    setPendingPurge(rows)
    setConfirmPurge(true)
  }

  async function doPurge() {
    setConfirmPurge(false)
    const rows = pendingPurge
    const ids = rows.map((r) => r.id)
    try {
      const r = await api.purgeMails(ids)
      toast.push({ msg: `已彻底删除 ${r.purged} 封`, kind: 'success' })
      setSelected(new Set())
      refresh()
    } catch (e) {
      toast.push({ msg: `删除失败：${(e as Error).message}`, kind: 'danger' })
    }
  }

  async function doEmpty() {
    setConfirmEmpty(false)
    try {
      const r = await api.emptyTrash()
      toast.push({ msg: `已清空回收站（${r.purged} 封）`, kind: 'success' })
      setSelected(new Set())
      refresh()
    } catch (e) {
      toast.push({ msg: `清空失败：${(e as Error).message}`, kind: 'danger' })
    }
  }

  const selectedRows = items ? items.filter((m) => selected.has(m.id)) : []

  return (
    <div>
      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-serif text-3xl font-semibold">回收站</h1>
          <p className="text-sm text-gray-500 dark:text-zinc-400 mt-1">
            <b className="text-gray-900 dark:text-zinc-100">{total}</b> 封 · 删除超过 30 天将自动彻底清除
          </p>
        </div>
        {total > 0 && (
          <button
            onClick={() => setConfirmEmpty(true)}
            className="px-4 py-1.5 rounded-full border border-rose-200 dark:border-rose-500/30 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/10 text-xs font-medium"
          >
            清空回收站
          </button>
        )}
      </div>

      {/* select-all toolbar */}
      {items && items.length > 0 && (
        <div className="mt-6 rounded-xl bg-stone-100/70 dark:bg-zinc-800/40 border border-gray-100 dark:border-zinc-800 px-4 py-2.5 flex items-center gap-3 text-sm">
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              ref={selectAllRef}
              type="checkbox"
              className="accent-sky-500 w-4 h-4"
              checked={allChecked}
              onChange={(e) => toggleAll(e.target.checked)}
            />
            <span className="text-gray-700 dark:text-zinc-300">全选</span>
          </label>
          <span className="text-gray-300 dark:text-zinc-700">·</span>
          <span className="text-xs text-gray-500 dark:text-zinc-500">
            {selected.size === 0 ? '未选择' : `已选 ${selected.size} 封`}
          </span>
        </div>
      )}

      {items === null ? (
        <div className="mt-8 text-gray-400 text-sm">加载中…</div>
      ) : items.length === 0 ? (
        <div className="mt-8 rounded-2xl border border-dashed border-gray-200 dark:border-zinc-800 p-16 text-center text-gray-400 text-sm">
          回收站是空的
        </div>
      ) : (
        <div className="mt-3 space-y-2.5">
          {items.map((m) => {
            const isSel = selected.has(m.id)
            return (
              <div
                key={m.id}
                className={clsx(
                  'group rounded-2xl bg-white dark:bg-zinc-900 shadow-sm hover:shadow-md transition border p-4 flex items-center gap-4',
                  isSel
                    ? 'border-sky-300 dark:border-sky-500/40 ring-1 ring-sky-100 dark:ring-sky-500/10'
                    : 'border-gray-100 dark:border-zinc-800',
                )}
              >
                <input
                  type="checkbox"
                  className="accent-sky-500 w-4 h-4"
                  checked={isSel}
                  onChange={() => toggleOne(m.id)}
                />
                <div className="min-w-0 flex-1">
                  <div className="font-serif text-base truncate text-gray-700 dark:text-zinc-300">
                    {m.subject || '(无主题)'}
                  </div>
                  <div className="text-xs text-gray-500 dark:text-zinc-400 mt-1 truncate">
                    {m.from_name || m.from_addr}
                    {m.deleted_at && ` · 删除于 ${formatDate(m.deleted_at)}`}
                  </div>
                </div>
                {m.attachment_count > 0 && (
                  <span className="text-xs px-2.5 py-1 rounded-full bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 flex items-center gap-1 shrink-0">
                    <Paperclip className="w-3 h-3" />
                    {m.attachment_count}
                  </span>
                )}
                <span className="text-xs text-gray-500 tabular-nums w-16 text-right shrink-0">
                  {formatSize(m.size_bytes)}
                </span>
                <div className="opacity-0 group-hover:opacity-100 transition flex items-center gap-1">
                  <button
                    onClick={() => doRestore([m])}
                    className="text-gray-400 hover:text-sky-600 px-2"
                    title="恢复到邮件库"
                  >
                    <RotateCcw className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => startPurge([m])}
                    className="text-gray-400 hover:text-rose-500 px-2"
                    title="彻底删除"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {selected.size > 0 && (
        <div className="sticky bottom-6 mt-6 z-20">
          <div className="mx-auto max-w-2xl bg-white dark:bg-zinc-900 shadow-xl border border-gray-200 dark:border-zinc-800 rounded-full pl-5 pr-2 py-2 flex items-center gap-3 text-sm">
            <b>{selected.size} 封已选</b>
            <span className="text-gray-300 dark:text-zinc-700">·</span>
            <button
              className="text-gray-500 hover:text-gray-900 dark:hover:text-zinc-100"
              onClick={() => setSelected(new Set())}
            >
              取消选择
            </button>
            <span className="ml-auto" />
            <button
              onClick={() => doRestore(selectedRows)}
              className="px-4 py-1.5 rounded-full bg-sky-50 text-sky-700 hover:bg-sky-100 dark:bg-sky-500/10 dark:text-sky-300 dark:hover:bg-sky-500/20 text-xs font-medium flex items-center gap-1"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              恢复
            </button>
            <button
              onClick={() => startPurge(selectedRows)}
              className="px-4 py-1.5 rounded-full bg-rose-50 text-rose-600 hover:bg-rose-100 dark:bg-rose-500/10 dark:text-rose-400 dark:hover:bg-rose-500/20 text-xs font-medium flex items-center gap-1"
            >
              <Trash2 className="w-3.5 h-3.5" />
              彻底删除
            </button>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmEmpty}
        count={total}
        preview={[]}
        onCancel={() => setConfirmEmpty(false)}
        onConfirm={doEmpty}
        title="清空回收站？"
        body={`将彻底删除 ${total} 封邮件及其磁盘文件，此操作无法撤销。`}
        confirmText="清空"
      />
      <ConfirmDialog
        open={confirmPurge}
        count={pendingPurge.length}
        preview={pendingPurge.map((m) => `${m.subject || '(无主题)'} — ${m.from_name || m.from_addr}`)}
        onCancel={() => setConfirmPurge(false)}
        onConfirm={doPurge}
        title="彻底删除？"
        body={`将彻底删除 ${pendingPurge.length} 封邮件及其磁盘文件，此操作无法撤销。`}
        confirmText="彻底删除"
      />
    </div>
  )
}

function formatDate(iso: string) {
  const d = new Date(iso)
  if (isNaN(d.getTime())) return iso
  return d.toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
function formatSize(b: number) {
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(1)} MB`
}
