import { useCallback, useRef, useState } from 'react'
import clsx from 'clsx'
import { Upload } from 'lucide-react'

type Props = {
  disabled?: boolean
  onFiles: (files: File[]) => void
}

const ACCEPTED = '.eml,.zip,.rar,.7z,.tar,.tar.gz,.tgz,.gz'

export function Dropzone({ disabled, onFiles }: Props) {
  const [hover, setHover] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const handle = useCallback(
    (fl: FileList | null) => {
      if (!fl || disabled) return
      const arr: File[] = []
      for (let i = 0; i < fl.length; i++) arr.push(fl[i])
      if (arr.length) onFiles(arr)
    },
    [disabled, onFiles],
  )

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        setHover(true)
      }}
      onDragLeave={() => setHover(false)}
      onDrop={(e) => {
        e.preventDefault()
        setHover(false)
        handle(e.dataTransfer.files)
      }}
      onClick={() => inputRef.current?.click()}
      className={clsx(
        'mt-6 rounded-2xl bg-white dark:bg-zinc-900 shadow-sm transition border p-12 flex flex-col items-center text-center cursor-pointer',
        hover
          ? 'border-sky-400 dark:border-sky-500 ring-4 ring-sky-100 dark:ring-sky-500/20'
          : 'border-gray-100 dark:border-zinc-800 hover:shadow-md',
        disabled && 'opacity-60 pointer-events-none',
      )}
    >
      <div className="w-14 h-14 rounded-2xl bg-sky-50 dark:bg-sky-500/10 flex items-center justify-center text-sky-600 dark:text-sky-400">
        <Upload className="w-6 h-6" />
      </div>
      <div className="font-serif text-xl mt-4">{hover ? '松开上传' : '拖拽到这里'}</div>
      <p className="text-sm text-gray-500 dark:text-zinc-400 mt-2 max-w-md">
        支持{' '}
        <code className="font-mono text-xs bg-gray-100 dark:bg-zinc-800 px-1.5 py-0.5 rounded">
          eml · zip · rar · 7z · tar · tar.gz · tgz · gz
        </code>
        ，可一次选多个文件 · 单次最大 1 GB
      </p>
      <button className="mt-5 px-5 py-2 rounded-full bg-sky-500 hover:bg-sky-600 text-white text-sm font-medium">
        浏览文件
      </button>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPTED}
        className="hidden"
        onChange={(e) => handle(e.target.files)}
      />
    </div>
  )
}
