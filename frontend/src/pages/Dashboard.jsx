import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageSquareText, ShieldAlert, Ban, Eye, ArrowRight, RefreshCw } from 'lucide-react'
import { Card, CategoryBadge, Empty, HealthRing, Loading, PageHeader, PlatformBadge, Stat, ErrorNote } from '../components/ui'
import { HBar, SentimentDonut } from '../components/charts'
import ModeBanner from '../components/ModeBanner'
import { api } from '../lib/api'
import { ACTION_LABEL, CATEGORY_LABEL, fmtDate, handle } from '../lib/format'
import { useAuth } from '../context/AuthContext'

export default function Dashboard() {
  const { user } = useAuth()
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const load = () => { setErr(''); api('/dashboard').then(setD).catch((e) => setErr(e.message)) }
  useEffect(load, [user?.active_mode])

  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!d) return <Loading />
  const t = d.totals
  const empty = t.comments === 0

  return (
    <div className="fade-in">
      <PageHeader title={`Good to see you, ${user.name.split(' ')[0]}`} subtitle="Overview of comment activity, risks and moderation across your community."
        actions={<><button onClick={load} className="btn-ghost" aria-label="Refresh"><RefreshCw size={15} /> Refresh</button><Link to="/moderation" className="btn-primary">Open moderation queue <ArrowRight size={15} /></Link></>} />
      <ModeBanner empty={empty} />

      {empty ? (
        <Card><Empty title="No comments analysed yet" action={<div className="flex gap-2"><Link to="/analysis" className="btn-primary">Analyse comments</Link><Link to="/datasets" className="btn-secondary">Upload a dataset</Link></div>}>
          {user.active_mode === 'live' ? 'Connect Instagram or YouTube and fetch comments from a post to get started.' : 'Load the sample comments or upload a CSV/JSON dataset to see MODGUARD in action.'}
        </Empty></Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Comments analysed" value={t.analyzed.toLocaleString()} hint={`${t.posts} posts · ${t.comments - t.analyzed} pending analysis`} icon={MessageSquareText} />
            <Stat label="Harassment detected" value={t.harassment} hint="Harassment, hate speech & threats" icon={ShieldAlert} tone="red" />
            <Stat label="Spam detected" value={t.spam} hint="Links, scams, self-promotion" icon={Ban} tone="amber" />
            <Stat label="Needs your review" value={t.needs_review} hint="Flagged and awaiting a decision" icon={Eye} tone="violet" />
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <Card title="Community health" subtitle="0–100 score from sentiment, harm and spam rates">
              <div className="flex flex-col items-center gap-4 sm:flex-row lg:flex-col xl:flex-row">
                <HealthRing score={d.health_score} />
                <div className="w-full flex-1 space-y-2.5 text-sm">
                  {d.platforms.map((p) => (
                    <div key={p.platform} className="flex items-center justify-between gap-2 rounded-lg bg-ink-850 px-3 py-2">
                      <PlatformBadge platform={p.platform} />
                      <span className="text-xs text-mist-400">{p.total} comments</span>
                      <span className="font-semibold tabular-nums">{p.health}</span>
                    </div>
                  ))}
                </div>
              </div>
            </Card>
            <Card title="Sentiment distribution" subtitle="Negative ≠ harmful: criticism stays visible"><SentimentDonut data={d.sentiment} /></Card>
            <Card title="Comment categories"><HBar data={d.categories} height={Math.max(180, d.categories.length * 26)} nameFormatter={(v) => CATEGORY_LABEL[v] || v} /></Card>
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-5">
            <Card title="Recent posts" className="xl:col-span-3" bodyClass="p-0" action={<Link to="/analysis" className="text-xs text-accent-lavender hover:underline">Analyse a post</Link>}>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="border-b border-ink-600/60"><tr><th className="table-head">Post</th><th className="table-head text-right">Comments</th><th className="table-head text-right">Harmful</th><th className="table-head text-right">Spam</th><th className="table-head text-right">Health</th></tr></thead>
                  <tbody className="divide-y divide-ink-700">
                    {d.recent_posts.map((p) => (
                      <tr key={p.id} className="hover:bg-ink-850/60">
                        <td className="table-cell"><p className="max-w-[320px] truncate font-medium text-mist-100">{p.title}</p><div className="mt-1"><PlatformBadge platform={p.platform} source={p.source} /></div></td>
                        <td className="table-cell text-right tabular-nums">{p.comments}</td>
                        <td className="table-cell text-right tabular-nums text-[#f08a7e]">{p.harmful}</td>
                        <td className="table-cell text-right tabular-nums text-[#e8b851]">{p.spam}</td>
                        <td className="table-cell text-right font-semibold tabular-nums">{p.health ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card title="Recent moderation activity" className="xl:col-span-2" bodyClass="p-0" action={<Link to="/history" className="text-xs text-accent-lavender hover:underline">View history</Link>}>
              {d.recent_actions.length ? (
                <ul className="divide-y divide-ink-700">
                  {d.recent_actions.map((a) => (
                    <li key={a.id} className="px-5 py-3">
                      <div className="flex items-center gap-2 text-xs">
                        <span className="font-semibold text-mist-100">{ACTION_LABEL[a.action] || a.action}</span>
                        <CategoryBadge value={a.category} />
                        <span className="ml-auto text-mist-500">{fmtDate(a.created_at)}</span>
                      </div>
                      <p className="mt-1 truncate text-sm text-mist-300">“{a.comment_text}”</p>
                      <p className="mt-0.5 text-[11px] text-mist-500">{handle(a.author)} · {a.execution === 'platform' ? `applied on ${a.platform}` : a.execution === 'failed' ? 'platform call failed' : 'applied in MODGUARD only'}</p>
                    </li>
                  ))}
                </ul>
              ) : <Empty title="No moderation decisions yet">Decisions you make in the Moderation Centre appear here.</Empty>}
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
