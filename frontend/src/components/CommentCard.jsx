import { useState } from 'react'
import { ChevronDown, Info, Check, EyeOff, Trash2, PauseCircle, XCircle } from 'lucide-react'
import { CategoryBadge, ConfidenceBar, PlatformBadge, SentimentBadge, SeverityBadge } from './ui'
import { ACTION_LABEL, ENGINE_LABEL, fmtDate, titleCase, handle } from '../lib/format'

const STATUS_STYLE = { pending: 'text-mist-400', approved: 'text-good', hidden: 'text-warn', held: 'text-warn', rejected: 'text-bad', deleted: 'text-bad' }
const REC_STYLE = { approve: 'text-good', review: 'text-accent-lavender', hide: 'text-warn', reject: 'text-bad' }

export function actionsFor(c) {
  const caps = c.capabilities || {}
  const list = [{ a: 'approve', icon: Check }]
  if (caps.hide) list.push({ a: 'hide', icon: EyeOff })
  if (caps.hold) list.push({ a: 'hold', icon: PauseCircle })
  if (caps.reject) list.push({ a: 'reject', icon: XCircle })
  if (caps.delete) list.push({ a: 'delete', icon: Trash2 })
  return list
}

export default function CommentCard({ c, selected, onSelect, onAction, compact }) {
  const [open, setOpen] = useState(false)
  return (
    <div className={`group relative border-b border-white/[0.05] px-5 py-4 transition-colors duration-200 last:border-0 ${selected ? 'bg-accent-lavender/[0.07]' : 'hover:bg-white/[0.025]'}`}>
      <span className={`absolute inset-y-3 left-0 w-0.5 rounded-r-full bg-gradient-to-b from-accent-cyan via-accent-lavender to-accent-pink transition-opacity duration-300 ${selected ? 'opacity-100' : 'opacity-0 group-hover:opacity-60'}`} />
      <div className="flex gap-3">
        {onSelect && <input type="checkbox" checked={!!selected} onChange={() => onSelect(c.id)} className="mt-1 h-4 w-4 shrink-0 cursor-pointer rounded accent-accent-lavender" aria-label="Select comment" />}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
            <span className="font-medium text-mist-100">{handle(c.author_name)}</span>
            <span className="text-mist-500">{fmtDate(c.published_at)}</span>
            {!compact && <span className="truncate text-mist-500">on “{c.post_title}”</span>}
            <span className={`ml-auto font-medium ${STATUS_STYLE[c.status]}`}>{titleCase(c.status)}</span>
          </div>
          <p className="mt-1.5 whitespace-pre-wrap break-words text-sm leading-relaxed text-mist-100">{c.text}</p>
          {c.analyzed ? (
            <>
              <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                <CategoryBadge value={c.category} /><SeverityBadge value={c.severity} /><SentimentBadge value={c.sentiment} />
                <ConfidenceBar value={c.confidence} />
                {c.requires_human_review && <span className="chip bg-accent-lavender/10 text-tint-lav ring-accent-lavender/30">Needs human review</span>}
                <span className="text-xs text-mist-400">AI suggests: <span className={`font-semibold ${REC_STYLE[c.recommended_action]}`}>{ACTION_LABEL[c.recommended_action]}</span></span>
                <button onClick={() => setOpen(!open)} className="ml-auto inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs text-mist-400 transition hover:bg-white/[0.06] hover:text-mist-100" aria-expanded={open}>
                  <Info size={13} /> Why? <ChevronDown size={13} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
                </button>
              </div>
              {open && (
                <div className="fade-in panel mt-2.5 p-3.5 text-xs">
                  <p className="leading-relaxed text-mist-200">{c.explanation}</p>
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-mist-500">
                    {c.signals?.length > 0 && <span>Signals: {c.signals.join(' · ')}</span>}
                    <span>Engine: {ENGINE_LABEL(c.engine)}</span>
                    {c.detected_language && <span>Language: {c.detected_language}</span>}
                    <PlatformBadge platform={c.platform} />
                  </div>
                </div>
              )}
            </>
          ) : <p className="mt-2 text-xs text-mist-500">Not analysed yet</p>}
          {onAction && c.status === 'pending' && (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {actionsFor(c).map(({ a, icon: I }) => (
                <button key={a} onClick={() => onAction(a, [c])} className={`btn btn-sm border ${a === c.recommended_action ? 'border-accent-lavender/50 bg-gradient-to-r from-accent-cyan/20 via-accent-lavender/20 to-accent-pink/20 text-mist-100' : 'border-white/10 text-mist-300 hover:-translate-y-0.5 hover:border-white/20 hover:bg-white/[0.06] hover:text-mist-100'}`}>
                  <I size={13} /> {ACTION_LABEL[a]}
                </button>
              ))}
            </div>
          )}
          {onAction && c.status !== 'pending' && c.status !== 'deleted' && (
            <button onClick={() => onAction('restore', [c])} className="link mt-2 text-xs">Undo decision / restore to pending</button>
          )}
        </div>
      </div>
    </div>
  )
}
