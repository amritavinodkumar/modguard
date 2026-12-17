import { useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, Trash2, Undo2, X } from 'lucide-react'
import { CategoryBadge, PlatformBadge, SeverityBadge, Spinner } from './ui'
import { useToast } from './Toast'
import { api } from '../lib/api'
import { handle, removeLabel } from '../lib/format'

const CHUNK = 50 // the API accepts at most 50 live-platform comments per request
const SOFT = ['criticism', 'negative_opinion', 'sarcasm', 'joke', 'safe']

/**
 * Review-then-remove tray. The creator sees every comment queued for removal, can drop any of them
 * ("Keep"), and then removes the rest with one click. Clicking the remove button is the confirmation.
 */
export default function BulkRemoveTray({ initial, title, onClose, onDone }) {
  const [items, setItems] = useState(initial)
  const [kept, setKept] = useState([])
  const [phase, setPhase] = useState('review') // review | running | done
  const [progress, setProgress] = useState(0)
  const [result, setResult] = useState({ ok: 0, failed: [] })
  const toast = useToast()

  const byAction = useMemo(() => {
    const m = {}
    items.forEach((c) => { const k = removeLabel(c.source); m[k] = (m[k] || 0) + 1 })
    return m
  }, [items])
  const soft = items.filter((c) => SOFT.includes(c.category))
  const permanent = items.some((c) => c.source === 'instagram')

  const keep = (c) => { setItems((xs) => xs.filter((x) => x.id !== c.id)); setKept((k) => [c, ...k]) }
  const undoKeep = (c) => { setKept((k) => k.filter((x) => x.id !== c.id)); setItems((xs) => [...xs, c]) }
  const keepSoft = () => soft.forEach(keep)

  const run = async () => {
    setPhase('running')
    let ok = 0
    const failed = []
    for (let i = 0; i < items.length; i += CHUNK) {
      const batch = items.slice(i, i + CHUNK)
      try {
        const r = await api('/moderation/actions', { method: 'POST', body: { comment_ids: batch.map((c) => c.id), action: 'remove', confirm: true } })
        ok += r.succeeded.length
        r.failed.forEach((f) => failed.push({ ...f, text: batch.find((c) => c.id === f.comment_id)?.text }))
      } catch (e) {
        batch.forEach((c) => failed.push({ comment_id: c.id, text: c.text, error: e.message }))
      }
      setProgress(Math.min(items.length, i + CHUNK))
    }
    setResult({ ok, failed })
    setPhase('done')
    toast(failed.length ? `Removed ${ok}, ${failed.length} failed` : `Removed ${ok} comment${ok === 1 ? '' : 's'}`, failed.length ? 'error' : 'success')
    onDone?.()
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm" onMouseDown={phase === 'running' ? undefined : onClose} role="dialog" aria-modal="true" aria-label="Review comments before removing">
      <aside className="fade-in flex h-full w-full max-w-xl flex-col border-l border-white/[0.08] bg-ink-850/95 shadow-glow backdrop-blur-2xl" onMouseDown={(e) => e.stopPropagation()}>
        <header className="flex items-start justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-mist-100">{phase === 'done' ? 'Bulk removal finished' : 'Review before removing'}</h2>
            <p className="mt-0.5 text-xs text-mist-400">{title}</p>
          </div>
          <button onClick={onClose} disabled={phase === 'running'} className="rounded-full p-1 text-mist-400 transition hover:rotate-90 hover:bg-white/10 hover:text-mist-100 disabled:opacity-40" aria-label="Close"><X size={18} /></button>
        </header>

        {phase === 'done' ? (
          <div className="flex-1 overflow-y-auto p-5">
            <div className="flex items-center gap-3 rounded-xl border border-good/25 bg-good/[0.06] p-4 text-sm text-good"><CheckCircle2 size={18} /> {result.ok} comment{result.ok === 1 ? '' : 's'} removed. Each one is logged in Moderation History.</div>
            {result.failed.length > 0 && (
              <div className="mt-4">
                <p className="mb-2 text-sm font-medium text-bad">{result.failed.length} could not be removed</p>
                <ul className="space-y-1.5">{result.failed.map((f) => <li key={f.comment_id} className="rounded-md bg-white/[0.04] px-3 py-2 text-xs"><p className="text-mist-200">{f.text}</p><p className="mt-0.5 text-bad">{f.error}</p></li>)}</ul>
              </div>
            )}
          </div>
        ) : (
          <>
            <div className="space-y-2 border-b border-white/[0.06] px-5 py-3 text-xs">
              <div className="flex flex-wrap gap-2">
                {Object.entries(byAction).map(([k, v]) => <span key={k} className="chip bg-white/[0.05] text-mist-200 ring-white/10">{v} × {k}</span>)}
              </div>
              {soft.length > 0 && (
                <div className="flex items-start gap-2 rounded-xl border border-warn/25 bg-warn/[0.06] px-3 py-2 text-warn">
                  <AlertTriangle size={14} className="mt-px shrink-0" />
                  <span className="flex-1">{soft.length} of these look like criticism, opinion or jokes rather than abuse. Removing honest feedback can hurt trust with your audience.</span>
                  <button onClick={keepSoft} className="shrink-0 font-semibold underline">Keep them</button>
                </div>
              )}
              {permanent && <p className="text-mist-400">Instagram deletions are permanent. YouTube rejections can usually be reviewed again in YouTube Studio.</p>}
            </div>

            <ul className="flex-1 divide-y divide-white/[0.05] overflow-y-auto">
              {items.length === 0 && <li className="p-8 text-center text-sm text-mist-400">Nothing left to remove.</li>}
              {items.map((c) => (
                <li key={c.id} className="fade-in flex gap-3 px-5 py-3 transition-colors hover:bg-white/[0.025]">
                  <div className="min-w-0 flex-1">
                    <p className="text-xs text-mist-400"><span className="font-medium text-mist-200">{handle(c.author_name)}</span> · {removeLabel(c.source)}</p>
                    <p className="mt-1 break-words text-sm text-mist-100">{c.text}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1"><CategoryBadge value={c.category} /><SeverityBadge value={c.severity} /><PlatformBadge platform={c.platform} /></div>
                  </div>
                  <button onClick={() => keep(c)} disabled={phase === 'running'} className="btn-secondary btn-sm h-fit shrink-0" title="Take this comment out of the removal list"><X size={13} /> Keep</button>
                </li>
              ))}
            </ul>

            {kept.length > 0 && (
              <details className="border-t border-white/[0.06] px-5 py-2 text-xs text-mist-400">
                <summary className="cursor-pointer py-1">{kept.length} kept (will not be removed)</summary>
                <ul className="mt-1 max-h-32 space-y-1 overflow-y-auto">
                  {kept.map((c) => <li key={c.id} className="flex items-center gap-2"><span className="flex-1 truncate">{c.text}</span><button onClick={() => undoKeep(c)} className="inline-flex items-center gap-1 link"><Undo2 size={12} /> Add back</button></li>)}
                </ul>
              </details>
            )}
          </>
        )}

        <footer className="border-t border-white/[0.06] px-5 py-4">
          {phase === 'running' && (
            <div className="mb-3"><div className="h-1.5 rounded-full bg-white/[0.07]"><div className="h-1.5 rounded-full bg-gradient-to-r from-accent-cyan via-accent-lavender to-accent-pink transition-all" style={{ width: `${(100 * progress) / Math.max(1, items.length)}%` }} /></div><p className="mt-1 text-xs text-mist-400">Removing {progress} / {items.length}…</p></div>
          )}
          {phase === 'done' ? (
            <button className="btn-primary w-full" onClick={onClose}>Done</button>
          ) : (
            <div className="flex gap-2">
              <button className="btn-ghost" onClick={onClose} disabled={phase === 'running'}>Cancel</button>
              <button className="btn-danger flex-1" onClick={run} disabled={phase === 'running' || items.length === 0}>
                {phase === 'running' ? <Spinner /> : <Trash2 size={15} />} Remove {items.length} comment{items.length === 1 ? '' : 's'}
              </button>
            </div>
          )}
        </footer>
      </aside>
    </div>
  )
}
