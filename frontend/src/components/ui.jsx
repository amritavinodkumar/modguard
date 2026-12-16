import { useEffect } from 'react'
import { Loader2, X, Inbox } from 'lucide-react'
import { CATEGORY_LABEL, CATEGORY_STYLE, SENTIMENT_STYLE, SEVERITY_STYLE, titleCase } from '../lib/format'

export const Spinner = ({ size = 16, className = '' }) => <Loader2 size={size} className={`animate-spin ${className}`} />

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="h-page">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-mist-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ title, subtitle, action, children, className = '', bodyClass = 'p-5' }) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 border-b border-ink-600/60 px-5 py-3.5">
          <div>
            <h2 className="text-sm font-semibold text-mist-100">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-mist-400">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

export function Stat({ label, value, hint, icon: Icon, tone = 'blue' }) {
  const tones = { blue: 'text-accent-lavender bg-accent-lavender/10', violet: 'text-accent-violet bg-accent-violet/10', cyan: 'text-accent-cyan bg-accent-cyan/10', red: 'text-[#f08a7e] bg-[#f08a7e]/10', amber: 'text-[#e8b851] bg-[#e8b851]/10' }
  return (
    <div className="card card-lift p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-mist-400">{label}</p>
        {Icon && <span className={`rounded-lg p-1.5 shadow-soft ring-1 ring-inset ring-white/[0.06] ${tones[tone]}`}><Icon size={15} /></span>}
      </div>
      <p className="mt-2 text-2xl font-semibold tabular-nums tracking-tight text-mist-100 [text-shadow:0_1px_0_rgba(0,0,0,0.5)]">{value}</p>
      {hint && <p className="mt-1 text-xs text-mist-500">{hint}</p>}
    </div>
  )
}

export const SeverityBadge = ({ value }) => value ? <span className={`chip ${SEVERITY_STYLE[value] || SEVERITY_STYLE.none}`}>{titleCase(value)}</span> : null
export const SentimentBadge = ({ value }) => value ? <span className={`chip ${SENTIMENT_STYLE[value]}`}>{titleCase(value)}</span> : null
export const CategoryBadge = ({ value }) => value ? <span className={`chip ${CATEGORY_STYLE(value)}`}>{CATEGORY_LABEL[value] || titleCase(value)}</span> : null

export function PlatformBadge({ platform, source }) {
  const label = { instagram: 'Instagram', youtube: 'YouTube', other: 'Other' }[platform] || platform
  const color = platform === 'instagram' ? 'bg-[#2a2142] text-[#c3a6f5] ring-[#41335f]' : platform === 'youtube' ? 'bg-[#3b1e22] text-[#f29a9a] ring-[#5c2b30]' : 'bg-ink-700 text-mist-300 ring-ink-500'
  return (
    <span className="inline-flex items-center gap-1">
      <span className={`chip ${color}`}>{label}</span>
      {source && ['sample', 'dataset'].includes(source) && <span className="chip bg-ink-700 text-mist-400 ring-ink-500">{source === 'sample' ? 'Sample data' : 'Dataset'}</span>}
    </span>
  )
}

export function Empty({ icon: Icon = Inbox, title, children, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <span className="mb-3 rounded-xl bg-ink-700 p-3 text-mist-400"><Icon size={22} /></span>
      <p className="text-sm font-medium text-mist-100">{title}</p>
      {children && <p className="mt-1 max-w-md text-sm text-mist-400">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Modal({ open, onClose, title, children, footer, width = 'max-w-lg' }) {
  useEffect(() => {
    if (!open) return
    const k = (e) => e.key === 'Escape' && onClose?.()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onMouseDown={onClose} role="dialog" aria-modal="true">
      <div className={`fade-in card w-full ${width}`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-ink-600/60 px-5 py-3.5">
          <h3 className="text-sm font-semibold">{title}</h3>
          <button onClick={onClose} className="text-mist-400 hover:text-mist-100" aria-label="Close"><X size={18} /></button>
        </div>
        <div className="px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-ink-600/60 px-5 py-3">{footer}</div>}
      </div>
    </div>
  )
}

export function Select({ value, onChange, options, className = '', ...rest }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={`input w-auto py-1.5 pr-8 ${className}`} {...rest}>
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}

export function Toggle({ checked, onChange, label, description }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 py-2">
      <span>
        <span className="block text-sm font-medium text-mist-100">{label}</span>
        {description && <span className="mt-0.5 block text-xs text-mist-400">{description}</span>}
      </span>
      <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full shadow-[inset_0_1px_3px_rgba(0,0,0,0.45)] transition-colors ${checked ? 'bg-accent-lavender/80' : 'bg-ink-500'}`}>
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow-[0_1px_3px_rgba(0,0,0,0.5)] transition-transform ${checked ? 'translate-x-4' : 'translate-x-0.5'}`} />
      </button>
    </label>
  )
}

export function ConfidenceBar({ value }) {
  if (value == null) return null
  const p = Math.round(value * 100)
  return (
    <span className="inline-flex items-center gap-2 text-xs tabular-nums text-mist-300" title="Model confidence">
      <span className="h-1.5 w-14 overflow-hidden rounded-full bg-ink-600"><span className="block h-full rounded-full bg-gradient-to-r from-accent-lavender to-accent-cyan" style={{ width: `${p}%` }} /></span>
      {p}%
    </span>
  )
}

export function Loading({ label = 'Loading…' }) {
  return <div className="flex items-center justify-center gap-2 py-16 text-sm text-mist-400"><Spinner /> {label}</div>
}

export function ErrorNote({ children }) {
  if (!children) return null
  return <div className="rounded-lg border border-[#6a2f2c] bg-[#40201f]/50 px-3 py-2 text-sm text-[#f5b1a8]" role="alert">{children}</div>
}

export function HealthRing({ score, size = 120 }) {
  const r = (size - 14) / 2, c = 2 * Math.PI * r, p = Math.max(0, Math.min(100, score || 0))
  const color = p >= 70 ? '#00a888' : p >= 45 ? '#d28e05' : '#eb6263'
  const label = p >= 70 ? 'Healthy' : p >= 45 ? 'Needs attention' : 'At risk'
  return (
    <div className="flex flex-col items-center">
      <svg width={size} height={size} role="img" aria-label={`Community health ${p} out of 100, ${label}`}>
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#223050" strokeWidth="8" fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="8" fill="none" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - p / 100)} transform={`rotate(-90 ${size / 2} ${size / 2})`} style={{ transition: 'stroke-dashoffset .6s ease' }} />
        <text x="50%" y="48%" textAnchor="middle" dominantBaseline="middle" className="fill-mist-100" style={{ fontSize: size / 4, fontWeight: 600 }}>{p}</text>
        <text x="50%" y="68%" textAnchor="middle" className="fill-mist-400" style={{ fontSize: 11 }}>/ 100</text>
      </svg>
      <span className="mt-1 text-xs font-medium text-mist-300">{label}</span>
    </div>
  )
}
