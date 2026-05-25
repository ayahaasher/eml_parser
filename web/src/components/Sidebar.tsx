import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { Upload, Library, Tag, Settings, Trash2 } from 'lucide-react'
import clsx from 'clsx'
import { api } from '../lib/api'

const items = [
  { to: '/upload', label: '上传', icon: Upload },
  { to: '/mails', label: '邮件库', icon: Library },
  { to: '/trash', label: '回收站', icon: Trash2, badge: 'trash' as const },
  { to: '/tags', label: '标签', icon: Tag },
  { to: '/settings', label: '设置', icon: Settings },
]

let trashCacheTs = 0
let trashCacheVal = 0
const TRASH_TTL = 5_000

export function Sidebar() {
  const [trash, setTrash] = useState<number>(trashCacheVal)
  useEffect(() => {
    let alive = true
    const refresh = async () => {
      try {
        const d = await api.listTrash({ page: 1, page_size: 1 })
        if (alive) {
          setTrash(d.total)
          trashCacheVal = d.total
          trashCacheTs = Date.now()
        }
      } catch {
        /* tolerate failure */
      }
    }
    if (Date.now() - trashCacheTs > TRASH_TTL) refresh()
    const t = setInterval(refresh, 8000)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [])

  return (
    <aside className="border-r border-gray-200/70 dark:border-zinc-800 pr-6 text-sm">
      <div className="space-y-1">
        {items.map(({ to, label, icon: Icon, badge }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              clsx(
                'px-3 py-2 rounded-lg flex items-center gap-2.5 transition',
                isActive
                  ? 'bg-sky-50 dark:bg-sky-500/10 text-sky-700 dark:text-sky-300 font-medium'
                  : 'text-gray-600 dark:text-zinc-400 hover:bg-gray-100 dark:hover:bg-zinc-800',
              )
            }
          >
            <Icon className="w-4 h-4" />
            <span>{label}</span>
            {badge === 'trash' && trash > 0 && (
              <span className="ml-auto text-[10px] px-1.5 py-0.5 rounded-full bg-rose-50 text-rose-600 dark:bg-rose-500/15 dark:text-rose-300 font-mono">
                {trash}
              </span>
            )}
          </NavLink>
        ))}
      </div>
      <div className="mt-8 px-3 text-xs text-gray-400">使用空间</div>
      <div className="mt-2 px-3">
        <div className="h-1.5 rounded-full bg-gray-100 dark:bg-zinc-800 overflow-hidden">
          <div className="h-full bg-sky-400" style={{ width: '0%' }} />
        </div>
        <div className="text-xs text-gray-500 dark:text-zinc-500 mt-1">— / 200 GB</div>
      </div>
    </aside>
  )
}
