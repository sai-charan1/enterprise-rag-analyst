import { useEffect, useRef, useState } from 'react'
import { ArrowUp, BookOpen, ChevronDown, FileText, SearchX, ThumbsDown, ThumbsUp, Timer, Wand2, UploadCloud, Sparkles } from 'lucide-react'
import { ConfidenceMeter, Highlight } from './ui.jsx'

const MODES = [
  { id: 'ai', label: 'AI answer', hint: 'A language model writes the answer and cites passages. Citations are checked.' },
  { id: 'semantic', label: 'Semantic', hint: 'Also matches meaning, not only words.' },
  { id: 'hybrid', label: 'Hybrid', hint: 'Exact words plus fuzzy matching. Best default.' },
  { id: 'keyword', label: 'Keyword', hint: 'Exact word matching (BM25).' },
  { id: 'fuzzy', label: 'Fuzzy', hint: 'Tolerates typos and word variants.' },
]
const EXAMPLES = [
  'How many days of annual leave do I get?',
  'How often must passwords be changed?',
  'What is the hotel reimbursement limit per night?',
  'How long is the probation period?',
  'What is the dental insurance deductible?',
]

export default function AskPanel({ hasDocs, hasSamples, onSamples, onAsk, result, loading, mode, setMode, onFeedback, busy, server, partial }) {
  const [q, setQ] = useState('')
  const ref = useRef(null)
  useEffect(() => { ref.current?.focus() }, [])

  const submit = (text = q) => {
    const value = text.trim()
    if (value.length >= 2 && !loading) { setQ(value); onAsk(value) }
  }

  if (!hasDocs) {
    return (
      <div className="card rise mx-auto mt-10 max-w-xl px-8 py-12 text-center">
        <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-brand-50 text-brand-600 dark:bg-brand-600/15"><UploadCloud className="h-7 w-7" /></div>
        <h2 className="mt-5 text-xl font-bold">Add documents to get started</h2>
        <p className="mx-auto mt-2 max-w-sm text-sm text-slate-600 dark:text-slate-400">Upload PDFs, text or Markdown files in the sidebar. Every answer comes back with the file and page it was found on.</p>
        <button className="btn-primary mt-6" onClick={onSamples} disabled={busy}><Sparkles className="h-4 w-4" /> Try with sample policies</button>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="card p-4">
        <textarea ref={ref} value={q} onChange={(e) => setQ(e.target.value)} rows={2} maxLength={500} placeholder="Ask a question about your documents..."
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }}
          aria-label="Question" className="w-full resize-none bg-transparent px-2 py-1 text-base placeholder:text-slate-400 focus:outline-none" />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-xl bg-slate-100 p-1 dark:bg-slate-800" role="radiogroup" aria-label="Retrieval mode">
            {MODES.filter((m) => (m.id === 'ai' ? server.ai : server.modes.includes(m.id))).map((m) => (
              <button key={m.id} role="radio" aria-checked={mode === m.id} title={m.hint} onClick={() => setMode(m.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${mode === m.id ? 'bg-white text-brand-700 shadow-sm dark:bg-slate-700 dark:text-white' : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'}`}>{m.label}</button>
            ))}
          </div>
          <button className="btn-primary" data-testid="ask-button" onClick={() => submit()} disabled={loading || q.trim().length < 2}>
            Ask <ArrowUp className="h-4 w-4" />
          </button>
        </div>
      </div>

      {!result && !loading && (
        <div className="rise">
          <p className="mb-2 px-1 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{hasSamples ? 'Try one of these' : 'Tips'}</p>
          {hasSamples ? (
            <div className="flex flex-wrap gap-2">
              {EXAMPLES.map((e) => (
                <button key={e} className="chip transition hover:border-brand-500 hover:text-brand-700 dark:hover:text-brand-100" onClick={() => submit(e)}><Wand2 className="h-3 w-3" /> {e}</button>
              ))}
            </div>
          ) : (
            <ul className="space-y-1.5 px-1 text-sm text-slate-600 dark:text-slate-400">
              <li>Ask specific questions that your documents can answer.</li>
              <li>If nothing in your documents matches well, DocQA says so instead of guessing.</li>
            </ul>
          )}
        </div>
      )}

      {loading && (partial && !'NOT_FOUND'.startsWith(partial.trim().slice(0, 9)) ? <Writing text={partial} /> : <Skeleton />)}
      {result && !loading && <Result r={result} onFeedback={onFeedback} />}
    </div>
  )
}

function Writing({ text }) {
  return (
    <div className="card border-l-4 border-l-brand-500 p-6" data-testid="writing" aria-busy="true">
      <p className="text-xs font-semibold uppercase tracking-wide text-brand-600">Writing. Citations not checked yet</p>
      <p className="mt-3 text-lg font-medium leading-relaxed">{text}</p>
    </div>
  )
}

function Cited({ text, count }) {
  return text.split(/(\[\d+\])/).map((part, i) => {
    const n = Number(part.match(/^\[(\d+)\]$/)?.[1])
    if (!n || n > count) return part
    return <a key={i} href={`#passage-${n}`} aria-label={`Go to passage ${n}`} data-testid="cite" className="mx-0.5 inline-grid h-5 min-w-5 place-items-center rounded-md bg-brand-50 px-1 align-middle text-xs font-bold text-brand-700 hover:bg-brand-100 dark:bg-brand-600/20 dark:text-brand-100">{n}</a>
  })
}

function Skeleton() {
  return (
    <div className="card p-6" aria-label="Searching">
      <div className="skeleton h-4 w-24" />
      <div className="skeleton mt-4 h-5 w-5/6" />
      <div className="skeleton mt-2 h-5 w-2/3" />
      <div className="skeleton mt-6 h-8 w-40" />
    </div>
  )
}

function Result({ r, onFeedback }) {
  const [open, setOpen] = useState(true)
  const refused = r.refused
  return (
    <div className="rise space-y-4" data-testid="result">
      <div className={`card overflow-hidden ${refused ? 'border-amber-300 dark:border-amber-700' : 'border-l-4 border-l-emerald-500'}`}>
        <div className="p-6">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide">
            {refused ? <><SearchX className="h-4 w-4 text-amber-600" /><span className="text-amber-700 dark:text-amber-400">Not found in your documents</span></>
              : <><BookOpen className="h-4 w-4 text-emerald-600" /><span className="text-emerald-700 dark:text-emerald-400">Answer</span></>}
          </div>
          <p className="mt-3 text-lg font-medium leading-relaxed" data-testid="answer"><Cited text={r.answer} count={r.mode === 'ai' ? r.evidence.length : 0} /></p>
          {r.fallback && <p className="mt-2 text-sm text-slate-600 dark:text-slate-400" data-testid="fallback">Showing the best matching sentence instead of a written answer: {r.fallback}.</p>}
          {r.problems?.length > 0 && <ul className="mt-3 list-disc rounded-xl border border-amber-300 bg-amber-50 py-2 pl-8 pr-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100" data-testid="problems">{r.problems.map((p) => <li key={p}>Check this: {p}</li>)}</ul>}
          {refused && <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">DocQA only answers from what is in your files. Try different words, switch to Fuzzy mode, or upload the document that covers this.</p>}
          {r.citation && (
            <div className="mt-4 inline-flex items-center gap-2 rounded-xl border border-brand-100 bg-brand-50 px-3 py-1.5 text-sm font-medium text-brand-700 dark:border-brand-600/30 dark:bg-brand-600/15 dark:text-brand-100" data-testid="citation">
              <FileText className="h-4 w-4" /> {r.citation.source} <span className="text-brand-500">·</span> page {r.citation.page}
            </div>
          )}
          {Object.keys(r.corrected_terms || {}).length > 0 && (
            <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">Corrected spelling: {Object.entries(r.corrected_terms).map(([a, b]) => `${a} → ${b}`).join(', ')}</p>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 bg-slate-50/70 px-6 py-3 dark:border-slate-800 dark:bg-slate-900/60">
          <ConfidenceMeter value={r.confidence} label={refused ? 'Best evidence match' : 'Evidence match'} />
          <div className="flex items-center gap-4 text-xs text-slate-500 dark:text-slate-400">
            <span className="inline-flex items-center gap-1"><Timer className="h-3.5 w-3.5" /> {r.latency_ms} ms</span>
            <span className="capitalize">{r.mode} mode</span>
            <span className="flex items-center gap-1">
              <button aria-label="Helpful" onClick={() => onFeedback(r, 1)} className={`rounded-lg p-1.5 hover:bg-slate-200 dark:hover:bg-slate-800 ${r.feedback === 1 ? 'text-emerald-600' : ''}`}><ThumbsUp className="h-4 w-4" /></button>
              <button aria-label="Not helpful" onClick={() => onFeedback(r, -1)} className={`rounded-lg p-1.5 hover:bg-slate-200 dark:hover:bg-slate-800 ${r.feedback === -1 ? 'text-rose-600' : ''}`}><ThumbsDown className="h-4 w-4" /></button>
            </span>
          </div>
        </div>
      </div>

      {r.evidence.length > 0 && (
        <div>
          <button onClick={() => setOpen((v) => !v)} className="mb-2 flex items-center gap-1.5 px-1 text-sm font-semibold text-slate-700 dark:text-slate-300" aria-expanded={open}>
            <ChevronDown className={`h-4 w-4 transition ${open ? '' : '-rotate-90'}`} /> Evidence ({r.evidence.length} passages)
          </button>
          {open && (
            <ol className="space-y-3">
              {r.evidence.map((e, i) => (
                <li key={i} id={`passage-${i + 1}`} className="card scroll-mt-4 p-4 target:ring-2 target:ring-brand-500" data-testid="evidence">
                  <div className="mb-2 flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-slate-700 dark:text-slate-200"><span className="grid h-5 w-5 place-items-center rounded-full bg-slate-100 text-[10px] dark:bg-slate-800">{i + 1}</span>{e.source} · p.{e.page}</span>
                    {e.matched.length > 0 && <span className="text-slate-500 dark:text-slate-400">matched: {e.matched.join(', ')}</span>}
                  </div>
                  <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300"><Highlight text={e.text} terms={e.matched} /></p>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </div>
  )
}
