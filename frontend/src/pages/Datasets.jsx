import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, Database, FileJson, FileSpreadsheet, Trash2, UploadCloud, AlertTriangle } from 'lucide-react'
import { Card, Empty, ErrorNote, Loading, Modal, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../components/Toast'
import { api } from '../lib/api'
import { fmtDate, titleCase } from '../lib/format'

const FIELD_HELP = { text: 'Comment text (required)', post_id: 'Post / video ID or URL', author_id: 'Author ID / username', author_name: 'Author display name', timestamp: 'Timestamp', language: 'Language code', label: 'Ground-truth label', platform: 'Platform (instagram/youtube)', comment_id: 'Comment ID' }
const STATUS = { validated: 'text-accent-lavender', importing: 'text-[#e8b851]', analyzing: 'text-[#e8b851]', imported: 'text-[#4fd1b5]', analyzed: 'text-[#4fd1b5]', failed: 'text-[#f08a7e]' }

export default function Datasets() {
  const [list, setList] = useState(null)
  const [current, setCurrent] = useState(null)
  const [mapping, setMapping] = useState({})
  const [platform, setPlatform] = useState('other')
  const [drag, setDrag] = useState(false), [busy, setBusy] = useState(''), [err, setErr] = useState('')
  const [del, setDel] = useState(null)
  const input = useRef()
  const toast = useToast()

  const load = useCallback(() => api('/datasets').then(setList).catch((e) => setErr(e.message)), [])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    if (!list?.some((d) => ['importing', 'analyzing'].includes(d.status))) return
    const t = setInterval(load, 1500)
    return () => clearInterval(t)
  }, [list, load])

  const upload = async (file) => {
    setErr('')
    if (!file) return
    if (!/\.(csv|json|jsonl)$/i.test(file.name)) return setErr('Please choose a .csv, .json or .jsonl file.')
    if (file.size > 10 * 1024 * 1024) return setErr('File is larger than the 10 MB limit.')
    const form = new FormData(); form.append('file', file)
    setBusy('upload')
    try { const d = await api('/datasets/upload', { method: 'POST', form }); setCurrent(d); setMapping(d.column_mapping); load() } catch (e) { setErr(e.message) } finally { setBusy(''); if (input.current) input.current.value = '' }
  }
  const openPreview = async (id) => { setErr(''); try { const d = await api(`/datasets/${id}/preview`); setCurrent(d); setMapping(d.column_mapping) } catch (e) { setErr(e.message) } }
  const doImport = async () => {
    if (!mapping.text) return setErr('Map the comment text column before importing.')
    setBusy('import'); setErr('')
    try { const d = await api(`/datasets/${current.id}/import`, { method: 'POST', body: { mapping, default_platform: platform, analyze: true } }); toast(d.messages[0]); setCurrent(null); load() } catch (e) { setErr(e.message) } finally { setBusy('') }
  }
  const doDelete = async () => {
    try { await api(`/datasets/${del.id}`, { method: 'DELETE' }); toast('Dataset deleted'); setDel(null); if (current?.id === del.id) setCurrent(null); load() } catch (e) { toast(e.message, 'error') }
  }

  return (
    <div className="fade-in">
      <PageHeader title="Dataset Management" subtitle="Upload, validate, preview and import CSV/JSON comment datasets. Imported comments are analysed with the same pipeline as live comments." />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0 space-y-4">
          <Card>
            <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files[0]) }}
              className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors ${drag ? 'border-accent-lavender bg-accent-lavender/5' : 'border-ink-500'}`}>
              {busy === 'upload' ? <Spinner size={28} className="text-accent-lavender" /> : <UploadCloud size={30} className="text-mist-400" />}
              <p className="mt-3 text-sm font-medium">Drag & drop a dataset file, or <button className="text-accent-lavender hover:underline" onClick={() => input.current.click()}>browse</button></p>
              <p className="mt-1 text-xs text-mist-500">CSV (with header row), JSON array, {'{"comments": [...]}'} or JSON Lines · UTF-8 · up to 10 MB</p>
              <input ref={input} type="file" accept=".csv,.json,.jsonl,text/csv,application/json" className="hidden" onChange={(e) => upload(e.target.files[0])} />
            </div>
            <div className="mt-3"><ErrorNote>{err}</ErrorNote></div>
          </Card>

          {current && (
            <Card title={`Map columns — ${current.filename}`} subtitle={`${current.total_rows.toLocaleString()} rows detected · ${current.columns.length} columns`}
              action={<button className="btn-ghost text-xs" onClick={() => setCurrent(null)}>Close</button>}>
              {current.messages?.map((m) => <p key={m} className="mb-3 flex items-center gap-2 text-xs text-[#e8b851]"><AlertTriangle size={13} />{m}</p>)}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {Object.keys(FIELD_HELP).map((f) => (
                  <div key={f}>
                    <label className="label" htmlFor={`map-${f}`}>{FIELD_HELP[f]}</label>
                    <select id={`map-${f}`} className={`input py-1.5 ${f === 'text' && !mapping.text ? 'border-[#a9363f]' : ''}`} value={mapping[f] || ''} onChange={(e) => setMapping({ ...mapping, [f]: e.target.value || null })}>
                      <option value="">— not mapped —</option>
                      {current.columns.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </div>
                ))}
                <div>
                  <label className="label" htmlFor="defplat">Default platform (if not in file)</label>
                  <select id="defplat" className="input py-1.5" value={platform} onChange={(e) => setPlatform(e.target.value)}>
                    <option value="other">Other / unknown</option><option value="instagram">Instagram</option><option value="youtube">YouTube</option>
                  </select>
                </div>
              </div>
              <p className="mb-2 mt-5 text-xs font-medium text-mist-400">Preview (first {current.preview?.length} rows)</p>
              <div className="max-h-80 overflow-auto rounded-lg border border-ink-600/70">
                <table className="w-full text-xs">
                  <thead className="sticky top-0 bg-ink-850"><tr>{current.columns.map((c) => <th key={c} className={`whitespace-nowrap px-3 py-2 text-left font-medium ${Object.values(mapping).includes(c) ? 'text-accent-cyan' : 'text-mist-400'}`}>{c}</th>)}</tr></thead>
                  <tbody className="divide-y divide-ink-700">
                    {current.preview?.map((r, i) => <tr key={i}>{current.columns.map((c) => <td key={c} className="max-w-[260px] truncate px-3 py-1.5 text-mist-300" title={String(r[c] ?? '')}>{r[c] == null || r[c] === '' ? <span className="text-mist-500">empty</span> : String(r[c])}</td>)}</tr>)}
                  </tbody>
                </table>
              </div>
              <div className="mt-4 flex items-center justify-between gap-3">
                <p className="text-xs text-mist-500">Rows with empty text are skipped; duplicates (same post, author & comment) are ignored.</p>
                <button className="btn-primary" onClick={doImport} disabled={!!busy || !mapping.text}>{busy === 'import' ? <Spinner /> : <CheckCircle2 size={15} />} Import & analyse</button>
              </div>
            </Card>
          )}
        </div>

        <Card title="Datasets" bodyClass="p-0">
          {!list ? <Loading /> : list.length === 0 ? <Empty icon={Database} title="No datasets uploaded">Your team's dataset can be uploaded here when it is ready. A sample file is in <code>sample_data/</code>.</Empty> : (
            <ul className="divide-y divide-ink-700">
              {list.map((d) => (
                <li key={d.id} className="px-4 py-3">
                  <div className="flex items-start gap-3">
                    {d.format === 'csv' ? <FileSpreadsheet size={18} className="mt-0.5 text-accent-cyan" /> : <FileJson size={18} className="mt-0.5 text-accent-violet" />}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{d.filename}</p>
                      <p className="text-xs text-mist-500">{fmtDate(d.created_at)}</p>
                      <p className="mt-1 text-xs"><span className={`font-medium ${STATUS[d.status]}`}>{titleCase(d.status)}</span>
                        {['importing', 'analyzing'].includes(d.status) && <Spinner size={11} className="ml-1 inline" />}
                        <span className="text-mist-400"> · {d.imported_rows}/{d.total_rows} imported{d.duplicate_rows ? ` · ${d.duplicate_rows} dupes` : ''}{d.skipped_rows ? ` · ${d.skipped_rows} skipped` : ''}{d.analyzed_rows ? ` · ${d.analyzed_rows} analysed` : ''}</span></p>
                      {d.status === 'analyzing' && d.imported_rows > 0 && <div className="mt-1.5 h-1 rounded-full bg-ink-600"><div className="h-1 rounded-full bg-accent-lavender transition-all" style={{ width: `${(100 * d.analyzed_rows) / d.imported_rows}%` }} /></div>}
                    </div>
                  </div>
                  <div className="mt-2 flex gap-3 pl-[30px] text-xs">
                    {d.status === 'validated' && <button className="text-accent-lavender hover:underline" onClick={() => openPreview(d.id)}>Map & import</button>}
                    {d.status !== 'validated' && <button className="text-mist-400 hover:text-mist-100" onClick={() => openPreview(d.id)}>Preview</button>}
                    <button className="inline-flex items-center gap-1 text-[#f08a7e] hover:underline" onClick={() => setDel(d)}><Trash2 size={12} /> Delete</button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <Modal open={!!del} onClose={() => setDel(null)} title="Delete dataset?" footer={<><button className="btn-ghost" onClick={() => setDel(null)}>Cancel</button><button className="btn-danger" onClick={doDelete}>Delete</button></>}>
        <p className="text-sm text-mist-300">This removes <b>{del?.filename}</b> and all {del?.imported_rows} comments imported from it. Moderation history entries are kept.</p>
      </Modal>
    </div>
  )
}
