import { BarChart3, FileStack, Gauge, MessageSquareText, ShieldQuestion, ThumbsUp } from 'lucide-react'

function Stat({ icon: Icon, label, value, sub }) {
  return (
    <div className="card p-5">
      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400"><Icon className="h-4 w-4" /> {label}</div>
      <p className="mt-2 text-3xl font-bold tracking-tight">{value}</p>
      {sub && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sub}</p>}
    </div>
  )
}

export default function Insights({ stats, history }) {
  if (!stats || stats.queries === 0) {
    return (
      <div className="card rise mx-auto mt-10 max-w-md px-8 py-12 text-center">
        <BarChart3 className="mx-auto h-8 w-8 text-slate-400" />
        <h2 className="mt-4 text-lg font-bold">Nothing to measure yet</h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">Ask a few questions and this page shows how often DocQA answers, how fast, and what people found helpful.</p>
      </div>
    )
  }
  const rated = stats.helpful + stats.not_helpful
  const latencies = history.slice(0, 24).reverse().map((h) => h.latency_ms)
  const max = Math.max(...latencies, 1)
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
        <Stat icon={MessageSquareText} label="Questions" value={stats.queries} sub={`${stats.documents} documents · ${stats.chunks} passages indexed`} />
        <Stat icon={ShieldQuestion} label="Refusal rate" value={`${Math.round(stats.refusal_rate * 100)}%`} sub="Questions the documents could not answer" />
        <Stat icon={Gauge} label="Latency p50 / p95" value={`${stats.latency_p50_ms} / ${stats.latency_p95_ms} ms`} sub="Retrieval and answer selection" />
        <Stat icon={BarChart3} label="Avg. evidence match" value={`${Math.round(stats.avg_confidence * 100)}%`} sub="Share of question terms found in the cited text" />
        <Stat icon={ThumbsUp} label="Rated helpful" value={rated ? `${Math.round((stats.helpful / rated) * 100)}%` : 'n/a'} sub={rated ? `${rated} rated answers` : 'No ratings yet'} />
        <Stat icon={FileStack} label="Passages" value={stats.chunks} sub="Searchable chunks across all files" />
      </div>
      <div className="card p-5">
        <p className="text-sm font-semibold">Recent response times</p>
        <div className="mt-4 flex h-32 items-end gap-1.5" role="img" aria-label="Bar chart of recent latencies">
          {latencies.map((v, i) => <div key={i} title={`${v} ms`} className="flex-1 rounded-t bg-brand-500/80 transition-all hover:bg-brand-600" style={{ height: `${Math.max(6, (v / max) * 100)}%` }} />)}
        </div>
        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">Last {latencies.length} questions, oldest on the left.</p>
      </div>
    </div>
  )
}
