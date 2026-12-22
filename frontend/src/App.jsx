import { useCallback, useEffect, useMemo, useState } from 'react'
import { BarChart3, History as HistoryIcon, Lock, Menu, MessageSquare, Moon, Sun, Trash2, X } from 'lucide-react'
import { api, setToken } from './api.js'
import Sidebar from './Sidebar.jsx'
import AskPanel from './AskPanel.jsx'
import History from './History.jsx'
import Insights from './Insights.jsx'
import { Toasts } from './ui.jsx'

const TABS = [
  { id: 'ask', label: 'Ask', icon: MessageSquare },
  { id: 'history', label: 'History', icon: HistoryIcon },
  { id: 'insights', label: 'Insights', icon: BarChart3 },
]

function readTheme() {
  try { return localStorage.getItem('docqa-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') } catch { return 'light' }
}

export default function App() {
  const [theme, setTheme] = useState(readTheme)
  const [needsToken, setNeedsToken] = useState(false)
  const [workspaces, setWorkspaces] = useState([])
  const [wid, setWid] = useState(null)
  const [documents, setDocuments] = useState([])
  const [history, setHistory] = useState([])
  const [stats, setStats] = useState(null)
  const [tab, setTab] = useState('ask')
  const [mode, setMode] = useState('hybrid')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const [toasts, setToasts] = useState([])

  const [server, setServer] = useState({ modes: [], ai: false })
  const [partial, setPartial] = useState('')

  const toast = useCallback((text, kind = 'ok') => setToasts((t) => [...t, { id: Math.random(), text, kind }]), [])
  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const fail = useCallback((e) => toast(e.message || 'Something went wrong', 'error'), [toast])

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    try { localStorage.setItem('docqa-theme', theme) } catch { /* private mode */ }
  }, [theme])

  const loadWorkspaces = useCallback(async (select) => {
    let list = await api.workspaces()
    if (!list.length) { await api.createWorkspace('My documents'); list = await api.workspaces() }
    setWorkspaces(list)
    setWid((cur) => select ?? (list.some((w) => w.id === cur) ? cur : list[0].id))
  }, [])

  useEffect(() => {
    api.health().then((h) => { setServer(h); if (h.ai) setMode('ai'); return h.auth_required ? setNeedsToken(true) : loadWorkspaces() }).catch(fail)
  }, [loadWorkspaces, fail])

  const refresh = useCallback(async (id) => {
    if (!id) return
    const [d, h, s] = await Promise.all([api.documents(id), api.history(id), api.stats(id)])
    setDocuments(d); setHistory(h); setStats(s)
  }, [])

  useEffect(() => { setResult(null); if (wid) refresh(wid).catch(fail) }, [wid, refresh, fail])

  const current = useMemo(() => workspaces.find((w) => w.id === wid), [workspaces, wid])
  const hasSamples = documents.some((d) => d.name === 'leave_policy.pdf')

  const run = async (fn, ok) => {
    setBusy(true)
    try { const r = await fn(); await refresh(wid); await loadWorkspaces(wid); if (ok) toast(ok(r)); return r }
    catch (e) { fail(e) } finally { setBusy(false) }
  }

  const upload = (files) => run(() => api.upload(wid, files), (r) => `Indexed ${r.added.length} file${r.added.length === 1 ? '' : 's'}${r.errors.length ? `. Skipped: ${r.errors.join('; ')}` : ''}`)
  const samples = () => run(() => api.samples(wid), (r) => `Loaded ${r.added.length} sample documents`)
  const removeDoc = (d) => run(() => api.deleteDocument(d.id), () => `Removed ${d.name}`)
  const createWs = async (name) => { try { const w = await api.createWorkspace(name); await loadWorkspaces(w.id); toast(`Created ${name}`) } catch (e) { fail(e) } }
  const removeWs = async () => {
    if (!current || !confirm(`Delete workspace "${current.name}" and all its documents?`)) return
    try { await api.deleteWorkspace(current.id); await loadWorkspaces(); toast('Workspace deleted') } catch (e) { fail(e) }
  }

  const ask = async (question) => {
    setTab('ask'); setLoading(true); setPartial('')
    try {
      const r = mode === 'ai' ? await api.askStream(wid, question, (t) => setPartial((p) => p + t)) : await api.ask(wid, question, mode)
      setResult(r); await refresh(wid) }
    catch (e) { fail(e) } finally { setLoading(false) }
  }
  const feedback = async (r, value) => {
    const next = r.feedback === value ? 0 : value
    try { await api.feedback(r.id, next); setResult({ ...r, feedback: next || null }); setStats(await api.stats(wid)) } catch (e) { fail(e) }
  }

  if (needsToken) return <TokenGate onSubmit={(t) => { setToken(t); setNeedsToken(false); loadWorkspaces().catch(fail) }} />

  const sidebar = (
    <Sidebar workspaces={workspaces} current={current} onSelect={(id) => { setWid(id); setDrawer(false) }} onCreate={createWs}
      documents={documents} onUpload={upload} onSamples={samples} onDeleteDoc={removeDoc} busy={busy} />
  )

  return (
    <div className="flex h-screen overflow-hidden">
      <div className="hidden lg:block">{sidebar}</div>
      {drawer && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="rise h-full shadow-2xl">{sidebar}</div>
          <button className="flex-1 bg-slate-900/50" aria-label="Close menu" onClick={() => setDrawer(false)} />
        </div>
      )}
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-slate-200 bg-white/80 px-4 py-3 backdrop-blur dark:border-slate-800 dark:bg-slate-900/80 sm:px-6">
          <button className="btn-ghost !px-2.5 lg:hidden" onClick={() => setDrawer(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <div className="min-w-0">
            <h1 className="truncate text-base font-bold">{current?.name ?? 'DocQA'}</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">{documents.length} documents</p>
          </div>
          <nav className="ml-auto flex rounded-xl bg-slate-100 p-1 dark:bg-slate-800" aria-label="Sections">
            {TABS.map(({ id, label, icon: Icon }) => (
              <button key={id} onClick={() => setTab(id)} aria-current={tab === id ? 'page' : undefined}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition ${tab === id ? 'bg-white text-brand-700 shadow-sm dark:bg-slate-700 dark:text-white' : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'}`}>
                <Icon className="h-4 w-4" /><span className="hidden sm:inline">{label}</span>
              </button>
            ))}
          </nav>
          <button className="btn-ghost !px-2.5" onClick={removeWs} aria-label="Delete workspace" title="Delete workspace"><Trash2 className="h-4 w-4" /></button>
          <button className="btn-ghost !px-2.5" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label="Toggle dark mode">
            {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-8 sm:px-6">
          {tab === 'ask' && <AskPanel hasDocs={documents.length > 0} hasSamples={hasSamples} onSamples={samples} onAsk={ask} result={result} loading={loading} mode={mode} setMode={setMode} server={server} partial={partial} onFeedback={feedback} busy={busy} />}
          {tab === 'history' && <History items={history} onReask={ask} />}
          {tab === 'insights' && <Insights stats={stats} history={history} />}
        </div>
      </main>
      <Toasts toasts={toasts} dismiss={dismiss} />
    </div>
  )
}

function TokenGate({ onSubmit }) {
  const [t, setT] = useState('')
  return (
    <div className="grid h-screen place-items-center px-4">
      <form onSubmit={(e) => { e.preventDefault(); onSubmit(t) }} className="card w-full max-w-sm p-8 text-center">
        <Lock className="mx-auto h-8 w-8 text-brand-600" />
        <h1 className="mt-4 text-xl font-bold">Access token required</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">This server is protected. Enter the access token to continue.</p>
        <input type="password" value={t} onChange={(e) => setT(e.target.value)} aria-label="Access token" className="mt-5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900" />
        <button className="btn-primary mt-4 w-full" type="submit">Continue</button>
      </form>
    </div>
  )
}
