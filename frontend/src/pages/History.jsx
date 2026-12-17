import { useCallback, useEffect, useState } from 'react'
import { History as HistoryIcon, RotateCcw, Search } from 'lucide-react'
import { Card, CategoryBadge, Empty, ErrorNote, Loading, PageHeader, PlatformBadge, Select, SeverityBadge } from '../components/ui'
import ActionConfirm from '../components/ActionConfirm'
import { api, qs } from '../lib/api'
import { ACTION_LABEL, fmtDate, titleCase, handle } from '../lib/format'

const EXEC = { platform: ['Applied on platform', 'text-[#4fd1b5]'], local_only: ['MODGUARD only', 'text-mist-400'], failed: ['Platform call failed', 'text-[#f08a7e]'] }
const RESTORE = { yes: 'Restorable', maybe: 'May be restorable', no: 'Not restorable' }

export default function HistoryPage() {
  const [d, setD] = useState(null), [err, setErr] = useState('')
  const [action, setAction] = useState(''), [platform, setPlatform] = useState(''), [search, setSearch] = useState(''), [q, setQ] = useState('')
  const [pending, setPending] = useState(null)
  useEffect(() => { const t = setTimeout(() => setQ(search), 300); return () => clearTimeout(t) }, [search])
  const load = useCallback(() => api(`/moderation/history${qs({ action, platform, search: q, limit: 200 })}`).then(setD).catch((e) => setErr(e.message)), [action, platform, q])
  useEffect(() => { load() }, [load])

  return (
    <div className="fade-in">
      <PageHeader title="Moderation History" subtitle="An audit trail of every decision, including whether it reached the platform." />
      <Card bodyClass="p-0">
        <div className="flex flex-wrap items-center gap-2 border-b border-ink-600/60 px-4 py-3">
          <div className="relative min-w-[200px] flex-1"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-mist-500" /><input className="input py-1.5 pl-9" placeholder="Search comment text…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search history" /></div>
          <Select aria-label="Action" value={action} onChange={setAction} options={[{ label: 'All actions', value: '' }, ...['approve', 'hide', 'unhide', 'hold', 'reject', 'delete', 'restore'].map((a) => ({ label: ACTION_LABEL[a], value: a }))]} />
          <Select aria-label="Platform" value={platform} onChange={setPlatform} options={[{ label: 'All platforms', value: '' }, { label: 'Instagram', value: 'instagram' }, { label: 'YouTube', value: 'youtube' }, { label: 'Other', value: 'other' }]} />
        </div>
        <ErrorNote>{err}</ErrorNote>
        {!d ? <Loading /> : d.items.length === 0 ? <Empty icon={HistoryIcon} title="No moderation decisions yet">Approve, hide or reject comments in the Moderation Centre and they will be logged here.</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px]">
              <thead className="border-b border-ink-600/60"><tr>{['When', 'Comment', 'Category', 'Action', 'Platform', 'Result', 'Restoration'].map((h) => <th key={h} className="table-head">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-ink-700">
                {d.items.map((r) => (
                  <tr key={r.id} className="hover:bg-ink-850/50">
                    <td className="table-cell whitespace-nowrap text-xs text-mist-400">{fmtDate(r.created_at)}</td>
                    <td className="table-cell max-w-[340px]"><p className="line-clamp-2 text-mist-100">{r.comment_text}</p><p className="mt-0.5 text-xs text-mist-500">{handle(r.author_name)}{r.ai_recommendation ? ` · AI suggested ${ACTION_LABEL[r.ai_recommendation]}` : ''}</p></td>
                    <td className="table-cell"><div className="flex flex-col items-start gap-1"><CategoryBadge value={r.category} /><SeverityBadge value={r.severity} /></div></td>
                    <td className="table-cell"><span className="font-medium">{ACTION_LABEL[r.action]}</span><p className="text-xs text-mist-500">{titleCase(r.previous_status)} → {titleCase(r.new_status)}</p></td>
                    <td className="table-cell"><PlatformBadge platform={r.platform} source={r.source} /></td>
                    <td className="table-cell text-xs"><span className={EXEC[r.execution][1]}>{EXEC[r.execution][0]}</span>{r.message && <p className="mt-0.5 max-w-[220px] text-mist-500">{r.message}</p>}</td>
                    <td className="table-cell text-xs">
                      {r.action === 'restore' ? <span className="text-mist-500">—</span> : r.restored ? <span className="text-[#4fd1b5]">Restored</span> : r.execution === 'failed' ? <span className="text-mist-500">—</span> : (
                        <div className="flex flex-col items-start gap-1">
                          <span className="text-mist-400">{RESTORE[r.restorable]}</span>
                          {r.restorable !== 'no' && r.comment_id && <button className="inline-flex items-center gap-1 text-accent-lavender hover:underline" onClick={() => setPending({ action: 'restore', comments: [{ id: r.comment_id, text: r.comment_text, author_name: r.author_name, source: r.source }] })}><RotateCcw size={12} /> Restore</button>}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="mt-3 text-xs text-mist-500">Instagram deletions are permanent. YouTube rejected comments may be restorable from YouTube Studio, but this is not guaranteed. Demo and dataset decisions only change status inside MODGUARD.</p>
      <ActionConfirm pending={pending} onClose={() => setPending(null)} onDone={load} />
    </div>
  )
}
