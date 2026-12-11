import { useRef, useState } from 'react'
import { FileText, FolderPlus, Plus, Sparkles, Trash2, UploadCloud, Loader2, FileSearch } from 'lucide-react'

export default function Sidebar({ workspaces, current, onSelect, onCreate, documents, onUpload, onSamples, onDeleteDoc, busy }) {
  const input = useRef(null)
  const [drag, setDrag] = useState(false)
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')

  const submit = (e) => {
    e.preventDefault()
    if (name.trim()) { onCreate(name.trim()); setName(''); setCreating(false) }
  }
  const drop = (e) => {
    e.preventDefault(); setDrag(false)
    if (e.dataTransfer.files.length) onUpload([...e.dataTransfer.files])
  }

  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="grid h-9 w-9 place-items-center rounded-xl bg-brand-600 text-white"><FileSearch className="h-5 w-5" /></div>
        <div>
          <p className="text-base font-bold leading-tight">DocQA</p>
          <p className="text-xs text-slate-500 dark:text-slate-400">Answers with sources</p>
        </div>
      </div>

      <div className="px-4">
        <label className="mb-1.5 block px-1 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400" htmlFor="ws">Workspace</label>
        <div className="flex gap-2">
          <select id="ws" value={current?.id ?? ''} onChange={(e) => onSelect(Number(e.target.value))}
            className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 dark:border-slate-700 dark:bg-slate-900">
            {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </select>
          <button className="btn-ghost !px-2.5" onClick={() => setCreating((v) => !v)} aria-label="New workspace" title="New workspace"><FolderPlus className="h-4 w-4" /></button>
        </div>
        {creating && (
          <form onSubmit={submit} className="rise mt-2 flex gap-2">
            <input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Workspace name" maxLength={60}
              className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 dark:border-slate-700 dark:bg-slate-900" />
            <button className="btn-primary !px-3" type="submit" aria-label="Create"><Plus className="h-4 w-4" /></button>
          </form>
        )}
      </div>

      <div className="mt-6 flex items-center justify-between px-5">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Documents</p>
        <span className="chip">{documents.length}</span>
      </div>

      <div className="mt-2 min-h-0 flex-1 overflow-y-auto px-3">
        {documents.length === 0 && (
          <p className="px-2 py-3 text-sm text-slate-500 dark:text-slate-400">No documents yet. Upload PDFs or load the sample set to try it.</p>
        )}
        <ul className="space-y-1">
          {documents.map((d) => (
            <li key={d.id} className="group flex items-center gap-3 rounded-xl px-2 py-2 hover:bg-slate-100 dark:hover:bg-slate-800">
              <FileText className="h-4 w-4 shrink-0 text-brand-600 dark:text-brand-500" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium" title={d.name}>{d.name}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400">{d.pages} {d.pages === 1 ? 'page' : 'pages'} · {d.chunks} chunks</p>
              </div>
              <button onClick={() => onDeleteDoc(d)} aria-label={`Delete ${d.name}`}
                className="rounded-lg p-1.5 text-slate-400 opacity-0 transition hover:bg-red-50 hover:text-red-600 focus:opacity-100 group-hover:opacity-100 dark:hover:bg-red-950"><Trash2 className="h-4 w-4" /></button>
            </li>
          ))}
        </ul>
      </div>

      <div className="space-y-3 border-t border-slate-200 p-4 dark:border-slate-800">
        <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={drop}
          onClick={() => input.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && input.current?.click()}
          className={`cursor-pointer rounded-2xl border-2 border-dashed px-4 py-5 text-center transition ${drag ? 'border-brand-500 bg-brand-50 dark:bg-brand-600/10' : 'border-slate-300 hover:border-brand-500 dark:border-slate-700'}`}>
          {busy ? <Loader2 className="mx-auto h-6 w-6 animate-spin text-brand-600" /> : <UploadCloud className="mx-auto h-6 w-6 text-brand-600" />}
          <p className="mt-1.5 text-sm font-semibold">{busy ? 'Indexing...' : 'Drop files or browse'}</p>
          <p className="text-xs text-slate-500 dark:text-slate-400">PDF, TXT or MD · up to 10 MB</p>
          <input ref={input} data-testid="file-input" type="file" multiple accept=".pdf,.txt,.md" className="hidden"
            onChange={(e) => { if (e.target.files.length) onUpload([...e.target.files]); e.target.value = '' }} />
        </div>
        <button className="btn-ghost w-full border border-slate-200 dark:border-slate-700" onClick={onSamples} disabled={busy}>
          <Sparkles className="h-4 w-4 text-amber-500" /> Load sample documents
        </button>
      </div>
    </aside>
  )
}
