export type Envelope<T> = { ok: true; data: T } | { ok: false; error: { code: string; message: string } }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init)
  let body: Envelope<T>
  try {
    body = await res.json()
  } catch {
    throw new Error(`HTTP ${res.status}: ${res.statusText}`)
  }
  if (!body.ok) {
    const msg = (body as any)?.detail || (body as any)?.error?.message || `HTTP ${res.status}`
    throw new Error(msg)
  }
  return body.data
}

export type JobStatus = {
  id: string
  status: 'pending' | 'running' | 'done' | 'failed' | 'cancelled'
  total: number
  parsed: number
  failed: number
  started_at: string | null
  finished_at: string | null
  errors: { file: string; reason: string }[]
}

export type TagInfo = {
  id: number
  name: string
  color: string
  count?: number
}

export type MailListItem = {
  id: string
  subject: string
  from_addr: string
  from_name: string
  from_org?: string | null
  date_utc: string | null
  has_attachments: boolean
  attachment_count: number
  size_bytes: number
  deleted_at?: string | null
  tags?: TagInfo[]
}

export type MailListResponse = {
  items: MailListItem[]
  total: number
  page: number
  page_size: number
}

export type AttachmentInfo = {
  id: string
  filename: string
  content_type: string
  size_bytes: number
  is_inline: boolean
}

export type MailDetail = {
  id: string
  subject: string
  from_addr: string
  from_name: string
  from_org?: string | null
  to_addrs: string[]
  cc_addrs: string[]
  bcc_addrs: string[]
  to_orgs?: Record<string, string> | null
  cc_orgs?: Record<string, string> | null
  date_utc: string | null
  size_bytes: number
  body_text: string
  has_html: boolean
  full_html_url: string
  body_html_url: string
  body_text_url: string
  raw_eml_url: string
  tags: TagInfo[]
  attachments: AttachmentInfo[]
}

export type MailListQuery = {
  page?: number
  page_size?: number
  q?: string
  date_from?: string
  date_to?: string
  has_attachment?: 'yes' | 'no'
  tags?: string // comma-separated tag ids
}

export type Stats = {
  mail_count: number
  trash_count: number
  attachment_count: number
  inline_attachment_count: number
  tag_count: number
  ingest_job_count: number
  raw_bytes_sum: number
  disk_used_bytes: number
  trash_retention_days: number
  storage_dir: string
  tmp_dir: string
  db_path: string
  version: string
}

export type RuntimeSettings = {
  trash_retention_days: number
  trusted_image_domains: string[]
  max_archive_bytes: number
  max_files: number
  max_single_file_bytes: number
  max_depth: number
}

export const api = {
  healthz: () => request<{ status: string; version: string }>('/api/healthz'),

  ingest: async (files: File[]): Promise<{ job_id: string }> => {
    const fd = new FormData()
    files.forEach((f) => fd.append('files', f))
    return request('/api/ingest', { method: 'POST', body: fd })
  },

  getJob: (jobId: string) => request<JobStatus>(`/api/jobs/${jobId}`),

  listMails: (params: MailListQuery = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v != null && v !== '') qs.set(k, String(v))
    })
    const q = qs.toString()
    return request<MailListResponse>(`/api/mails${q ? `?${q}` : ''}`)
  },

  listTrash: (params: MailListQuery = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v != null && v !== '') qs.set(k, String(v))
    })
    const q = qs.toString()
    return request<MailListResponse>(`/api/trash${q ? `?${q}` : ''}`)
  },

  getMail: (id: string) => request<MailDetail>(`/api/mails/${id}`),

  deleteMails: (ids: string[]) =>
    request<{ deleted: number }>('/api/mails', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids }),
    }),

  restoreMails: (ids: string[]) =>
    request<{ restored: number }>('/api/mails/restore', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids }),
    }),

  purgeMails: (ids: string[]) =>
    request<{ purged: number }>('/api/trash', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids }),
    }),

  emptyTrash: () =>
    request<{ purged: number }>('/api/trash/empty', { method: 'POST' }),

  // ----- tags -----
  listTags: () => request<{ items: TagInfo[]; palette: string[] }>('/api/tags'),
  createTag: (name: string, color?: string) =>
    request<TagInfo>('/api/tags', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, color }),
    }),
  updateTag: (id: number, fields: { name?: string; color?: string }) =>
    request<TagInfo>(`/api/tags/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(fields),
    }),
  deleteTag: (id: number) =>
    request<{ deleted: number }>(`/api/tags/${id}`, { method: 'DELETE' }),
  attachTag: (mailId: string, tagId: number) =>
    request<TagInfo>(`/api/mails/${mailId}/tags`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tag_id: tagId }),
    }),
  detachTag: (mailId: string, tagId: number) =>
    request<{ detached: number }>(`/api/mails/${mailId}/tags/${tagId}`, { method: 'DELETE' }),

  // ----- settings -----
  getStats: () => request<Stats>('/api/stats'),
  getSettings: () => request<RuntimeSettings>('/api/settings'),
  updateSettings: (fields: Partial<Pick<RuntimeSettings, 'trash_retention_days' | 'trusted_image_domains'>>) =>
    request<RuntimeSettings>('/api/settings', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(fields),
    }),
  rebuildIndex: () =>
    request<{ reindexed: number }>('/api/admin/rebuild-index', { method: 'POST' }),
  resetAll: () =>
    request<{ reset: boolean }>('/api/admin/reset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ confirm: 'DELETE' }),
    }),
  restoreBackup: async (file: File, mode: 'replace' | 'merge', keepBackup: boolean) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('mode', mode)
    fd.append('keep_backup', keepBackup ? 'true' : 'false')
    const res = await fetch('/api/admin/restore', { method: 'POST', body: fd })
    let body: any
    try {
      body = await res.json()
    } catch {
      throw new Error(`HTTP ${res.status}`)
    }
    if (!res.ok) {
      const msg = body?.detail || body?.error?.message || `HTTP ${res.status}`
      throw new Error(msg)
    }
    return body.data as
      | { mode: 'replace'; mails_after: number; attachments_after: number; backup_paths: Record<string, string> }
      | { mode: 'merge'; added_mails: number; skipped_mails: number; added_attachments: number; added_tags: number }
  },

  exportZipUrl: '/api/export',
}
