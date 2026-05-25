import { useState } from 'react'
import clsx from 'clsx'
import { Download, Eye } from 'lucide-react'
import type { AttachmentInfo } from '../lib/api'

const TYPE_LABEL: { match: (ct: string, fn: string) => boolean; label: string; cls: string }[] = [
  { match: (ct) => ct.includes('pdf'), label: 'PDF', cls: 'bg-rose-100 dark:bg-rose-500/15 text-rose-600 dark:text-rose-300' },
  { match: (ct) => ct.startsWith('image/'), label: 'IMG', cls: 'bg-emerald-100 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' },
  { match: (ct, fn) => ct.includes('word') || /\.docx?$/i.test(fn), label: 'DOC', cls: 'bg-blue-100 dark:bg-blue-500/15 text-blue-700 dark:text-blue-300' },
  { match: (ct, fn) => ct.includes('sheet') || /\.xlsx?$/i.test(fn), label: 'XLS', cls: 'bg-emerald-100 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' },
  { match: (ct, fn) => ct.includes('zip') || /\.(zip|rar|7z|tar|gz)$/i.test(fn), label: 'ZIP', cls: 'bg-amber-100 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300' },
  { match: () => true, label: 'FILE', cls: 'bg-gray-100 dark:bg-zinc-800 text-gray-600 dark:text-zinc-400' },
]

function badge(ct: string, fn: string) {
  return TYPE_LABEL.find((t) => t.match(ct, fn))!
}

function isPreviewable(ct: string) {
  return ct.startsWith('image/') || ct.includes('pdf')
}

function fmtSize(b: number) {
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / 1024 / 1024).toFixed(1)} MB`
}

export function AttachmentList({ attachments }: { attachments: AttachmentInfo[] }) {
  const [previewing, setPreviewing] = useState<AttachmentInfo | null>(null)

  if (attachments.length === 0) {
    return <div className="text-sm text-gray-400 dark:text-zinc-500">无附件</div>
  }

  return (
    <>
      <h3 className="font-serif text-base font-semibold mb-3">附件 ({attachments.length})</h3>
      <div className="space-y-2">
        {attachments.map((a) => {
          const b = badge(a.content_type, a.filename)
          const canPreview = isPreviewable(a.content_type)
          return (
            <div
              key={a.id}
              className="rounded-xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 p-3 flex items-center gap-3"
            >
              <div className={clsx('w-9 h-11 rounded-lg flex items-center justify-center text-[10px] font-mono font-semibold', b.cls)}>
                {b.label}
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium truncate">{a.filename}</div>
                <div className="text-xs text-gray-500">{fmtSize(a.size_bytes)} · {a.content_type || '—'}</div>
              </div>
              {canPreview && (
                <button
                  onClick={() => setPreviewing(a)}
                  className="text-gray-400 hover:text-sky-600 transition"
                  title="预览"
                >
                  <Eye className="w-4 h-4" />
                </button>
              )}
              <a
                href={`/api/attachments/${a.id}?disposition=attachment`}
                className="text-gray-400 hover:text-sky-600 transition"
                title="下载"
              >
                <Download className="w-4 h-4" />
              </a>
            </div>
          )
        })}
      </div>

      {previewing && (
        <div
          className="fixed inset-0 z-40 flex items-center justify-center bg-black/60 backdrop-blur-sm p-6"
          onClick={() => setPreviewing(null)}
        >
          <div
            className="bg-white dark:bg-zinc-900 rounded-2xl shadow-2xl max-w-4xl max-h-[90vh] w-full overflow-hidden border border-gray-200 dark:border-zinc-800"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-5 py-3 border-b border-gray-100 dark:border-zinc-800 flex items-center gap-3">
              <span className="font-medium truncate flex-1">{previewing.filename}</span>
              <a
                href={`/api/attachments/${previewing.id}?disposition=attachment`}
                className="text-xs text-sky-600 hover:underline"
              >
                下载
              </a>
              <button onClick={() => setPreviewing(null)} className="text-gray-400 hover:text-gray-700 dark:hover:text-zinc-200">
                ✕
              </button>
            </div>
            <div className="overflow-auto scroll-y" style={{ maxHeight: 'calc(90vh - 50px)' }}>
              {previewing.content_type.startsWith('image/') ? (
                <img
                  src={`/api/attachments/${previewing.id}?disposition=inline`}
                  alt={previewing.filename}
                  className="w-full h-auto"
                />
              ) : (
                <embed
                  src={`/api/attachments/${previewing.id}?disposition=inline`}
                  type={previewing.content_type}
                  className="w-full"
                  style={{ height: 'calc(90vh - 80px)' }}
                />
              )}
            </div>
          </div>
        </div>
      )}
    </>
  )
}
