import { useEffect, useState } from 'react'
import { Card, Empty, ErrorNote, HealthRing, Loading, PageHeader, PlatformBadge } from '../components/ui'
import { GroupedBar, SentimentDonut, TrendLines } from '../components/charts'
import ModeBanner from '../components/ModeBanner'
import { api } from '../lib/api'
import { fmtShortDate, titleCase } from '../lib/format'
import { useAuth } from '../context/AuthContext'

export default function Health() {
  const { user } = useAuth()
  const [d, setD] = useState(null), [err, setErr] = useState('')
  useEffect(() => { setD(null); api('/analytics/health').then(setD).catch((e) => setErr(e.message)) }, [user?.active_mode])
  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!d) return <Loading />
  const total = d.sentiment.reduce((s, x) => s + x.value, 0)
  const cvh = d.criticism_vs_harassment
  const actionKeys = [...new Set(d.moderation_history.flatMap((r) => Object.keys(r).filter((k) => k !== 'date')))].slice(0, 5)

  return (
    <div className="fade-in">
      <PageHeader title="Community Health Analytics" subtitle="How your community feels, what is changing, and where risk concentrates." />
      <ModeBanner empty={!total} />
      {!total ? <Card><Empty title="No analysed comments yet">Analyse comments to populate community health analytics.</Empty></Card> : (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Community health score">
              <div className="flex items-center gap-6"><HealthRing score={d.health_score} size={132} />
                <p className="text-xs leading-relaxed text-mist-400">Starts at 75. Rises with positive sentiment; falls with negative sentiment, harmful comments (extra weight for high/critical severity) and spam. Criticism is not penalised as harm.</p>
              </div>
            </Card>
            <Card title="Sentiment"><SentimentDonut data={d.sentiment} /></Card>
            <Card title="Criticism vs harassment" subtitle="MODGUARD keeps honest feedback separate from abuse">
              <div className="space-y-4 pt-1">
                {[['Constructive criticism', cvh.criticism, '#338ced'], ['Negative opinion', cvh.negative_opinion, '#6b7894'], ['Harassment, hate & threats', cvh.harassment, '#eb6263']].map(([l, v, c]) => (
                  <div key={l}>
                    <div className="mb-1 flex justify-between text-sm"><span className="text-mist-300">{l}</span><span className="tabular-nums">{v}</span></div>
                    <div className="h-2 rounded-full bg-ink-700"><div className="h-2 rounded-full" style={{ width: `${(100 * v) / Math.max(1, cvh.criticism + cvh.negative_opinion + cvh.harassment)}%`, background: c }} /></div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
          <Card title="Sentiment trend" subtitle="Daily comment sentiment (by comment publish date)"><TrendLines data={d.trend} keys={['positive', 'neutral', 'negative']} colors={['#00a888', '#7584a0', '#eb6263']} xFormatter={fmtShortDate} /></Card>
          <Card title="Harassment & spam trend"><TrendLines data={d.trend} keys={['harmful', 'spam']} colors={['#e76624', '#d28e05']} xFormatter={fmtShortDate} height={240} /></Card>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Post-wise comparison" subtitle="Top posts by comment volume"><GroupedBar data={d.posts} xKey="title" keys={['positive', 'negative', 'harmful', 'spam']} colors={['#00a888', '#338ced', '#e76624', '#d28e05']} xFormatter={(v) => (v.length > 14 ? v.slice(0, 13) + '…' : v)} /></Card>
            <Card title="Platform comparison" bodyClass="p-0">
              <div className="overflow-x-auto"><table className="w-full text-sm [&_td]:px-3 [&_th]:px-3">
                <thead className="border-b border-ink-600/60"><tr>{['Platform', 'Comments', 'Positive', 'Negative', 'Harmful', 'Spam', 'Health'].map((h) => <th key={h} className="table-head">{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-ink-700">
                  {d.platforms.map((p) => (
                    <tr key={p.platform}><td className="table-cell"><PlatformBadge platform={p.platform} /></td><td className="table-cell tabular-nums">{p.total}</td><td className="table-cell tabular-nums">{p.positive_pct}%</td><td className="table-cell tabular-nums">{p.negative_pct}%</td><td className="table-cell tabular-nums">{p.harmful_pct}%</td><td className="table-cell tabular-nums">{p.spam_pct}%</td><td className="table-cell font-semibold tabular-nums">{p.health}</td></tr>
                  ))}
                </tbody>
              </table></div>
              <div className="border-t border-ink-600/60 p-5">
                <p className="mb-2 text-xs font-medium text-mist-400">Severity of flagged comments</p>
                <div className="grid grid-cols-4 gap-2">{d.severity.map((s) => <div key={s.name} className="rounded-lg bg-ink-850 px-3 py-2"><p className="text-[11px] text-mist-400">{titleCase(s.name)}</p><p className="text-lg font-semibold tabular-nums">{s.value}</p></div>)}</div>
              </div>
            </Card>
          </div>
          <Card title="Historical moderation activity" subtitle="Decisions per day">
            {d.moderation_history.length ? <GroupedBar data={d.moderation_history} xKey="date" keys={actionKeys} xFormatter={fmtShortDate} height={240} /> : <Empty title="No moderation decisions yet" />}
          </Card>
        </div>
      )}
    </div>
  )
}
