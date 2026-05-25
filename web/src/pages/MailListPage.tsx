import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import clsx from 'clsx'
import { Download, Paperclip, Search, Trash2, X } from 'lucide-react'
import { api, type MailListItem, type TagInfo } from '../lib/api'
import { downloadMailsZip } from '../lib/download'
import { useToast } from '../lib/toast'
import { useDebounce } from '../lib/useDebounce'
import { densityRowPad, formatDate, usePrefs } from '../lib/prefs'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { TagChip } from '../components/TagChip'
import { BulkTagButton } from '../components/BulkTagButton'

type FilterState = {
  q: string
  date_from: string
  date_to: string
  has_attachment: '' | 'yes' | 'no'
  tags: string
}

const empty: FilterState = { q: '', date_from: '', date_to: '', has_attachment: '', tags: '' }

export function MailListPage() {
  const [params, setParams] = useSearchParams()
  const [filter, setFilter] = useState<FilterState>({
    q: params.get('q') ?? '',
    date_from: params.get('date_from') ?? '',
    date_to: params.get('date_to') ?? '',
    has_attachment: (params.get('has_attachment') as FilterState['has_attachment']) ?? '',
    tags: params.get('tags') ?? '',
  })
  const debouncedQ = useDebounce(filter.q, 250)

  const [items, setItems] = useState<MailListItem[] | null>(null)
  const [total, setTotal] = useState(0)
  const [allTags, setAllTags] = useState<TagInfo[]>([])
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [loading, setLoading] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<MailListItem[]>([])
  const reqSeqRef = useRef(0)
  const toast = useToast()
  const searchRef = useRef<HTMLInputElement>(null)
  const [prefs] = usePrefs()

  // load all tags once for the filter dropdown
  useEffect(() => {
    api.listTags().then((r) => setAllTags(r.items)).catch(() => {})
  }, [])

  // sync filter -> URL
  useEffect(() => {
    const next = new URLSearchParams()
    if (debouncedQ) next.set('q', debouncedQ)
    if (filter.date_from) next.set('date_from', filter.date_from)
    if (filter.date_to) next.set('date_to', filter.date_to)
    if (filter.has_attachment) next.set('has_attachment', filter.has_attachment)
    if (filter.tags) next.set('tags', filter.tags)
    setParams(next, { replace: true })
  }, [debouncedQ, filter.date_from, filter.date_to, filter.has_attachment, filter.tags, setParams])

  // fetch on filter change
  useEffect(() => {
    const seq = ++reqSeqRef.current
    setLoading(true)
    api
      .listMails({
        q: debouncedQ || undefined,
        date_from: filter.date_from || undefined,
        date_to: filter.date_to || undefined,
        has_attachment: filter.has_attachment || undefined,
        tags: filter.tags || undefined,
        page: 1,
        page_size: prefs.page_size,
      })
      .then((d) => {
        if (seq !== reqSeqRef.current) return
        setItems(d.items)
        setTotal(d.total)
      })
      .catch((e) => {
        if (seq !== reqSeqRef.current) return
        toast.push({ msg: `加载失败：${e.message}`, kind: 'danger' })
      })
      .finally(() => {
        if (seq === reqSeqRef.current) setLoading(false)
      })
  }, [debouncedQ, filter.date_from, filter.date_to, filter.has_attachment, filter.tags, prefs.page_size])

  // ⌘K / Ctrl-K focus search
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        searchRef.current?.focus()
        searchRef.current?.select()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  // selection helpers
  const allChecked = items != null && items.length > 0 && items.every((m) => selected.has(m.id))
  const someChecked = items != null && items.some((m) => selected.has(m.id))
  const selectAllRef = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (selectAllRef.current) selectAllRef.current.indeterminate = !allChecked && someChecked
  }, [allChecked, someChecked])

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

  // delete flow (with optimistic UI + undo)
  function startDelete(rows: MailListItem[]) {
    setPendingDelete(rows)
    setConfirmOpen(true)
  }

  async function doDelete() {
    setConfirmOpen(false)
    const rows = pendingDelete
    if (rows.length === 0) return
    const ids = rows.map((r) => r.id)
    // optimistic update
    setItems((prev) => (prev ? prev.filter((m) => !ids.includes(m.id)) : prev))
    setTotal((t) => Math.max(0, t - rows.length))
    setSelected(new Set())

    try {
      const r = await api.deleteMails(ids)
      toast.push({
        msg: `已删除 ${r.deleted} 封邮件`,
        kind: 'success',
        actionText: '撤销',
        onAction: async () => {
          try {
            await api.restoreMails(ids)
            // refetch to get accurate ordering
            const fresh = await api.listMails({
              q: debouncedQ || undefined,
              date_from: filter.date_from || undefined,
              date_to: filter.date_to || undefined,
              has_attachment: filter.has_attachment || undefined,
              page: 1,
              page_size: 100,
            })
            setItems(fresh.items)
            setTotal(fresh.total)
            toast.push({ msg: '已恢复', kind: 'info' })
          } catch (e) {
            toast.push({ msg: `恢复失败：${(e as Error).message}`, kind: 'danger' })
          }
        },
      })
    } catch (e) {
      toast.push({ msg: `删除失败：${(e as Error).message}`, kind: 'danger' })
      // rollback
      const fresh = await api.listMails({
        q: debouncedQ || undefined,
        date_from: filter.date_from || undefined,
        date_to: filter.date_to || undefined,
        has_attachment: filter.has_attachment || undefined,
        page: 1,
        page_size: 100,
      })
      setItems(fresh.items)
      setTotal(fresh.total)
    }
  }

  const selectedRows = items ? items.filter((m) => selected.has(m.id)) : []
  const [exporting, setExporting] = useState(false)

  async function bulkApplyTag(tag: TagInfo) {
    const ids = [...selected]
    if (ids.length === 0) return
    let added = 0
    let failed = 0
    await Promise.all(
      ids.map(async (id) => {
        try {
          await api.attachTag(id, tag.id)
          added++
        } catch {
          failed++
        }
      }),
    )
    // optimistic UI: append the tag to each selected row's tags
    setItems((prev) =>
      prev
        ? prev.map((m) =>
            ids.includes(m.id) && !(m.tags ?? []).some((t) => t.id === tag.id)
              ? { ...m, tags: [...(m.tags ?? []), tag] }
              : m,
          )
        : prev,
    )
    if (failed === 0) {
      toast.push({ msg: `已为 ${added} 封邮件加上标签 "${tag.name}"`, kind: 'success' })
    } else {
      toast.push({
        msg: `${added} 封成功，${failed} 封失败`,
        kind: failed === ids.length ? 'danger' : 'info',
      })
    }
  }

  async function doExport() {
    if (selected.size === 0) return
    setExporting(true)
    try {
      const r = await downloadMailsZip([...selected])
      toast.push({ msg: `已下载 ${r.filename}（${(r.bytes / 1024).toFixed(1)} KB）`, kind: 'success' })
    } catch (e) {
      toast.push({ msg: `导出失败：${(e as Error).message}`, kind: 'danger' })
    } finally {
      setExporting(false)
    }
  }

  // ----- render -----
  return (
    <div>
      <div className="flex items-end justify-between">
        <div>
          <h1 className="font-serif text-3xl font-semibold">邮件库</h1>
          <p className="text-sm text-gray-500 dark:text-zinc-400 mt-1">
            <b className="text-gray-900 dark:text-zinc-100">{total}</b> 封 · 已选{' '}
            <b className="text-sky-600 dark:text-sky-400">{selected.size}</b>
          </p>
        </div>
      </div>

      {/* search */}
      <div className="mt-6 rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 px-5 py-3 flex items-center gap-3">
        <Search className="w-4 h-4 text-gray-400" />
        <input
          ref={searchRef}
          className="flex-1 bg-transparent outline-none text-sm placeholder:text-gray-400"
          placeholder="搜索主题、发件人、正文… (⌘K)"
          value={filter.q}
          onChange={(e) => setFilter((f) => ({ ...f, q: e.target.value }))}
        />
        {filter.q && (
          <button
            className="text-gray-400 hover:text-gray-700 dark:hover:text-zinc-200"
            onClick={() => setFilter((f) => ({ ...f, q: '' }))}
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
        <span className="text-xs text-gray-400">⌘K</span>
      </div>

      {/* filters */}
      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
        <FilterChip label="日期 ≥" value={filter.date_from}>
          <input
            type="date"
            className="bg-transparent outline-none text-xs ml-1.5"
            value={filter.date_from}
            onChange={(e) => setFilter((f) => ({ ...f, date_from: e.target.value }))}
          />
        </FilterChip>
        <FilterChip label="日期 ≤" value={filter.date_to}>
          <input
            type="date"
            className="bg-transparent outline-none text-xs ml-1.5"
            value={filter.date_to}
            onChange={(e) => setFilter((f) => ({ ...f, date_to: e.target.value }))}
          />
        </FilterChip>
        <button
          onClick={() => setFilter((f) => ({ ...f, has_attachment: f.has_attachment === 'yes' ? '' : 'yes' }))}
          className={clsx(
            'px-3 py-1.5 rounded-full border transition flex items-center gap-1',
            filter.has_attachment === 'yes'
              ? 'bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 border-sky-100 dark:border-sky-500/20'
              : 'bg-white dark:bg-zinc-900 border-gray-200 dark:border-zinc-700 hover:border-sky-300',
          )}
        >
          <Paperclip className="w-3 h-3" /> 有附件
        </button>
        <button
          onClick={() => setFilter((f) => ({ ...f, has_attachment: f.has_attachment === 'no' ? '' : 'no' }))}
          className={clsx(
            'px-3 py-1.5 rounded-full border transition',
            filter.has_attachment === 'no'
              ? 'bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 border-sky-100 dark:border-sky-500/20'
              : 'bg-white dark:bg-zinc-900 border-gray-200 dark:border-zinc-700 hover:border-sky-300',
          )}
        >
          无附件
        </button>
        {/* tag filter chips */}
        {allTags.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 ml-1">
            <span className="text-gray-400 text-[11px]">标签:</span>
            {allTags.map((t) => {
              const selectedTags = filter.tags ? filter.tags.split(',') : []
              const isOn = selectedTags.includes(String(t.id))
              return (
                <button
                  key={t.id}
                  onClick={() => {
                    const next = isOn
                      ? selectedTags.filter((x) => x !== String(t.id))
                      : [...selectedTags, String(t.id)]
                    setFilter((f) => ({ ...f, tags: next.join(',') }))
                  }}
                  className={clsx('transition', isOn ? '' : 'opacity-60 hover:opacity-100')}
                >
                  <TagChip tag={t} />
                </button>
              )
            })}
          </div>
        )}
        {(filter.q || filter.date_from || filter.date_to || filter.has_attachment || filter.tags) && (
          <button onClick={() => setFilter(empty)} className="text-gray-500 hover:text-gray-900 dark:hover:text-zinc-100 ml-1">
            清空筛选
          </button>
        )}
        <span className="ml-auto text-gray-500">{loading ? '加载中…' : `${items?.length ?? 0} 条结果`}</span>
      </div>

      {/* select-all toolbar */}
      <div className="mt-4 rounded-xl bg-stone-100/70 dark:bg-zinc-800/40 border border-gray-100 dark:border-zinc-800 px-4 py-2.5 flex items-center gap-3 text-sm">
        <label className="flex items-center gap-2 cursor-pointer select-none">
          <input
            ref={selectAllRef}
            type="checkbox"
            className="accent-sky-500 w-4 h-4"
            checked={allChecked}
            onChange={(e) => toggleAll(e.target.checked)}
          />
          <span className="text-gray-700 dark:text-zinc-300">全选当前页</span>
        </label>
        <span className="text-gray-300 dark:text-zinc-700">·</span>
        <span className="text-xs text-gray-500 dark:text-zinc-500">
          {selected.size === 0 ? '未选择任何邮件' : `已选 ${selected.size} 封`}
        </span>
      </div>

      {/* list */}
      {items === null ? (
        <div className="mt-8 text-gray-400 text-sm">加载中…</div>
      ) : items.length === 0 ? (
        <EmptyResult filter={filter} />
      ) : (
        <div className="mt-3 space-y-2.5">
          {items.map((m) => {
            const isSel = selected.has(m.id)
            return (
              <div
                key={m.id}
                className={clsx(
                  'group rounded-2xl bg-white dark:bg-zinc-900 shadow-sm hover:shadow-md transition border flex items-center gap-4',
                  densityRowPad(prefs.density),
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
                  onClick={(e) => e.stopPropagation()}
                />
                <Link to={`/mails/${m.id}`} className="min-w-0 flex-1 flex items-center gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="font-serif text-base truncate">{m.subject || '(无主题)'}</div>
                    <div className="text-xs text-gray-500 dark:text-zinc-400 mt-1 truncate">
                      {m.from_name || m.from_addr}
                      {m.from_name && <span className="text-gray-400"> &lt;{m.from_addr}&gt;</span>}
                      {m.from_org && <span className="text-sky-600 dark:text-sky-400"> · {m.from_org}</span>}
                      {m.date_utc && ` · ${formatDate(m.date_utc, prefs)}`}
                    </div>
                  </div>
                  {m.tags && m.tags.length > 0 && (
                    <div className="flex items-center gap-1 shrink-0">
                      {m.tags.slice(0, 3).map((t) => (
                        <TagChip key={t.id} tag={t} />
                      ))}
                      {m.tags.length > 3 && <span className="text-[11px] text-gray-400">+{m.tags.length - 3}</span>}
                    </div>
                  )}
                  {m.attachment_count > 0 && (
                    <span className="text-xs px-2.5 py-1 rounded-full bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 flex items-center gap-1 shrink-0">
                      <Paperclip className="w-3 h-3" />
                      {m.attachment_count}
                    </span>
                  )}
                  <span className="text-xs text-gray-500 tabular-nums w-16 text-right shrink-0">
                    {formatSize(m.size_bytes)}
                  </span>
                </Link>
                <button
                  className="opacity-0 group-hover:opacity-100 transition text-gray-400 hover:text-rose-500 px-2"
                  title="删除"
                  onClick={() => startDelete([m])}
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            )
          })}
        </div>
      )}

      {/* floating action bar */}
      {selected.size > 0 && (
        <div className="sticky bottom-6 mt-6 z-20">
          <div className="mx-auto max-w-3xl bg-white dark:bg-zinc-900 shadow-xl border border-gray-200 dark:border-zinc-800 rounded-full pl-5 pr-2 py-2 flex items-center gap-3 text-sm">
            <b>{selected.size} 封已选</b>
            <span className="text-gray-300 dark:text-zinc-700">·</span>
            <button className="text-gray-500 hover:text-gray-900 dark:hover:text-zinc-100" onClick={() => setSelected(new Set())}>
              取消选择
            </button>
            <span className="ml-auto" />
            <BulkTagButton count={selected.size} onApply={bulkApplyTag} />
            <button
              onClick={doExport}
              disabled={exporting}
              className="px-4 py-1.5 rounded-full bg-sky-500 hover:bg-sky-600 disabled:opacity-60 text-white text-xs font-medium flex items-center gap-1"
            >
              <Download className="w-3.5 h-3.5" />
              {exporting ? '导出中…' : '导出 ZIP'}
            </button>
            <button
              onClick={() => startDelete(selectedRows)}
              className="px-4 py-1.5 rounded-full bg-rose-50 text-rose-600 hover:bg-rose-100 dark:bg-rose-500/10 dark:text-rose-400 dark:hover:bg-rose-500/20 text-xs font-medium flex items-center gap-1"
            >
              <Trash2 className="w-3.5 h-3.5" />
              删除所选
            </button>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirmOpen}
        count={pendingDelete.length}
        preview={pendingDelete.map((m) => `${m.subject || '(无主题)'} — ${m.from_name || m.from_addr}`)}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={doDelete}
      />
    </div>
  )
}

function FilterChip({ label, value, children }: { label: string; value: string; children: React.ReactNode }) {
  return (
    <span
      className={clsx(
        'px-3 py-1.5 rounded-full border text-xs flex items-center',
        value
          ? 'bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 border-sky-100 dark:border-sky-500/20'
          : 'bg-white dark:bg-zinc-900 border-gray-200 dark:border-zinc-700',
      )}
    >
      {label}
      {children}
    </span>
  )
}

function EmptyResult({ filter }: { filter: FilterState }) {
  const filtering = !!(filter.q || filter.date_from || filter.date_to || filter.has_attachment)
  return (
    <div className="mt-8 rounded-2xl border border-dashed border-gray-200 dark:border-zinc-800 p-16 text-center">
      <div className="text-gray-400 text-sm">{filtering ? '没有匹配的邮件' : '邮件库是空的'}</div>
      {!filtering && (
        <Link to="/upload" className="inline-block mt-4 px-4 py-1.5 rounded-full bg-sky-500 hover:bg-sky-600 text-white text-xs">
          去上传
        </Link>
      )}
    </div>
  )
}

function formatSize(b: number) {
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(1)} MB`
}
