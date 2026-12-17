import { useEffect, useState } from 'react'
import { Card, CountUp, Empty, ErrorNote, HealthRing, Loading, PageHeader, PlatformBadge } from '../components/ui'
import { GroupedBar, SentimentDonut, TrendLines } from '../components/charts'
import { api } from '../lib/api'
import { RISK_COLORS as R, SENTIMENT_COLORS as SC, fmtShortDate, titleCase } from '../lib/format'
import { useSync } from '../context/SyncContext'

export default function Health() {
  const { version } = useSync()
  const [d, setD] = useState(null), [err, setErr] = useState('')
  useEffect(() => { setD(null); api('/analytics/health').then(setD).catch((e) => setErr(e.message)) }, [version])
  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!d) return <Loading />
  const total = d.sentiment.reduce((s, x) => s + x.value, 0)
  const cvh = d.criticism_vs_harassment
  const actionKeys = [...new Set(d.moderation_history.flatMap((r) => Object.keys(r).filter((k) => k !== 'date')))].slice(0, 4)

  return (
    <div className="stagger">
      <PageHeader eyebrow="Analytics" title="Community Health Analytics" subtitle="How your community feels, what is changing, and where risk concentrates." />
      {!total ? <Card><Empty title="No analysed comments yet">Once comments from your connected accounts are synced and analysed, health trends appear here.</Empty></Card> : (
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
                {[['Constructive criticism', cvh.criticism, R.criticism], ['Negative opinion', cvh.negative_opinion, R.negative], ['Harassment, hate & threats', cvh.harassment, R.harmful]].map(([l, v, c]) => (
                  <div key={l}>
                    <div className="mb-1 flex justify-between text-sm"><span className="text-mist-300">{l}</span><span className="tabular-nums">{v}</span></div>
                    <div className="h-2 rounded-full bg-white/[0.05]"><div className="h-2 rounded-full transition-[width] duration-1000 ease-out" style={{ boxShadow: `0 0 12px ${c}80`,  width: `${(100 * v) / Math.max(1, cvh.criticism + cvh.negative_opinion + cvh.harassment)}%`, background: c }} /></div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
          <Card title="Sentiment trend" subtitle="Daily comment sentiment (by comment publish date)"><TrendLines data={d.trend} keys={['positive', 'neutral', 'negative']} colors={[SC.positive, SC.neutral, SC.negative]} xFormatter={fmtShortDate} /></Card>
          <Card title="Harassment & spam trend"><TrendLines data={d.trend} keys={['harmful', 'spam']} colors={[R.harmful, R.spam]} xFormatter={fmtShortDate} height={240} /></Card>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Post-wise comparison" subtitle="Top posts by comment volume"><GroupedBar data={d.posts} xKey="title" keys={['positive', 'negative', 'harmful', 'spam']} colors={[R.positive, R.negative, R.harmful, R.spam]} xFormatter={(v) => (v.length > 14 ? v.slice(0, 13) + '…' : v)} /></Card>
            <Card title="Platform comparison" bodyClass="p-0">
              <div className="overflow-x-auto"><table className="w-full text-sm [&_td]:px-2.5 [&_th]:px-2.5 [&_th]:tracking-wider">
                <thead className="border-b border-white/[0.06]"><tr>{['Platform', 'Comments', 'Positive', 'Negative', 'Harmful', 'Spam', 'Health'].map((h) => <th key={h} className="table-head">{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {d.platforms.map((p) => (
                    <tr key={p.platform} className="row-hover"><td className="table-cell"><PlatformBadge platform={p.platform} /></td><td className="table-cell tabular-nums">{p.total}</td><td className="table-cell tabular-nums">{p.positive_pct}%</td><td className="table-cell tabular-nums">{p.negative_pct}%</td><td className="table-cell tabular-nums">{p.harmful_pct}%</td><td className="table-cell tabular-nums">{p.spam_pct}%</td><td className="table-cell font-semibold tabular-nums">{p.health}</td></tr>
                  ))}
                </tbody>
              </table></div>
              <div className="border-t border-white/[0.06] p-5">
                <p className="mb-2 text-xs font-medium text-mist-400">Severity of flagged comments</p>
                <div className="grid grid-cols-4 gap-2">{d.severity.map((s) => <div key={s.name} className="panel px-3 py-2.5 transition hover:-translate-y-0.5 hover:border-white/15"><p className="text-[11px] text-mist-400">{titleCase(s.name)}</p><p className="text-lg font-semibold tabular-nums"><CountUp value={s.value} /></p></div>)}</div>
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
