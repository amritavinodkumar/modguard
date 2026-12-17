import { useEffect, useState } from 'react'
import { AlertTriangle, ChevronDown, Copy, Repeat, Target, UserX, Users } from 'lucide-react'
import { Card, CategoryBadge, Empty, ErrorNote, Loading, PageHeader, PlatformBadge, SeverityBadge, Stat } from '../components/ui'
import ModeBanner from '../components/ModeBanner'
import { api } from '../lib/api'
import { fmtDate, handle } from '../lib/format'
import { useAuth } from '../context/AuthContext'

const LEVEL = { strong: 'bg-[#40201f] text-[#f08a7e] ring-[#6a2f2c]', moderate: 'bg-[#3a2e14] text-[#e8b851] ring-[#5c4719]', limited: 'bg-ink-700 text-mist-300 ring-ink-500' }

function Evidence({ items }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-2">
      <button onClick={() => setOpen(!open)} className="inline-flex items-center gap-1 text-xs text-accent-lavender hover:underline" aria-expanded={open}>
        {open ? 'Hide' : 'Show'} supporting evidence ({items.length}) <ChevronDown size={13} className={open ? 'rotate-180' : ''} />
      </button>
      {open && (
        <ul className="fade-in mt-2 space-y-1.5">
          {items.map((e) => (
            <li key={e.comment_id} className="rounded-md border border-ink-600/60 bg-ink-850 px-3 py-2 text-xs">
              <p className="text-mist-100">“{e.text}”</p>
              <p className="mt-1 flex flex-wrap items-center gap-2 text-mist-500">{handle(e.author)} · {e.post_title} · {fmtDate(e.published_at)} <CategoryBadge value={e.category} /><SeverityBadge value={e.severity} /></p>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function Intelligence() {
  const { user } = useAuth()
  const [d, setD] = useState(null), [err, setErr] = useState('')
  useEffect(() => { setD(null); api('/intelligence').then(setD).catch((e) => setErr(e.message)) }, [user?.active_mode])
  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!d) return <Loading />
  const s = d.summary
  return (
    <div className="fade-in">
      <PageHeader title="Harassment Intelligence" subtitle="Patterns across posts and accounts, with the evidence behind each one." />
      <ModeBanner />
      <div className="mb-4 flex gap-2 rounded-lg border border-ink-600/70 bg-ink-850 px-4 py-2.5 text-xs text-mist-300"><AlertTriangle size={15} className="shrink-0 text-[#e8b851]" />{d.disclaimer} Review the evidence before acting on any account.</div>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat label="Harmful comments" value={s.harmful_comments} icon={AlertTriangle} tone="red" />
        <Stat label="Repeat authors" value={s.repeat_authors} icon={Repeat} tone="amber" />
        <Stat label="Similar-abuse clusters" value={s.similar_clusters} icon={Copy} tone="violet" />
        <Stat label="Possible coordination" value={s.possible_coordination} icon={Users} tone="red" hint="Needs human review" />
        <Stat label="Suspicious behaviour" value={s.suspicious_accounts} icon={UserX} tone="blue" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card title="Repeated targeting" subtitle="Accounts with 2+ harmful comments. Evidence level reflects volume and spread, not intent." bodyClass="p-0">
          {d.repeat_authors.length === 0 ? <Empty title="No repeated harmful behaviour detected" /> : (
            <ul className="divide-y divide-ink-700">
              {d.repeat_authors.map((a) => (
                <li key={a.author_id} className="px-5 py-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium">{handle(a.author_name)}</span>
                    <span className={`chip ${LEVEL[a.evidence_level]}`}>{a.evidence_level} evidence</span>
                    <span className="ml-auto text-xs text-mist-400">{a.harmful_count} comments · {a.posts_affected} post(s)</span>
                  </div>
                  <p className="mt-1 text-sm text-mist-300">{a.summary}</p>
                  <div className="mt-1.5 flex flex-wrap gap-1">{a.categories.map((c) => <CategoryBadge key={c} value={c} />)}</div>
                  <Evidence items={a.evidence} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="space-y-4">
          <Card title="Possible coordinated activity" subtitle="3+ distinct accounts posting near-identical harmful text within 2 hours" bodyClass="p-0">
            {d.possible_coordination.length === 0 ? <Empty title="No signs of coordination">This requires several distinct accounts posting near-identical harmful text close together.</Empty> : (
              <ul className="divide-y divide-ink-700">
                {d.possible_coordination.map((c, i) => (
                  <li key={i} className="px-5 py-4">
                    <span className="chip bg-[#3a2e14] text-[#e8b851] ring-[#5c4719]">{c.assessment}</span>
                    <p className="mt-2 text-sm text-mist-100">“{c.example}”</p>
                    <p className="mt-1 text-xs text-mist-400">{c.reasoning}</p>
                    <Evidence items={c.evidence} />
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title="Similar abusive comments across posts" bodyClass="p-0">
            {d.similar_clusters.length === 0 ? <Empty title="No similar-abuse clusters" /> : (
              <ul className="divide-y divide-ink-700">
                {d.similar_clusters.map((c, i) => (
                  <li key={i} className="px-5 py-4">
                    <p className="text-sm text-mist-100">“{c.example}”</p>
                    <p className="mt-1 text-xs text-mist-400">{c.size} similar comments · {c.distinct_authors} account(s) · {c.posts_affected} post(s) · spread over {c.time_span_minutes >= 120 ? `${Math.round(c.time_span_minutes / 60)} h` : `${c.time_span_minutes} min`}</p>
                    <Evidence items={c.evidence} />
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <Card title="Suspicious commenting behaviour" subtitle="Bursts, duplicate text and repeated spam from one account" bodyClass="p-0">
          {d.suspicious_behaviour.length === 0 ? <Empty title="Nothing unusual detected" /> : (
            <ul className="divide-y divide-ink-700">
              {d.suspicious_behaviour.map((a) => (
                <li key={a.author_id} className="px-5 py-4">
                  <div className="flex items-center gap-2"><span className="font-medium">{handle(a.author_name)}</span><span className="ml-auto text-xs text-mist-400">{a.comment_count} comments</span></div>
                  <ul className="mt-1 list-inside list-disc text-sm text-mist-300">{a.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
                  <Evidence items={a.evidence} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Most targeted posts" bodyClass="p-0">
          {d.targeted_posts.length === 0 ? <Empty icon={Target} title="No posts with harmful comments" /> : (
            <div className="overflow-x-auto"><table className="w-full">
              <thead className="border-b border-ink-600/60"><tr><th className="table-head">Post</th><th className="table-head text-right">Harmful</th><th className="table-head text-right">Rate</th><th className="table-head text-right">Accounts</th></tr></thead>
              <tbody className="divide-y divide-ink-700">
                {d.targeted_posts.map((p) => (
                  <tr key={p.post_id}>
                    <td className="table-cell"><p className="max-w-[260px] truncate">{p.title}</p><PlatformBadge platform={p.platform} /></td>
                    <td className="table-cell text-right tabular-nums">{p.harmful} / {p.total}</td>
                    <td className="table-cell text-right"><span className="inline-flex items-center gap-2 tabular-nums"><span className="h-1.5 w-16 rounded-full bg-ink-600"><span className="block h-full rounded-full bg-[#e76624]" style={{ width: `${p.harmful_rate * 100}%` }} /></span>{Math.round(p.harmful_rate * 100)}%</span></td>
                    <td className="table-cell text-right tabular-nums">{p.distinct_harmful_authors}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </Card>
      </div>
    </div>
  )
}
