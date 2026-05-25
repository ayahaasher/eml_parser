import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useToast } from '../lib/toast'
import { useJobEvents } from '../lib/useJobEvents'
import { Dropzone } from '../components/Dropzone'
import { JobProgress } from '../components/JobProgress'

export function UploadPage() {
  const [jobId, setJobId] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const live = useJobEvents(jobId)
  const toast = useToast()
  const nav = useNavigate()

  const [announced, setAnnounced] = useState<string | null>(null)
  if (live && live.done && announced !== live.jobId) {
    setAnnounced(live.jobId)
    toast.push({
      msg: `解析完成：${live.parsed} 成功 / ${live.failed} 失败`,
      kind: live.failed === 0 ? 'success' : 'info',
      actionText: '查看邮件库',
      onAction: () => nav('/mails'),
    })
  }

  async function handleFiles(files: File[]) {
    setBusy(true)
    try {
      const { job_id } = await api.ingest(files)
      setAnnounced(null)
      setJobId(job_id)
      toast.push({ msg: `开始解析 ${files.length} 个文件…`, kind: 'info' })
    } catch (e) {
      toast.push({ msg: `上传失败：${e instanceof Error ? e.message : e}`, kind: 'danger' })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <h1 className="font-serif text-3xl font-semibold tracking-tight">上传邮件</h1>
      <p className="text-gray-500 dark:text-zinc-400 mt-2">
        把 .eml 或压缩包拖到下面，我们来解析。嵌套的压缩包会自动展开。
      </p>

      <Dropzone disabled={busy} onFiles={handleFiles} />

      {live && <JobProgress live={live} />}
    </div>
  )
}
