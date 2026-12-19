import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageSquareText, ShieldAlert, Ban, Eye, ArrowRight, Link2, Sparkles, Activity, PieChart as PieIcon, LayoutList } from 'lucide-react'
import { Card, CategoryBadge, Empty, HealthRing, Loading, PageHeader, PlatformBadge, Stat, ErrorNote, LiveDot, RevealText } from '../components/ui'
import { HBar, SentimentDonut } from '../components/charts'
import { api } from '../lib/api'
import { ACTION_LABEL, CATEGORY_LABEL, fmtDate, handle, PLATFORM_NAME, timeAgo } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import { useSync } from '../context/SyncContext'

const greeting = () => { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening' }

export default function Dashboard() {
  const { user } = useAuth()
  const { version, hasAccounts, lastSync, syncing } = useSync()
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const load = useCallback(() => { setErr(''); api('/dashboard').then(setD).catch((e) => setErr(e.message)) }, [])
  useEffect(load, [load, version])

  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!d) return <Loading />
  const t = d.totals
  const empty = t.comments === 0

  return (
    <div className="stagger space-y-5">
      <PageHeader eyebrow={<span className="flex items-center gap-2"><LiveDot state={hasAccounts ? (syncing ? 'busy' : 'on') : 'off'} /> {hasAccounts ? `Live · updated ${timeAgo(lastSync)}` : 'No account connected'}</span>}
        title={<><RevealText text={`${greeting()},`} /> <span className="reveal-word text-gradient" style={{ animationDelay: '.18s' }}>{user.name.split(' ')[0]}</span></>}
        subtitle="What's happening in your comment sections right now: risks, sentiment and the decisions waiting for you."
        actions={<Link to="/moderation" className="btn-cta">Open moderation queue <span className="cta-chip"><ArrowRight size={15} /></span></Link>} />

      {empty ? (
        <Card>
          {hasAccounts ? (
            <Empty icon={Sparkles} title="Nothing analysed yet" action={<Link to="/analysis" className="btn-cta">Choose a post to analyse <span className="cta-chip"><ArrowRight size={15} /></span></Link>}>
              Pick a post or video in Post Analysis and press Analyse. MODGUARD then keeps that post up to date and shows the results here.
            </Empty>
          ) : (
            <Empty icon={Link2} title="Connect your YouTube or Instagram" action={<Link to="/accounts" className="btn-primary"><Link2 size={15} /> Connect an account</Link>}>
              MODGUARD reads comments through the official platform APIs. Once connected, new comments are pulled in and analysed automatically.
            </Empty>
          )}
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Comments analysed" value={t.analyzed} hint={`${t.posts} post${t.posts === 1 ? '' : 's'}${t.comments - t.analyzed ? ` · ${t.comments - t.analyzed} awaiting analysis` : ''}`} icon={MessageSquareText} tone="cyan" />
            <Stat label="Harassment detected" value={t.harassment} hint="Harassment, hate speech & threats" icon={ShieldAlert} tone="pink" />
            <Stat label="Spam detected" value={t.spam} hint="Links, scams, self-promotion" icon={Ban} tone="amber" />
            <Stat label="Needs your review" value={t.needs_review} hint="Flagged and awaiting a decision" icon={Eye} tone="lavender" featured attention={t.needs_review > 0} />
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Community health" subtitle="0–100 from sentiment, harm and spam rates" icon={Activity}>
              <div className="flex flex-col items-center gap-5 sm:flex-row lg:flex-col 2xl:flex-row">
                <HealthRing score={d.health_score} />
                <div className="w-full min-w-0 flex-1 space-y-2">
                  {d.platforms.map((p) => (
                    <div key={p.platform} className="panel flex items-center justify-between gap-2 px-3 py-2.5 transition hover:border-white/15">
                      <PlatformBadge platform={p.platform} />
                      <span className="whitespace-nowrap text-xs text-mist-400">{p.total} comments</span>
                      <span className="font-semibold tabular-nums">{p.health}</span>
                    </div>
                  ))}
                </div>
              </div>
            </Card>
            <Card title="Sentiment" subtitle="Negative ≠ harmful: criticism stays visible" icon={PieIcon}><SentimentDonut data={d.sentiment} /></Card>
            <Card title="Comment categories" icon={LayoutList}><HBar data={d.categories} height={Math.max(180, d.categories.length * 26)} nameFormatter={(v) => CATEGORY_LABEL[v] || v} /></Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-5">
            <Card title="Recent posts" className="xl:col-span-3" bodyClass="p-0" action={<Link to="/analysis" className="link text-xs">Analyse a post →</Link>}>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="border-b border-white/[0.06]"><tr><th className="table-head">Post</th><th className="table-head text-right">Comments</th><th className="table-head text-right">Harmful</th><th className="table-head text-right">Spam</th><th className="table-head text-right">Health</th></tr></thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {d.recent_posts.map((p) => (
                      <tr key={p.id} className="row-hover">
                        <td className="table-cell"><p className="max-w-[320px] truncate font-medium text-mist-100">{p.title}</p><div className="mt-1.5"><PlatformBadge platform={p.platform} /></div></td>
                        <td className="table-cell text-right tabular-nums">{p.comments}</td>
                        <td className="table-cell text-right tabular-nums text-accent-pink">{p.harmful}</td>
                        <td className="table-cell text-right tabular-nums text-warn">{p.spam}</td>
                        <td className="table-cell text-right font-semibold tabular-nums">{p.health ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card title="Recent moderation activity" className="xl:col-span-2" bodyClass="p-0" action={<Link to="/history" className="link text-xs">View history →</Link>}>
              {d.recent_actions.length ? (
                <ul className="divide-y divide-white/[0.05]">
                  {d.recent_actions.map((a) => (
                    <li key={a.id} className="row-hover px-5 py-3.5">
                      <div className="flex items-center gap-2 text-xs">
                        <span className="font-semibold text-mist-100">{ACTION_LABEL[a.action] || a.action}</span>
                        <CategoryBadge value={a.category} />
                        <span className="ml-auto text-mist-500">{fmtDate(a.created_at)}</span>
                      </div>
                      <p className="mt-1 truncate text-sm text-mist-300">“{a.comment_text}”</p>
                      <p className="mt-0.5 text-[11px] text-mist-500">{handle(a.author)} · {a.execution === 'platform' ? `applied on ${PLATFORM_NAME[a.platform] || a.platform}` : a.execution === 'failed' ? 'platform call failed' : 'applied in MODGUARD only'}</p>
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
