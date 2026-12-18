import { useEffect, useState } from 'react'
import { Plus, Save, X } from 'lucide-react'
import { Card, ErrorNote, Loading, PageHeader, Spinner, Toggle } from '../components/ui'
import { useToast } from '../components/Toast'
import { api } from '../lib/api'
import { CATEGORY_LABEL } from '../lib/format'

const FILTERABLE = ['harassment', 'hate_speech', 'threat', 'spam', 'profanity', 'sexual']
const ACTION_CATS = ['spam', 'harassment', 'hate_speech', 'profanity', 'sexual', 'blocked_term']

export default function Preferences() {
  const [p, setP] = useState(null), [err, setErr] = useState(''), [busy, setBusy] = useState(false), [term, setTerm] = useState(''), [dirty, setDirty] = useState(false)
  const [reanalyse, setReanalyse] = useState(true)
  const toast = useToast()
  useEffect(() => { api('/preferences').then(setP).catch((e) => setErr(e.message)) }, [])
  if (err && !p) return <ErrorNote>{err}</ErrorNote>
  if (!p) return <Loading />
  const upd = (patch) => { setP({ ...p, ...patch }); setDirty(true) }
  const addTerm = () => {
    const t = term.trim()
    if (!t) return
    if (t.length > 80) return toast('Terms must be 80 characters or fewer', 'error')
    if (p.blocked_terms.some((x) => x.toLowerCase() === t.toLowerCase())) return setTerm('')
    upd({ blocked_terms: [...p.blocked_terms, t] }); setTerm('')
  }
  const save = async () => {
    setBusy(true); setErr('')
    try {
      setP(await api('/preferences', { method: 'PUT', body: p })); setDirty(false)
      if (reanalyse) { const r = await api('/analyze', { method: 'POST', body: { limit: 5000 } }); toast(`Preferences saved and ${r.analyzed} comments re-evaluated`) } else toast('Preferences saved')
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  return (
    <div className={`stagger max-w-4xl ${dirty ? 'pb-24' : ''}`}>
      <PageHeader eyebrow="Configure" title="Creator Preferences" subtitle="Tune how MODGUARD evaluates comments for your community. Applied to every analysis."
        actions={<><label className="flex cursor-pointer items-center gap-2 text-xs text-mist-400"><input type="checkbox" className="accent-accent-lavender" checked={reanalyse} onChange={(e) => setReanalyse(e.target.checked)} />Re-evaluate existing comments</label><button className="btn-primary" onClick={save} disabled={busy || !dirty}>{busy ? <Spinner /> : <Save size={15} />} Save changes</button></>} />
      <ErrorNote>{err}</ErrorNote>
      <div className="space-y-4">
        <Card title="Moderation strictness" subtitle="How aggressively borderline content is flagged">
          <div className="grid gap-3 sm:grid-cols-3">
            {[['relaxed', 'Relaxed', 'Only clear abuse is flagged. Low-confidence spam and casual profanity pass.'], ['balanced', 'Balanced', 'Recommended. Flags harassment, threats and spam; criticism stays visible.'], ['strict', 'Strict', 'Also flags casual profanity, harsh sarcasm and borderline negativity.']].map(([k, l, d]) => (
              <button key={k} onClick={() => upd({ strictness: k })} className={`relative overflow-hidden rounded-2xl border p-4 text-left transition-all duration-300 ${p.strictness === k ? 'border-accent-lavender/60 bg-gradient-to-br from-accent-cyan/[0.12] via-accent-lavender/[0.12] to-accent-pink/[0.10] shadow-glow' : 'border-white/10 hover:-translate-y-0.5 hover:border-white/20 hover:bg-white/[0.04]'}`} aria-pressed={p.strictness === k}>
                <p className="text-sm font-semibold">{l}</p><p className="mt-1 text-xs text-mist-400">{d}</p>
              </button>
            ))}
          </div>
        </Card>
        <Card title="Categories to filter" subtitle="Unselected categories are still labelled, but recommended for approval. Threats always need review.">
          <div className="grid gap-2 sm:grid-cols-3">
            {FILTERABLE.map((c) => (
              <label key={c} className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-white/10 px-3 py-2.5 text-sm transition hover:border-accent-lavender/30 hover:bg-white/[0.04]">
                <input type="checkbox" className="h-4 w-4 accent-accent-lavender" checked={p.filtered_categories.includes(c)} disabled={c === 'threat'}
                  onChange={(e) => upd({ filtered_categories: e.target.checked ? [...p.filtered_categories, c] : p.filtered_categories.filter((x) => x !== c) })} />
                {CATEGORY_LABEL[c]}{c === 'threat' && <span className="text-[10px] text-mist-500">(always)</span>}
              </label>
            ))}
          </div>
        </Card>
        <Card title="Tone & feedback">
          <div className="divide-y divide-white/[0.05]">
            <Toggle label="Allow constructive criticism" description="Specific feedback (e.g. “your audio is too quiet”) is recommended for approval. Turn off to review it manually." checked={p.allow_criticism} onChange={(v) => upd({ allow_criticism: v })} />
            <Toggle label="Allow sarcasm" description="Sarcastic comments without direct abuse are approved. Turn off to queue them for review." checked={p.allow_sarcasm} onChange={(v) => upd({ allow_sarcasm: v })} />
          </div>
        </Card>
        <Card title="Custom blocked words & phrases" subtitle="Matched as whole words, case-insensitive. Comments containing them are flagged as “Blocked term”.">
          <div className="flex gap-2">
            <input className="input rounded-full px-4" placeholder="Add a word or phrase…" value={term} onChange={(e) => setTerm(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addTerm())} maxLength={80} aria-label="Blocked term" />
            <button className="btn-secondary" onClick={addTerm}><Plus size={15} /> Add</button>
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {p.blocked_terms.length === 0 && <p className="text-xs text-mist-500">No custom terms yet.</p>}
            {p.blocked_terms.map((t) => (
              <span key={t} className="chip fade-in bg-accent-lavender/10 py-1 text-mist-100 ring-accent-lavender/30">{t}<button onClick={() => upd({ blocked_terms: p.blocked_terms.filter((x) => x !== t) })} aria-label={`Remove ${t}`} className="text-mist-400 hover:text-mist-100"><X size={12} /></button></span>
            ))}
          </div>
        </Card>
        <Card title="Preferred actions" subtitle="What MODGUARD should recommend for each category. You still confirm every action.">
          <div className="grid gap-3 sm:grid-cols-2">
            {ACTION_CATS.map((c) => (
              <div key={c} className="flex items-center justify-between gap-3 rounded-xl border border-white/10 px-3 py-2 transition hover:border-white/20">
                <span className="text-sm">{CATEGORY_LABEL[c]}</span>
                <select className="input w-auto cursor-pointer rounded-full py-1 text-xs" value={p.preferred_actions[c] || 'review'} onChange={(e) => upd({ preferred_actions: { ...p.preferred_actions, [c]: e.target.value } })} aria-label={`Action for ${CATEGORY_LABEL[c]}`}>
                  <option value="review">Review manually</option><option value="hide">Hide</option><option value="reject">Reject / delete</option><option value="approve">Approve</option>
                </select>
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-mist-500">Threats are always sent to manual review, regardless of this setting.</p>
        </Card>
        <Card title="Manual review" subtitle="Which comments should be marked as requiring your review">
          <div className="space-y-2">
            {[['flagged', 'Every flagged comment', 'Anything the AI recommends hiding, rejecting or reviewing.'], ['high_only', 'High-severity only', 'Only high/critical items and explicit “review” recommendations.'], ['minimal', 'Minimal', 'Only threats and low-confidence classifications.']].map(([k, l, d]) => (
              <label key={k} className="flex cursor-pointer items-start gap-3 rounded-xl border border-white/10 px-3 py-2.5 transition hover:border-accent-lavender/30 hover:bg-white/[0.04]">
                <input type="radio" name="mr" className="mt-1 accent-accent-lavender" checked={p.manual_review === k} onChange={() => upd({ manual_review: k })} />
                <span><span className="block text-sm font-medium">{l}</span><span className="text-xs text-mist-400">{d}</span></span>
              </label>
            ))}
          </div>
        </Card>
      </div>
      {dirty && (
        <div className="fade-in fixed inset-x-0 bottom-4 z-30 flex justify-center px-4 lg:pl-64">
          <div className="card flex w-full max-w-xl items-center justify-between gap-3 px-4 py-3 shadow-card">
            <p className="text-sm text-mist-200">You have unsaved changes.</p>
            <button className="btn-primary btn-sm" onClick={save} disabled={busy}>{busy ? <Spinner /> : <Save size={14} />} Save changes</button>
          </div>
        </div>
      )}
    </div>
  )
}
