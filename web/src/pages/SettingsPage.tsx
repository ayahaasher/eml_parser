import { useEffect, useRef, useState } from 'react'
import clsx from 'clsx'
import {
  AlertTriangle,
  Database,
  Download,
  Plus,
  RefreshCw,
  Settings as SettingsIcon,
  Sliders,
  Globe,
  Trash2,
  Upload,
  X,
  Info,
} from 'lucide-react'
import { api, type RuntimeSettings, type Stats } from '../lib/api'
import { useTheme } from '../lib/theme'
import { useToast } from '../lib/toast'
import { usePrefs, type DateFormat, type Density, type PageSize, type Tz, formatDate } from '../lib/prefs'
import { ConfirmDialog } from '../components/ConfirmDialog'

const RETENTION_PRESETS: { value: number; label: string }[] = [
  { value: 7, label: '7 天' },
  { value: 14, label: '14 天' },
  { value: 30, label: '30 天' },
  { value: 90, label: '90 天' },
  { value: 0, label: '永久' },
]

export function SettingsPage() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [rt, setRt] = useState<RuntimeSettings | null>(null)
  const [resetText, setResetText] = useState('')
  const [resetting, setResetting] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [newDomain, setNewDomain] = useState('')
  const [reindexing, setReindexing] = useState(false)
  const [backingUp, setBackingUp] = useState(false)
  // restore state
  const [restoreFile, setRestoreFile] = useState<File | null>(null)
  const [restoreMode, setRestoreMode] = useState<'replace' | 'merge'>('replace')
  const [restoreKeepBackup, setRestoreKeepBackup] = useState(true)
  const [restoring, setRestoring] = useState(false)
  const [restoreConfirm, setRestoreConfirm] = useState(false)
  const restoreInputRef = useRef<HTMLInputElement | null>(null)
  const { theme, toggle } = useTheme()
  const [prefs, setPrefs] = usePrefs()
  const toast = useToast()

  async function refresh() {
    try {
      const [s, r] = await Promise.all([api.getStats(), api.getSettings()])
      setStats(s)
      setRt(r)
    } catch (e) {
      toast.push({ msg: `加载失败：${(e as Error).message}`, kind: 'danger' })
    }
  }
  useEffect(() => {
    refresh()
  }, [])

  async function setRetention(days: number) {
    try {
      const r = await api.updateSettings({ trash_retention_days: days })
      setRt(r)
      toast.push({
        msg: days === 0 ? '已设置为永久保留' : `回收站保留 ${days} 天`,
        kind: 'success',
      })
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  async function addDomain() {
    if (!rt) return
    const d = newDomain.trim()
    if (!d) return
    const next = [...new Set([...rt.trusted_image_domains, d])]
    try {
      const r = await api.updateSettings({ trusted_image_domains: next })
      setRt(r)
      setNewDomain('')
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  async function removeDomain(d: string) {
    if (!rt) return
    const next = rt.trusted_image_domains.filter((x) => x !== d)
    try {
      const r = await api.updateSettings({ trusted_image_domains: next })
      setRt(r)
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  async function rebuild() {
    setReindexing(true)
    try {
      const r = await api.rebuildIndex()
      toast.push({ msg: `已重建索引：${r.reindexed} 封`, kind: 'success' })
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    } finally {
      setReindexing(false)
    }
  }

  async function backup() {
    setBackingUp(true)
    try {
      const res = await fetch('/api/admin/backup', { method: 'POST' })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const cd = res.headers.get('content-disposition') ?? ''
      const m = /filename="([^"]+)"/.exec(cd)
      const fname = m ? m[1] : `eml-parser-backup-${new Date().toISOString().slice(0, 10)}.tar.gz`
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = fname
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      toast.push({ msg: `已备份 ${fname}（${(blob.size / 1024 / 1024).toFixed(1)} MB）`, kind: 'success' })
    } catch (e) {
      toast.push({ msg: `备份失败：${(e as Error).message}`, kind: 'danger' })
    } finally {
      setBackingUp(false)
    }
  }

  async function doRestore() {
    if (!restoreFile) return
    setRestoreConfirm(false)
    setRestoring(true)
    try {
      const r = await api.restoreBackup(restoreFile, restoreMode, restoreKeepBackup)
      if (r.mode === 'replace') {
        toast.push({
          msg: `已恢复：${r.mails_after} 封邮件 / ${r.attachments_after} 个附件`,
          kind: 'success',
        })
        if (Object.keys(r.backup_paths ?? {}).length) {
          toast.push({
            msg: `旧数据已备份到 .bak-* 文件 · 确认无误后可手动删除`,
            kind: 'info',
          })
        }
      } else {
        toast.push({
          msg: `已合并：新增 ${r.added_mails} 封 · 跳过 ${r.skipped_mails} 重复 · 新增 ${r.added_tags} 标签`,
          kind: 'success',
        })
      }
      setRestoreFile(null)
      if (restoreInputRef.current) restoreInputRef.current.value = ''
      refresh()
    } catch (e) {
      toast.push({ msg: `恢复失败：${(e as Error).message}`, kind: 'danger' })
    } finally {
      setRestoring(false)
    }
  }

  async function doReset() {
    setConfirmOpen(false)
    setResetting(true)
    try {
      await api.resetAll()
      toast.push({ msg: '所有数据已清除', kind: 'success' })
      setResetText('')
      refresh()
    } catch (e) {
      toast.push({ msg: `失败：${(e as Error).message}`, kind: 'danger' })
    } finally {
      setResetting(false)
    }
  }

  return (
    <div>
      <h1 className="font-serif text-3xl font-semibold flex items-center gap-3">
        <SettingsIcon className="w-7 h-7" />
        设置
      </h1>
      <p className="text-sm text-gray-500 dark:text-zinc-400 mt-1">本机配置 · 偏好 · 维护</p>

      {/* ===== 数据统计 ===== */}
      <Section icon={<Info className="w-3.5 h-3.5" />} title="数据统计" right={
        <button onClick={refresh} className="text-xs text-gray-500 hover:text-sky-600 flex items-center gap-1">
          <RefreshCw className="w-3 h-3" /> 刷新
        </button>
      }>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Stat label="邮件总数" value={stats?.mail_count} />
          <Stat label="附件总数" value={stats?.attachment_count} />
          <Stat label="标签数量" value={stats?.tag_count} />
          <Stat label="回收站" value={stats?.trash_count} accent={!!stats?.trash_count} />
          <Stat label="解析任务" value={stats?.ingest_job_count} />
          <Stat label="原始邮件" value={stats ? formatSize(stats.raw_bytes_sum) : undefined} />
          <Stat label="磁盘占用" value={stats ? formatSize(stats.disk_used_bytes) : undefined} />
          <Stat
            label="保留天数"
            value={stats ? (stats.trash_retention_days === 0 ? '永久' : `${stats.trash_retention_days} 天`) : undefined}
          />
        </div>
      </Section>

      {/* ===== 回收站保留 ===== */}
      <Section icon={<Trash2 className="w-3.5 h-3.5" />} title="回收站保留">
        <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-5">
          <p className="text-xs text-gray-500 dark:text-zinc-400 mb-3">
            被删除的邮件会保留这么久后自动彻底清除。"永久" = 不自动清。
          </p>
          <div className="flex flex-wrap gap-2">
            {RETENTION_PRESETS.map((p) => {
              const on = rt?.trash_retention_days === p.value
              return (
                <button
                  key={p.value}
                  onClick={() => setRetention(p.value)}
                  className={clsx(
                    'px-4 py-1.5 rounded-full text-xs font-medium border transition',
                    on
                      ? 'bg-sky-500 text-white border-sky-500'
                      : 'bg-white dark:bg-zinc-900 border-gray-200 dark:border-zinc-700 hover:border-sky-300',
                  )}
                >
                  {p.label}
                </button>
              )
            })}
          </div>
        </div>
      </Section>

      {/* ===== 远程图片信任域 ===== */}
      <Section icon={<Globe className="w-3.5 h-3.5" />} title="远程图片信任域">
        <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-5">
          <p className="text-xs text-gray-500 dark:text-zinc-400 mb-3">
            来自这些域的图片会自动加载，无需点"显示远程图片"。子域自动匹配（添加 <code className="font-mono">mailchimp.com</code> 即可放行 <code className="font-mono">cdn.mailchimp.com</code>）。
          </p>
          <div className="flex items-center gap-2">
            <input
              value={newDomain}
              onChange={(e) => setNewDomain(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && addDomain()}
              placeholder="如 mailchimp.com"
              className="flex-1 px-3 py-1.5 rounded-lg bg-stone-50 dark:bg-zinc-800 outline-none text-sm font-mono"
            />
            <button
              onClick={addDomain}
              disabled={!newDomain.trim()}
              className="px-4 py-1.5 rounded-lg bg-sky-500 hover:bg-sky-600 disabled:opacity-50 text-white text-sm font-medium flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              添加
            </button>
          </div>
          {rt && rt.trusted_image_domains.length > 0 ? (
            <div className="mt-4 flex flex-wrap gap-2">
              {rt.trusted_image_domains.map((d) => (
                <span
                  key={d}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-stone-100 dark:bg-zinc-800 text-sm font-mono text-gray-700 dark:text-zinc-300"
                >
                  {d}
                  <button onClick={() => removeDomain(d)} className="opacity-50 hover:opacity-100" title="移除">
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-4 text-xs text-gray-400">还未添加任何信任域</p>
          )}
        </div>
      </Section>

      {/* ===== 显示偏好（localStorage 本地）===== */}
      <Section icon={<Sliders className="w-3.5 h-3.5" />} title="显示偏好">
        <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 divide-y divide-gray-100 dark:divide-zinc-800">
          <Row label="主题" hint="浅色 / 深色">
            <button
              onClick={toggle}
              className="px-4 py-1.5 rounded-full border border-gray-200 dark:border-zinc-700 text-xs hover:bg-gray-100 dark:hover:bg-zinc-800"
            >
              {theme === 'dark' ? '☀ 切到浅色' : '🌙 切到深色'}
            </button>
          </Row>
          <Row label="列表密度" hint="影响邮件库每行高度">
            <Segmented<Density>
              value={prefs.density}
              onChange={(v) => setPrefs({ density: v })}
              options={[
                { value: 'compact', label: '紧凑' },
                { value: 'standard', label: '标准' },
                { value: 'comfortable', label: '宽松' },
              ]}
            />
          </Row>
          <Row label="每页条数" hint="列表分页大小">
            <Segmented<PageSize>
              value={prefs.page_size}
              onChange={(v) => setPrefs({ page_size: v })}
              options={[
                { value: 25, label: '25' },
                { value: 50, label: '50' },
                { value: 100, label: '100' },
              ]}
            />
          </Row>
          <Row label="时区" hint="日期渲染时区">
            <Segmented<Tz>
              value={prefs.tz}
              onChange={(v) => setPrefs({ tz: v })}
              options={[
                { value: 'local', label: '本地' },
                { value: 'utc', label: 'UTC' },
              ]}
            />
          </Row>
          <Row label="日期格式" hint={`示例：${formatDate(new Date().toISOString(), prefs)}`}>
            <Segmented<DateFormat>
              value={prefs.date_format}
              onChange={(v) => setPrefs({ date_format: v })}
              options={[
                { value: 'iso', label: 'ISO' },
                { value: 'cn', label: '中文' },
                { value: 'relative', label: '相对' },
              ]}
            />
          </Row>
        </div>
      </Section>

      {/* ===== 维护 ===== */}
      <Section icon={<Database className="w-3.5 h-3.5" />} title="维护">
        <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 divide-y divide-gray-100 dark:divide-zinc-800">
          <Row label="重建全文索引" hint="搜索结果不准时使用 · 不会丢数据">
            <button
              onClick={rebuild}
              disabled={reindexing}
              className="px-4 py-1.5 rounded-full border border-gray-200 dark:border-zinc-700 text-xs hover:bg-gray-100 dark:hover:bg-zinc-800 disabled:opacity-50 flex items-center gap-1"
            >
              <RefreshCw className={clsx('w-3.5 h-3.5', reindexing && 'animate-spin')} />
              {reindexing ? '正在重建…' : '立即重建'}
            </button>
          </Row>
          <Row label="备份所有数据" hint="导出 .tar.gz（含 SQLite + storage 目录）">
            <button
              onClick={backup}
              disabled={backingUp}
              className="px-4 py-1.5 rounded-full bg-sky-500 hover:bg-sky-600 disabled:opacity-50 text-white text-xs flex items-center gap-1"
            >
              <Download className="w-3.5 h-3.5" />
              {backingUp ? '打包中…' : '下载备份'}
            </button>
          </Row>
        </div>
      </Section>

      {/* ===== 数据迁移 / 还原 ===== */}
      <Section icon={<Upload className="w-3.5 h-3.5" />} title="数据迁移 / 还原">
        <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-5">
          <p className="text-xs text-gray-500 dark:text-zinc-400 mb-4">
            上传之前从「下载备份」生成的 <code className="font-mono">.tar.gz</code> 文件，把数据恢复到本机。
            换电脑、重装系统时使用。
          </p>

          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              const f = e.dataTransfer.files?.[0]
              if (f) setRestoreFile(f)
            }}
            onClick={() => restoreInputRef.current?.click()}
            className={clsx(
              'rounded-xl border-2 border-dashed p-6 text-center cursor-pointer transition',
              restoreFile
                ? 'border-sky-300 bg-sky-50/50 dark:bg-sky-500/5 dark:border-sky-500/30'
                : 'border-gray-200 dark:border-zinc-700 hover:border-sky-300 hover:bg-stone-50 dark:hover:bg-zinc-800/50',
            )}
          >
            <Upload className="w-6 h-6 mx-auto text-gray-400" />
            {restoreFile ? (
              <div className="mt-2 text-sm">
                <div className="font-medium">{restoreFile.name}</div>
                <div className="text-xs text-gray-500 mt-0.5">{formatSize(restoreFile.size)}</div>
              </div>
            ) : (
              <div className="mt-2 text-sm text-gray-500">拖拽 .tar.gz 备份文件到此 · 或点击选择</div>
            )}
            <input
              ref={restoreInputRef}
              type="file"
              accept=".tar.gz,.tgz,application/gzip"
              className="hidden"
              onChange={(e) => setRestoreFile(e.target.files?.[0] ?? null)}
            />
          </div>

          <div className="mt-4 grid gap-3">
            <div>
              <div className="text-xs text-gray-500 mb-1.5">恢复模式</div>
              <div className="space-y-1.5">
                <label className="flex items-start gap-2.5 p-3 rounded-lg border border-gray-100 dark:border-zinc-800 cursor-pointer hover:bg-stone-50 dark:hover:bg-zinc-800/50">
                  <input
                    type="radio"
                    name="restore-mode"
                    value="replace"
                    checked={restoreMode === 'replace'}
                    onChange={() => setRestoreMode('replace')}
                    className="mt-0.5 accent-sky-500"
                  />
                  <div className="flex-1">
                    <div className="text-sm font-medium">替换 — 用备份覆盖本机所有数据</div>
                    <div className="text-xs text-gray-500 mt-0.5">
                      换电脑场景。<b className="text-rose-600">本机现有的邮件、附件、标签会被清除。</b>
                    </div>
                  </div>
                </label>
                <label className="flex items-start gap-2.5 p-3 rounded-lg border border-gray-100 dark:border-zinc-800 cursor-pointer hover:bg-stone-50 dark:hover:bg-zinc-800/50">
                  <input
                    type="radio"
                    name="restore-mode"
                    value="merge"
                    checked={restoreMode === 'merge'}
                    onChange={() => setRestoreMode('merge')}
                    className="mt-0.5 accent-sky-500"
                  />
                  <div className="flex-1">
                    <div className="text-sm font-medium">合并 — 把备份增量并入本机</div>
                    <div className="text-xs text-gray-500 mt-0.5">
                      跨设备同步场景。按 Message-ID 自动去重，同名标签复用。本机现有数据不会丢失。
                    </div>
                  </div>
                </label>
              </div>
            </div>

            {restoreMode === 'replace' && (
              <label className="flex items-center gap-2 p-3 rounded-lg bg-stone-50 dark:bg-zinc-800/50 cursor-pointer">
                <input
                  type="checkbox"
                  checked={restoreKeepBackup}
                  onChange={(e) => setRestoreKeepBackup(e.target.checked)}
                  className="accent-sky-500"
                />
                <div className="flex-1 text-sm">
                  覆盖前保留旧数据为 <code className="font-mono text-xs">.bak-*</code> 文件
                  <div className="text-xs text-gray-500 mt-0.5">
                    成功后可手动删除；万一恢复有问题，可以从 .bak-* 文件回滚。
                  </div>
                </div>
              </label>
            )}

            <button
              onClick={() => setRestoreConfirm(true)}
              disabled={!restoreFile || restoring}
              className={clsx(
                'mt-1 px-4 py-2 rounded-full text-white text-xs font-medium flex items-center justify-center gap-1.5',
                restoreMode === 'replace'
                  ? 'bg-rose-500 hover:bg-rose-600'
                  : 'bg-sky-500 hover:bg-sky-600',
                'disabled:opacity-50 disabled:cursor-not-allowed',
              )}
            >
              <Upload className="w-3.5 h-3.5" />
              {restoring ? '恢复中…' : restoreMode === 'replace' ? '替换并恢复' : '合并并恢复'}
            </button>
          </div>
        </div>
      </Section>

      {/* ===== 关于 ===== */}
      <Section icon={<Info className="w-3.5 h-3.5" />} title="关于">
        <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-5 text-xs text-gray-600 dark:text-zinc-300 space-y-1.5">
          <KV label="版本" value={stats?.version ?? '—'} />
          <KV label="存储路径" value={stats?.storage_dir ?? '—'} mono />
          <KV label="数据库" value={stats?.db_path ?? '—'} mono />
          <KV label="临时目录" value={stats?.tmp_dir ?? '—'} mono />
          {rt && (
            <>
              <KV label="单次上传上限" value={formatSize(rt.max_archive_bytes)} />
              <KV label="单文件上限" value={formatSize(rt.max_single_file_bytes)} />
              <KV label="嵌套深度上限" value={String(rt.max_depth)} />
              <KV label="文件数上限" value={String(rt.max_files)} />
            </>
          )}
        </div>
      </Section>

      {/* ===== 危险区 ===== */}
      <Section icon={<AlertTriangle className="w-3.5 h-3.5 text-rose-500" />} title="危险区" titleClass="text-rose-600 dark:text-rose-400">
        <div className="rounded-2xl bg-rose-50/50 dark:bg-rose-500/5 border border-rose-200 dark:border-rose-500/30 p-5">
          <div className="font-medium text-sm">清空所有数据</div>
          <p className="text-xs text-gray-600 dark:text-zinc-400 mt-1.5">
            将永久删除所有邮件、附件、标签、解析任务、设置及磁盘上的存储文件。
            <b className="text-rose-600">此操作无法撤销。</b>
          </p>
          <div className="mt-4 flex items-center gap-2">
            <input
              value={resetText}
              onChange={(e) => setResetText(e.target.value)}
              placeholder="输入 DELETE 确认"
              className="flex-1 max-w-xs px-3 py-1.5 rounded-lg bg-white dark:bg-zinc-900 border border-rose-200 dark:border-rose-500/30 outline-none text-sm font-mono placeholder:text-gray-400"
            />
            <button
              onClick={() => setConfirmOpen(true)}
              disabled={resetText !== 'DELETE' || resetting}
              className="px-4 py-1.5 rounded-full bg-rose-500 hover:bg-rose-600 disabled:opacity-40 disabled:cursor-not-allowed text-white text-xs font-medium"
            >
              {resetting ? '清除中…' : '清空所有数据'}
            </button>
          </div>
        </div>
      </Section>

      <ConfirmDialog
        open={confirmOpen}
        count={stats?.mail_count ?? 0}
        preview={[]}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={doReset}
        title="最后确认"
        body={`将永久删除 ${stats?.mail_count ?? 0} 封邮件 + ${stats?.tag_count ?? 0} 个标签 + 全部附件和磁盘文件。`}
        confirmText="确认清空"
      />
      <ConfirmDialog
        open={restoreConfirm}
        count={1}
        preview={restoreFile ? [`${restoreFile.name} (${formatSize(restoreFile.size)})`] : []}
        onCancel={() => setRestoreConfirm(false)}
        onConfirm={doRestore}
        title={restoreMode === 'replace' ? '确认替换？' : '确认合并？'}
        body={
          restoreMode === 'replace'
            ? `本机当前 ${stats?.mail_count ?? 0} 封邮件将被备份内容覆盖。${
                restoreKeepBackup ? '旧数据会保留为 .bak-* 文件可回滚。' : '旧数据将立即丢失。'
              }`
            : `备份内容将合并到本机现有 ${stats?.mail_count ?? 0} 封邮件，按 Message-ID 去重。`
        }
        confirmText={restoreMode === 'replace' ? '替换' : '合并'}
        destructive={restoreMode === 'replace'}
      />
    </div>
  )
}

// ---------- helpers ----------

function Section({
  icon,
  title,
  right,
  titleClass,
  children,
}: {
  icon: React.ReactNode
  title: string
  right?: React.ReactNode
  titleClass?: string
  children: React.ReactNode
}) {
  return (
    <section className="mt-8">
      <div className="flex items-center justify-between mb-3">
        <h2 className={clsx('text-sm font-semibold flex items-center gap-1.5 text-gray-700 dark:text-zinc-300', titleClass)}>
          {icon}
          {title}
        </h2>
        {right}
      </div>
      {children}
    </section>
  )
}

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="px-5 py-4 flex items-center gap-4">
      <div className="flex-1">
        <div className="text-sm font-medium">{label}</div>
        {hint && <div className="text-xs text-gray-500 mt-0.5">{hint}</div>}
      </div>
      {children}
    </div>
  )
}

function Segmented<T extends string | number>({
  value,
  onChange,
  options,
}: {
  value: T
  onChange: (v: T) => void
  options: { value: T; label: string }[]
}) {
  return (
    <div className="inline-flex bg-gray-100 dark:bg-zinc-800 p-1 rounded-full text-xs">
      {options.map((o) => (
        <button
          key={String(o.value)}
          onClick={() => onChange(o.value)}
          className={clsx(
            'px-3 py-1 rounded-full transition',
            value === o.value
              ? 'bg-white dark:bg-zinc-900 shadow-sm font-medium text-sky-700 dark:text-sky-300'
              : 'text-gray-600 dark:text-zinc-400 hover:text-gray-900 dark:hover:text-zinc-100',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

function Stat({ label, value, accent }: { label: string; value: number | string | undefined; accent?: boolean }) {
  return (
    <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-4">
      <div className="text-xs text-gray-500 dark:text-zinc-400">{label}</div>
      <div className={clsx('mt-1 font-serif text-2xl', accent && 'text-rose-600 dark:text-rose-400')}>
        {value ?? '—'}
      </div>
    </div>
  )
}

function KV({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex gap-3">
      <span className="w-24 text-gray-400 shrink-0">{label}</span>
      <span className={clsx('truncate', mono && 'font-mono text-[11px]')}>{value}</span>
    </div>
  )
}

function formatSize(b: number) {
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  if (b < 1024 * 1024 * 1024) return `${(b / 1024 / 1024).toFixed(1)} MB`
  return `${(b / 1024 / 1024 / 1024).toFixed(2)} GB`
}
