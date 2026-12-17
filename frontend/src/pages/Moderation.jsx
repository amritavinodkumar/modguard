import { useCallback, useEffect, useMemo, useState } from 'react'
import { Search, ShieldCheck, Check, EyeOff, Trash2, XCircle, PauseCircle, Sparkles, ListX } from 'lucide-react'
import { Card, Empty, ErrorNote, Loading, PageHeader, Select, Spinner } from '../components/ui'
import CommentCard from '../components/CommentCard'
import ActionConfirm from '../components/ActionConfirm'
import BulkRemoveTray from '../components/BulkRemoveTray'
import { useToast } from '../components/Toast'
import ModeBanner from '../components/ModeBanner'
import { api, qs } from '../lib/api'
import { CATEGORY_LABEL } from '../lib/format'
import { useAuth } from '../context/AuthContext'

const opt = (label, value) => ({ label, value })

export default function Moderation() {
  const { user } = useAuth()
  const [view, setView] = useState('queue')
  const [f, setF] = useState({ sentiment: '', category: '', severity: '', platform: '', search: '' })
  const [search, setSearch] = useState('')
  const [data, setData] = useState(null)
  const [err, setErr] = useState('')
  const [sel, setSel] = useState(new Set())
  const [pending, setPending] = useState(null)
  const [limit, setLimit] = useState(50)
  const [tray, setTray] = useState(null)
  const [loadingPreset, setLoadingPreset] = useState('')
  const toast = useToast()

  // Quick-select: fetch every pending comment matching a preset, then open the review tray
  const PRESETS = {
    harmful: { label: 'All harmful', params: { category: 'harassment,hate_speech,threat,sexual,profanity,blocked_term' }, title: 'Harassment, hate, threats, sexual content, profanity and blocked terms' },
    spam: { label: 'All spam', params: { category: 'spam' }, title: 'Comments classified as spam' },
    negative: { label: 'All negative', params: { sentiment: 'negative' }, title: 'Every comment with negative sentiment, including criticism. Review carefully.' },
  }
  const openPreset = async (key) => {
    setLoadingPreset(key)
    try {
      const d = await api(`/comments${qs({ ...PRESETS[key].params, platform: f.platform, status: 'pending', limit: 500, sort: 'risk' })}`)
      if (!d.items.length) toast('No pending comments match that selection', 'info')
      else setTray({ items: d.items, title: `${PRESETS[key].label}: ${PRESETS[key].title}` })
    } catch (e) { toast(e.message, 'error') } finally { setLoadingPreset('') }
  }

  useEffect(() => { const t = setTimeout(() => setF((x) => ({ ...x, search })), 300); return () => clearTimeout(t) }, [search])

  const load = useCallback(() => {
    setErr('')
    const params = { ...f, limit, sort: 'risk' }
    if (view === 'queue') params.queue = true
    if (view === 'flagged') params.flagged = true
    if (view === 'decided') params.status = 'approved,hidden,held,rejected,deleted'
    api(`/comments${qs(params)}`).then((d) => { setData(d); setSel(new Set()) }).catch((e) => setErr(e.message))
  }, [f, view, limit])
  useEffect(load, [load, user?.active_mode])

  const items = useMemo(() => data?.items || [], [data])
  const selected = items.filter((c) => sel.has(c.id))
  const toggle = (id) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n })
  const allSel = items.length > 0 && items.every((c) => sel.has(c.id))
  const bulkCaps = (a) => selected.length > 0 && selected.every((c) => c.status === 'pending' && (a === 'approve' || c.capabilities?.[a]))

  const applyRecommended = () => {
    const groups = {}
    selected.filter((c) => c.status === 'pending' && c.recommended_action !== 'review').forEach((c) => {
      const a = c.recommended_action === 'reject' && !c.capabilities.reject ? (c.capabilities.delete ? 'delete' : 'hide') : c.recommended_action
      ;(groups[a] = groups[a] || []).push(c)
    })
    const first = Object.entries(groups)[0]
    if (first) setPending({ action: first[0], comments: first[1] })
  }

  return (
    <div className="fade-in">
      <PageHeader title="Moderation Centre" subtitle="AI recommends. You decide. Every action requires confirmation." />
      <ModeBanner empty={data && data.total === 0 && view === 'all'} />

      <div className="mb-4 flex flex-wrap items-center gap-1 rounded-lg border border-ink-600/70 bg-ink-850 p-1 text-sm w-fit">
        {[['queue', 'Review queue'], ['flagged', 'All flagged'], ['decided', 'Decided'], ['all', 'All comments']].map(([k, l]) => (
          <button key={k} onClick={() => setView(k)} className={`rounded-md px-3 py-1.5 font-medium transition-colors ${view === k ? 'bg-accent-lavender/15 text-mist-100 shadow-soft' : 'text-mist-400 hover:text-mist-100'}`}>{l}</button>
        ))}
      </div>

      <div className="card mb-4 flex flex-wrap items-center gap-2 px-4 py-3">
        <ListX size={16} className="text-accent-lavender" />
        <span className="mr-1 text-sm font-medium">Bulk remove</span>
        <span className="hidden text-xs text-mist-400 md:inline">Pick a group, review it, drop any you want to keep, then remove the rest in one click.</span>
        <div className="ml-auto flex flex-wrap gap-1.5">
          {Object.entries(PRESETS).map(([k, p]) => (
            <button key={k} className="btn-secondary px-2.5 py-1.5 text-xs" onClick={() => openPreset(k)} disabled={!!loadingPreset}>
              {loadingPreset === k && <Spinner size={12} />}{p.label}
            </button>
          ))}
        </div>
      </div>

      <Card bodyClass="p-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-ink-600/60 px-4 py-3">
          <div className="relative min-w-[200px] flex-1">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-mist-500" />
            <input className="input py-1.5 pl-9" placeholder="Search comment text or author…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search comments" />
          </div>
          <Select aria-label="Sentiment" value={f.sentiment} onChange={(v) => setF({ ...f, sentiment: v })} options={[opt('All sentiment', ''), opt('Positive', 'positive'), opt('Neutral', 'neutral'), opt('Negative', 'negative')]} />
          <Select aria-label="Category" value={f.category} onChange={(v) => setF({ ...f, category: v })} options={[opt('All categories', ''), ...Object.entries(CATEGORY_LABEL).map(([k, l]) => opt(l, k))]} />
          <Select aria-label="Severity" value={f.severity} onChange={(v) => setF({ ...f, severity: v })} options={[opt('All severity', ''), opt('Critical', 'critical'), opt('High', 'high'), opt('Medium', 'medium'), opt('Low', 'low'), opt('None', 'none')]} />
          <Select aria-label="Platform" value={f.platform} onChange={(v) => setF({ ...f, platform: v })} options={[opt('All platforms', ''), opt('Instagram', 'instagram'), opt('YouTube', 'youtube'), opt('Other', 'other')]} />
        </div>

        <div className="flex flex-wrap items-center gap-2 border-b border-ink-600/60 bg-ink-850/60 px-4 py-2.5 text-sm">
          <label className="flex items-center gap-2 text-mist-300">
            <input type="checkbox" className="h-4 w-4 accent-[#b8b0ff]" checked={allSel} onChange={() => setSel(allSel ? new Set() : new Set(items.map((c) => c.id)))} aria-label="Select all" />
            {sel.size ? `${sel.size} selected` : `${data?.total ?? 0} comments`}
          </label>
          {sel.size > 0 && (
            <div className="ml-auto flex flex-wrap gap-1.5">
              <button className="btn-danger px-2.5 py-1 text-xs" onClick={() => setTray({ items: selected.filter((c) => c.status === 'pending'), title: 'Your selected comments' })} disabled={!selected.some((c) => c.status === 'pending')}><ListX size={13} /> Review & remove selected</button>
              <button className="btn-secondary px-2.5 py-1 text-xs" onClick={applyRecommended}><Sparkles size={13} /> Apply AI suggestion</button>
              {[['approve', Check], ['hide', EyeOff], ['hold', PauseCircle], ['reject', XCircle], ['delete', Trash2]].map(([a, I]) => (
                <button key={a} disabled={!bulkCaps(a)} className={`${a === 'delete' || a === 'reject' ? 'btn border border-[#6a2f2c] text-[#f08a7e] hover:bg-[#40201f]' : 'btn-secondary'} px-2.5 py-1 text-xs capitalize`} onClick={() => setPending({ action: a, comments: selected })} title={bulkCaps(a) ? '' : 'Not supported for every selected comment (or already decided)'}>
                  <I size={13} /> {a}
                </button>
              ))}
            </div>
          )}
        </div>

        <ErrorNote>{err}</ErrorNote>
        {!data ? <Loading /> : items.length === 0 ? (
          <Empty icon={ShieldCheck} title={view === 'queue' ? 'Review queue is clear' : 'No comments match these filters'}>
            {view === 'queue' ? 'All flagged comments have a decision. New flagged comments will appear here after analysis.' : 'Try changing the filters.'}
          </Empty>
        ) : (
          <div>{items.map((c) => <CommentCard key={c.id} c={c} selected={sel.has(c.id)} onSelect={toggle} onAction={(action, comments) => setPending({ action, comments })} />)}</div>
        )}
        {data && data.total > items.length && (
          <div className="border-t border-ink-600/60 p-3 text-center"><button className="btn-ghost text-xs" onClick={() => setLimit(limit + 50)}>Load more ({data.total - items.length} remaining)</button></div>
        )}
      </Card>
      <ActionConfirm pending={pending} onClose={() => setPending(null)} onDone={load} />
      {tray && <BulkRemoveTray initial={tray.items} title={tray.title} onClose={() => setTray(null)} onDone={load} />}
    </div>
  )
}
