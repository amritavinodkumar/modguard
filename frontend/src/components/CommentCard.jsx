import { useState } from 'react'
import { ChevronDown, Info, Check, EyeOff, Trash2, PauseCircle, XCircle } from 'lucide-react'
import { CategoryBadge, ConfidenceBar, PlatformBadge, SentimentBadge, SeverityBadge } from './ui'
import { ACTION_LABEL, fmtDate, titleCase, handle } from '../lib/format'

const STATUS_STYLE = { pending: 'text-mist-400', approved: 'text-[#4fd1b5]', hidden: 'text-[#e8b851]', held: 'text-[#e8b851]', rejected: 'text-[#f08a7e]', deleted: 'text-[#f08a7e]' }
const REC_STYLE = { approve: 'text-[#4fd1b5]', review: 'text-accent-violet', hide: 'text-[#e8b851]', reject: 'text-[#f08a7e]' }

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
    <div className={`border-b border-ink-700 px-4 py-3.5 transition-colors last:border-0 ${selected ? 'bg-accent-lavender/[0.06]' : 'hover:bg-ink-850/50'}`}>
      <div className="flex gap-3">
        {onSelect && <input type="checkbox" checked={!!selected} onChange={() => onSelect(c.id)} className="mt-1 h-4 w-4 shrink-0 rounded border-ink-500 bg-ink-850 accent-[#b8b0ff]" aria-label="Select comment" />}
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
                {c.requires_human_review && <span className="chip bg-accent-violet/10 text-accent-violet ring-accent-violet/30">Needs human review</span>}
                <span className="text-xs text-mist-400">AI suggests: <span className={`font-semibold ${REC_STYLE[c.recommended_action]}`}>{ACTION_LABEL[c.recommended_action]}</span></span>
                <button onClick={() => setOpen(!open)} className="ml-auto inline-flex items-center gap-1 text-xs text-mist-400 hover:text-mist-100" aria-expanded={open}>
                  <Info size={13} /> Why? <ChevronDown size={13} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
                </button>
              </div>
              {open && (
                <div className="fade-in mt-2.5 rounded-lg border border-ink-600/70 bg-ink-850 p-3 text-xs">
                  <p className="leading-relaxed text-mist-200">{c.explanation}</p>
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-mist-500">
                    {c.signals?.length > 0 && <span>Signals: {c.signals.join(' · ')}</span>}
                    <span>Engine: {c.engine === 'demo' ? 'demo rule-based analyzer' : c.engine}</span>
                    {c.detected_language && <span>Language: {c.detected_language}</span>}
                    {c.dataset_label && <span>Dataset label: {c.dataset_label}</span>}
                    <PlatformBadge platform={c.platform} source={c.source} />
                  </div>
                </div>
              )}
            </>
          ) : <p className="mt-2 text-xs text-mist-500">Not analysed yet</p>}
          {onAction && c.status === 'pending' && (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {actionsFor(c).map(({ a, icon: I }) => (
                <button key={a} onClick={() => onAction(a, [c])} className={`btn border px-2.5 py-1 text-xs ${a === c.recommended_action ? 'border-accent-lavender/50 bg-accent-lavender/10 text-mist-100' : 'border-ink-600 text-mist-300 hover:bg-ink-700'}`}>
                  <I size={13} /> {ACTION_LABEL[a]}
                </button>
              ))}
            </div>
          )}
          {onAction && c.status !== 'pending' && c.status !== 'deleted' && (
            <button onClick={() => onAction('restore', [c])} className="mt-2 text-xs text-accent-lavender hover:underline">Undo decision / restore to pending</button>
          )}
        </div>
      </div>
    </div>
  )
}
