import { CheckCircle2, History as HistoryIcon, SearchX, ThumbsDown, ThumbsUp } from 'lucide-react'
import { timeAgo } from './ui.jsx'

export default function History({ items, onReask }) {
  if (!items.length) {
    return (
      <div className="card rise mx-auto mt-10 max-w-md px-8 py-12 text-center">
        <HistoryIcon className="mx-auto h-8 w-8 text-slate-400" />
        <h2 className="mt-4 text-lg font-bold">No questions yet</h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">Questions you ask in this workspace show up here, saved between sessions.</p>
      </div>
    )
  }
  return (
    <ul className="mx-auto max-w-3xl space-y-3" data-testid="history">
      {items.map((h) => (
        <li key={h.id}>
          <button onClick={() => onReask(h.question)} className="card rise w-full p-4 text-left transition hover:border-brand-500">
            <div className="flex items-start justify-between gap-3">
              <p className="font-semibold">{h.question}</p>
              <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400">{timeAgo(h.created_at)}</span>
            </div>
            <p className="mt-1 line-clamp-2 text-sm text-slate-600 dark:text-slate-400">{h.answer}</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {h.refused ? <span className="chip !border-amber-300 !text-amber-700 dark:!text-amber-400"><SearchX className="h-3 w-3" /> Not found</span>
                : <span className="chip !border-emerald-300 !text-emerald-700 dark:!text-emerald-400"><CheckCircle2 className="h-3 w-3" /> {h.cited_source} · p.{h.cited_page}</span>}
              <span className="chip capitalize">{h.mode}</span>
              <span className="chip">{h.latency_ms} ms</span>
              {h.feedback === 1 && <ThumbsUp className="h-3.5 w-3.5 text-emerald-600" />}
              {h.feedback === -1 && <ThumbsDown className="h-3.5 w-3.5 text-rose-600" />}
            </div>
          </button>
        </li>
      ))}
    </ul>
  )
}
