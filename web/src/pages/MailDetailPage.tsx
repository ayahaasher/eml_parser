import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Trash2 } from 'lucide-react'
import { api, type MailDetail, type TagInfo } from '../lib/api'
import { useToast } from '../lib/toast'
import { BodyViewer } from '../components/BodyViewer'
import { AttachmentList } from '../components/AttachmentList'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { TagChip } from '../components/TagChip'
import { TagPicker } from '../components/TagPicker'

export function MailDetailPage() {
  const { id } = useParams<{ id: string }>()
  const [mail, setMail] = useState<MailDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [confirming, setConfirming] = useState(false)
  const toast = useToast()
  const nav = useNavigate()

  useEffect(() => {
    if (!id) return
    let alive = true
    setMail(null)
    setError(null)
    api
      .getMail(id)
      .then((m) => {
        if (alive) setMail(m)
      })
      .catch((e) => {
        if (alive) setError(e.message)
      })
    return () => {
      alive = false
    }
  }, [id])

  async function doDelete() {
    if (!mail) return
    setConfirming(false)
    const ids = [mail.id]
    try {
      await api.deleteMails(ids)
      toast.push({
        msg: `已删除 1 封邮件`,
        kind: 'success',
        actionText: '撤销',
        onAction: async () => {
          try {
            await api.restoreMails(ids)
            toast.push({ msg: '已恢复', kind: 'info' })
          } catch (e) {
            toast.push({ msg: `恢复失败：${(e as Error).message}`, kind: 'danger' })
          }
        },
      })
      nav('/mails')
    } catch (e) {
      toast.push({ msg: `删除失败：${(e as Error).message}`, kind: 'danger' })
    }
  }

  if (error) {
    return <div className="text-rose-500 text-sm">加载失败：{error}</div>
  }
  if (!mail) {
    return <div className="text-gray-400 text-sm">加载中…</div>
  }

  async function attachTag(t: TagInfo) {
    if (!mail) return
    try {
      await api.attachTag(mail.id, t.id)
      setMail({ ...mail, tags: [...mail.tags.filter((x) => x.id !== t.id), t].sort((a, b) => a.name.localeCompare(b.name)) })
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  async function detachTag(t: TagInfo) {
    if (!mail) return
    try {
      await api.detachTag(mail.id, t.id)
      setMail({ ...mail, tags: mail.tags.filter((x) => x.id !== t.id) })
    } catch (e) {
      toast.push({ msg: (e as Error).message, kind: 'danger' })
    }
  }

  return (
    <div>
      <div className="flex items-center text-sm text-gray-500 dark:text-zinc-400 mb-5">
        <Link to="/mails" className="hover:text-gray-900 dark:hover:text-zinc-100 flex items-center gap-1">
          <ArrowLeft className="w-3.5 h-3.5" />
          邮件库
        </Link>
        <span className="mx-2 opacity-50">›</span>
        <span className="text-gray-700 dark:text-zinc-200 truncate max-w-[480px]">{mail.subject || '(无主题)'}</span>
        <div className="ml-auto flex items-center gap-2">
          <button
            onClick={() => setConfirming(true)}
            className="px-3 py-1.5 rounded-full bg-rose-50 text-rose-600 hover:bg-rose-100 dark:bg-rose-500/10 dark:text-rose-400 dark:hover:bg-rose-500/20 text-xs font-medium flex items-center gap-1"
          >
            <Trash2 className="w-3.5 h-3.5" />
            删除该邮件
          </button>
        </div>
      </div>

      <div className="grid grid-cols-[1fr_280px] gap-6">
        <div>
          <div className="rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-7">
            <h1 className="font-serif text-2xl font-semibold leading-snug">{mail.subject || '(无主题)'}</h1>
            <dl className="mt-5 grid grid-cols-[80px_1fr] gap-y-2.5 text-sm">
              <Field label="发件人">
                <span>
                  {mail.from_name || mail.from_addr}{' '}
                  {mail.from_name && <span className="text-gray-500">&lt;{mail.from_addr}&gt;</span>}
                </span>
                {mail.from_org && (
                  <span className="ml-2 inline-flex items-center px-2 py-0.5 rounded-full bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300 text-[11px] font-serif">
                    {mail.from_org}
                  </span>
                )}
              </Field>
              {mail.to_addrs.length > 0 && (
                <Field label="收件人">
                  <div className="space-y-0.5">
                    {mail.to_addrs.map((addr) => (
                      <div key={addr}>
                        <span className="font-mono text-xs">{addr}</span>
                        {mail.to_orgs?.[addr] && (
                          <span className="ml-1.5 text-[11px] text-sky-600 dark:text-sky-400 font-serif">
                            {mail.to_orgs[addr]}
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </Field>
              )}
              {mail.cc_addrs.length > 0 && (
                <Field label="抄送">
                  <div className="space-y-0.5">
                    {mail.cc_addrs.map((addr) => (
                      <div key={addr}>
                        <span className="font-mono text-xs">{addr}</span>
                        {mail.cc_orgs?.[addr] && (
                          <span className="ml-1.5 text-[11px] text-sky-600 dark:text-sky-400 font-serif">
                            {mail.cc_orgs[addr]}
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </Field>
              )}
              {mail.bcc_addrs.length > 0 && <Field label="密送">{mail.bcc_addrs.join(', ')}</Field>}
              {mail.date_utc && <Field label="日期">{formatDate(mail.date_utc)}</Field>}
              <Field label="大小">{fmtSize(mail.size_bytes)}</Field>
            </dl>

            <div className="mt-5 pt-4 border-t border-gray-100 dark:border-zinc-800 flex items-center gap-2 flex-wrap">
              {mail.tags.length === 0 ? (
                <span className="text-xs text-gray-400">未打标签</span>
              ) : (
                mail.tags.map((t) => <TagChip key={t.id} tag={t} onRemove={() => detachTag(t)} />)
              )}
              <span className="ml-auto" />
              <TagPicker attached={mail.tags} onAttach={attachTag} onDetach={detachTag} />
            </div>
          </div>

          <div className="mt-5">
            <BodyViewer
              fullUrl={mail.full_html_url}
              htmlUrl={mail.body_html_url}
              rawUrl={mail.raw_eml_url}
              bodyText={mail.body_text}
              hasHtml={mail.has_html}
            />
          </div>
        </div>

        <aside>
          <AttachmentList attachments={mail.attachments} />
        </aside>
      </div>

      <ConfirmDialog
        open={confirming}
        count={1}
        preview={[`${mail.subject || '(无主题)'} — ${mail.from_name || mail.from_addr}`]}
        onCancel={() => setConfirming(false)}
        onConfirm={doDelete}
      />
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-gray-500">{label}</dt>
      <dd>{children}</dd>
    </>
  )
}

function formatDate(iso: string) {
  const d = new Date(iso)
  if (isNaN(d.getTime())) return iso
  return d.toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
function fmtSize(b: number) {
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(1)} MB`
}
