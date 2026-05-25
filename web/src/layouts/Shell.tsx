import { Outlet } from 'react-router-dom'
import { Sidebar } from '../components/Sidebar'
import { useTheme } from '../lib/theme'

export function Shell() {
  const { theme, toggle } = useTheme()
  return (
    <div className="min-h-screen bg-stone-50 dark:bg-zinc-950 text-gray-900 dark:text-zinc-100">
      <header className="sticky top-0 z-30 bg-white/80 dark:bg-zinc-900/80 backdrop-blur border-b border-gray-200 dark:border-zinc-800">
        <div className="max-w-[1400px] mx-auto px-6 py-3 flex items-center gap-6">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded-md bg-gradient-to-br from-sky-400 to-sky-600 flex items-center justify-center text-white font-bold text-sm">
              E
            </div>
            <span className="font-semibold tracking-tight font-serif">EML Parser</span>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button
              onClick={toggle}
              className="px-3 py-1.5 rounded-md border border-gray-200 dark:border-zinc-700 text-sm hover:bg-gray-100 dark:hover:bg-zinc-800"
              title="切换深浅"
            >
              {theme === 'dark' ? '☀ 浅色' : '🌙 深色'}
            </button>
          </div>
        </div>
      </header>
      <main className="max-w-[1400px] mx-auto px-6 py-8">
        <div className="grid grid-cols-[220px_1fr] gap-8">
          <Sidebar />
          <div>
            <Outlet />
          </div>
        </div>
      </main>
    </div>
  )
}
