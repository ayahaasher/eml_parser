import { useEffect, useRef, useState } from 'react'
import clsx from 'clsx'
import { Eye, FileText } from 'lucide-react'

type Tab = 'full' | 'html' | 'text' | 'source'

export function BodyViewer({
  fullUrl,
  htmlUrl,
  rawUrl,
  bodyText,
  hasHtml,
}: {
  fullUrl: string
  htmlUrl: string
  rawUrl: string
  bodyText: string
  hasHtml: boolean
}) {
  const [tab, setTab] = useState<Tab>(hasHtml ? 'full' : 'text')
  const [showRemote, setShowRemote] = useState(false)
  const [hasRemote, setHasRemote] = useState(false)
  const [rawText, setRawText] = useState<string | null>(null)
  const fullIframeRef = useRef<HTMLIFrameElement>(null)
  const htmlIframeRef = useRef<HTMLIFrameElement>(null)

  // reset tab + state when switching mail
  useEffect(() => {
    setTab(hasHtml ? 'full' : 'text')
    setShowRemote(false)
    setHasRemote(false)
    setRawText(null)
  }, [htmlUrl, hasHtml])

  // Auto-resize + remote-image probe for whichever iframe-tab is active
  useEffect(() => {
    if (!hasHtml) return
    const iframe = tab === 'full' ? fullIframeRef.current : tab === 'html' ? htmlIframeRef.current : null
    if (!iframe) return

    const onLoad = () => {
      try {
        const doc = iframe.contentDocument
        if (!doc?.body) return
        const remoteImgs = Array.from(doc.querySelectorAll('img[data-src]')) as HTMLImageElement[]
        setHasRemote(remoteImgs.length > 0)
        if (showRemote) {
          remoteImgs.forEach((el) => {
            const src = el.getAttribute('data-src')
            if (src) el.setAttribute('src', src)
          })
        }
        const h = Math.max(doc.body.scrollHeight, doc.documentElement?.scrollHeight ?? 0)
        iframe.style.height = h + 24 + 'px'
      } catch {
        /* same-origin so this should always work */
      }
    }
    iframe.addEventListener('load', onLoad)
    if (iframe.contentDocument?.readyState === 'complete') onLoad()
    return () => iframe.removeEventListener('load', onLoad)
  }, [tab, showRemote, htmlUrl, hasHtml])

  // fetch raw eml when source tab opens
  useEffect(() => {
    if (tab !== 'source' || rawText !== null) return
    fetch(rawUrl)
      .then((r) => r.text())
      .then(setRawText)
      .catch(() => setRawText('(failed to load raw eml)'))
  }, [tab, rawUrl, rawText])

  return (
    <div>
      <div className="inline-flex bg-gray-100 dark:bg-zinc-800 p-1 rounded-full text-sm">
        <TabBtn active={tab === 'full'} disabled={!hasHtml} onClick={() => setTab('full')}>
          完整
          {!hasHtml && <span className="ml-1.5 text-[10px] text-gray-400">无</span>}
        </TabBtn>
        <TabBtn active={tab === 'html'} disabled={!hasHtml} onClick={() => setTab('html')}>
          HTML 渲染
        </TabBtn>
        <TabBtn active={tab === 'text'} onClick={() => setTab('text')}>
          纯文本
        </TabBtn>
        <TabBtn active={tab === 'source'} onClick={() => setTab('source')}>
          原始源码
        </TabBtn>
      </div>

      <div className="mt-4 rounded-2xl bg-white dark:bg-zinc-900 shadow-sm border border-gray-100 dark:border-zinc-800 overflow-hidden">
        {tab === 'full' && (
          hasHtml ? (
            <>
              {hasRemote && (
                <RemoteImageBanner showRemote={showRemote} onShow={() => setShowRemote(true)} />
              )}
              <iframe
                ref={fullIframeRef}
                src={fullUrl}
                sandbox="allow-same-origin"
                title="email full"
                className="w-full bg-white"
                style={{ minHeight: 240, border: 0 }}
              />
            </>
          ) : (
            <EmptyHtmlState onFallback={() => setTab('text')} />
          )
        )}
        {tab === 'html' && (
          hasHtml ? (
            <>
              {hasRemote && (
                <RemoteImageBanner showRemote={showRemote} onShow={() => setShowRemote(true)} />
              )}
              <iframe
                ref={htmlIframeRef}
                src={htmlUrl}
                sandbox="allow-same-origin"
                title="email body"
                className="w-full"
                style={{ minHeight: 240, border: 0 }}
              />
            </>
          ) : (
            <EmptyHtmlState onFallback={() => setTab('text')} />
          )
        )}
        {tab === 'text' && (
          <pre className="p-7 font-mono text-[13px] leading-relaxed whitespace-pre-wrap break-words text-gray-800 dark:text-zinc-200 max-h-[640px] overflow-auto scroll-y">
            {bodyText || '(空)'}
          </pre>
        )}
        {tab === 'source' && (
          <pre className="p-7 font-mono text-[12px] leading-relaxed whitespace-pre-wrap break-words text-gray-700 dark:text-zinc-300 max-h-[640px] overflow-auto scroll-y bg-zinc-50 dark:bg-zinc-950/40">
            {rawText ?? '加载中…'}
          </pre>
        )}
      </div>
    </div>
  )
}

function RemoteImageBanner({ showRemote, onShow }: { showRemote: boolean; onShow: () => void }) {
  return (
    <div className="px-5 py-3 bg-amber-50 dark:bg-amber-500/10 border-b border-amber-100 dark:border-amber-500/20 text-xs text-amber-900 dark:text-amber-200 flex items-center gap-2">
      <Eye className="w-3.5 h-3.5" />
      远程图片已被拦截
      {!showRemote ? (
        <button
          onClick={onShow}
          className="ml-auto px-3 py-0.5 rounded-full bg-white border border-amber-200 dark:bg-zinc-900 dark:border-amber-500/30 hover:bg-amber-50 dark:hover:bg-amber-500/20"
        >
          显示远程图片
        </button>
      ) : (
        <span className="ml-auto text-amber-700 dark:text-amber-300">已显示</span>
      )}
    </div>
  )
}

function EmptyHtmlState({ onFallback }: { onFallback: () => void }) {
  return (
    <div className="p-12 text-center">
      <div className="w-12 h-12 mx-auto rounded-full bg-gray-100 dark:bg-zinc-800 flex items-center justify-center text-gray-400">
        <FileText className="w-5 h-5" />
      </div>
      <p className="mt-4 text-sm text-gray-600 dark:text-zinc-300">这封邮件没有 HTML 版本</p>
      <p className="mt-1 text-xs text-gray-400 dark:text-zinc-500">发件人只发送了纯文本格式</p>
      <button
        onClick={onFallback}
        className="mt-5 px-4 py-1.5 rounded-full bg-sky-500 hover:bg-sky-600 text-white text-xs font-medium"
      >
        切换到纯文本
      </button>
    </div>
  )
}

function TabBtn({
  active,
  disabled,
  onClick,
  children,
}: {
  active: boolean
  disabled?: boolean
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={clsx(
        'px-4 py-1.5 rounded-full transition',
        active
          ? 'bg-white dark:bg-zinc-900 shadow-sm font-medium text-sky-700 dark:text-sky-300'
          : disabled
            ? 'text-gray-400 dark:text-zinc-600 cursor-not-allowed'
            : 'text-gray-600 dark:text-zinc-400 hover:text-gray-900 dark:hover:text-zinc-100',
      )}
    >
      {children}
    </button>
  )
}
