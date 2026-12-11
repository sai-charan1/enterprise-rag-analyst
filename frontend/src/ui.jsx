import { useEffect } from 'react'
import { CheckCircle2, AlertTriangle, X } from 'lucide-react'

export function Toasts({ toasts, dismiss }) {
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[22rem] max-w-[calc(100vw-2rem)] flex-col gap-2" role="status" aria-live="polite">
      {toasts.map((t) => <Toast key={t.id} toast={t} dismiss={dismiss} />)}
    </div>
  )
}

function Toast({ toast, dismiss }) {
  useEffect(() => {
    const id = setTimeout(() => dismiss(toast.id), toast.kind === 'error' ? 7000 : 3500)
    return () => clearTimeout(id)
  }, [toast, dismiss])
  const error = toast.kind === 'error'
  return (
    <div className={`rise pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-card ${error ? 'border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-100' : 'border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100'}`}>
      {error ? <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> : <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />}
      <p className="flex-1">{toast.text}</p>
      <button onClick={() => dismiss(toast.id)} aria-label="Dismiss" className="opacity-60 hover:opacity-100"><X className="h-4 w-4" /></button>
    </div>
  )
}

export function confidenceLabel(c) {
  if (c >= 0.7) return { text: 'High', bar: 'bg-emerald-500', ink: 'text-emerald-700 dark:text-emerald-400' }
  if (c >= 0.45) return { text: 'Medium', bar: 'bg-amber-500', ink: 'text-amber-700 dark:text-amber-400' }
  return { text: 'Low', bar: 'bg-rose-500', ink: 'text-rose-700 dark:text-rose-400' }
}

export function ConfidenceMeter({ value, label = 'Evidence match' }) {
  const info = confidenceLabel(value)
  return (
    <div className="min-w-[13rem]">
      <div className="mb-1 flex items-center justify-between gap-4 text-xs">
        <span className="text-slate-500 dark:text-slate-400">{label}</span>
        <span className={`font-semibold ${info.ink}`}>{info.text} · {Math.round(value * 100)}%</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800" role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}>
        <div className={`h-full rounded-full transition-all duration-500 ${info.bar}`} style={{ width: `${Math.max(4, value * 100)}%` }} />
      </div>
    </div>
  )
}

export function Highlight({ text, terms }) {
  const stems = (terms || []).filter((t) => t.length >= 3)
  if (!stems.length) return text
  return text.split(/([A-Za-z0-9]+)/).map((part, i) => {
    const w = part.toLowerCase()
    return stems.some((s) => w.startsWith(s)) ? <mark key={i} className="hl">{part}</mark> : part
  })
}

export function timeAgo(iso) {
  const d = new Date(iso.replace(' ', 'T') + 'Z')
  const s = Math.max(0, (Date.now() - d.getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return d.toLocaleDateString()
}
