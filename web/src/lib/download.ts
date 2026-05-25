/** Trigger a browser download of POST /api/export with the given mail ids. */
export async function downloadMailsZip(mailIds: string[]): Promise<{ filename: string; bytes: number }> {
  const res = await fetch('/api/export', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mail_ids: mailIds }),
  })
  if (!res.ok) {
    let msg = `导出失败 (HTTP ${res.status})`
    try {
      const body = await res.json()
      if (body?.error?.message) msg = body.error.message
    } catch {
      /* ignore */
    }
    throw new Error(msg)
  }
  // extract filename from Content-Disposition; fall back to a timestamp
  const cd = res.headers.get('content-disposition') ?? ''
  const m = /filename="([^"]+)"/.exec(cd)
  const filename = m ? m[1] : `mails-${new Date().toISOString().slice(0, 10)}.zip`

  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)

  return { filename, bytes: blob.size }
}
