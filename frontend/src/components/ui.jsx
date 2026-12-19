import { useEffect, useState } from 'react'
import { Loader2, X, Inbox, Moon, Sun } from 'lucide-react'
import { useChartInk, useTheme } from '../context/ThemeContext'
import { CATEGORY_LABEL, CATEGORY_STYLE, SENTIMENT_STYLE, SEVERITY_STYLE, titleCase } from '../lib/format'
import { useCountUp } from '../hooks/useCountUp'

export const Spinner = ({ size = 16, className = '' }) => <Loader2 size={size} className={`animate-spin ${className}`} />

// Splits a heading into words that fade in one after another (the screen reader reads the plain text).
export function RevealText({ text, delay = 0, step = 0.07, className = '', wordClassName = '' }) {
  const words = String(text).split(' ')
  return (
    <span className={className} aria-label={text}>
      {words.map((w, i) => (
        <span key={i} aria-hidden="true" className={`reveal-word ${wordClassName}`} style={{ animationDelay: `${delay + i * step}s` }}>{w}{i < words.length - 1 ? ' ' : ''}</span>
      ))}
    </span>
  )
}

// Page title like the sign-in headline: words fade in one by one, the last word glows in the brand gradient.
function GradientTitle({ text }) {
  const words = text.split(' ')
  const last = words.pop()
  return <>{words.length > 0 && <RevealText text={words.join(' ') + ' '} />}<RevealText text={last} delay={words.length * 0.07} wordClassName="text-gradient font-normal" /></>
}

export function PageHeader({ eyebrow, title, subtitle, actions }) {
  return (
    <div data-page-header className="mb-16 flex flex-wrap items-end justify-between gap-4 pt-2">
      <div className="min-w-0">
        {eyebrow && <p className="eyebrow fade-in mb-3 flex items-center gap-2"><span className="h-px w-6 bg-gradient-to-r from-accent-pink to-accent-lavender" />{eyebrow}</p>}
        <h1 className="h-page">{typeof title === 'string' ? <GradientTitle text={title} /> : title}</h1>
        {subtitle && <p className="fade-in mt-2.5 max-w-2xl text-[15px] leading-relaxed text-mist-300 [animation-delay:.35s]">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ title, subtitle, action, children, className = '', bodyClass = 'p-5', icon: Icon }) {
  return (
    <section className={`card ${className}`}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
          <div className="flex min-w-0 items-start gap-3">
            {Icon && <span className="mt-0.5 rounded-lg bg-white/[0.05] p-1.5 text-accent-lavender ring-1 ring-inset ring-white/10"><Icon size={14} /></span>}
            <div className="min-w-0">
              <h2 className="text-sm font-semibold text-mist-100">{title}</h2>
              {subtitle && <p className="mt-0.5 text-xs text-mist-400">{subtitle}</p>}
            </div>
          </div>
          {action}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

const TONES = {
  lavender: ['text-accent-lavender', 'from-accent-lavender/50'],
  cyan: ['text-accent-cyan', 'from-accent-cyan/50'],
  pink: ['text-accent-pink', 'from-accent-pink/50'],
  amber: ['text-warn', 'from-warn/40'],
  red: ['text-bad', 'from-bad/50'],
}
TONES.violet = TONES.pink
TONES.blue = TONES.lavender

export function CountUp({ value }) {
  const v = useCountUp(value)
  return <>{v.toLocaleString()}</>
}

export function Stat({ label, value, hint, icon: Icon, tone = 'lavender', attention = false, featured = false }) {
  const [text, glow] = TONES[tone] || TONES.lavender
  return (
    <div className={`${featured ? 'card-hero' : 'card'} card-lift group overflow-hidden p-5 ${attention ? 'glow-ring' : ''}`}>
      <span className={`pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-gradient-to-br ${glow} to-transparent opacity-40 blur-2xl transition-opacity duration-500 group-hover:opacity-80`} />
      <div className="relative flex items-center justify-between">
        <p className="text-xs font-medium text-mist-400">{label}</p>
        {Icon && <span className={`rounded-xl bg-white/[0.05] p-2 ring-1 ring-inset ring-white/10 transition-transform duration-300 group-hover:scale-110 group-hover:-rotate-6 ${text}`}><Icon size={15} /></span>}
      </div>
      <p className="relative mt-3 text-3xl font-semibold tabular-nums tracking-tight text-mist-100">{typeof value === 'number' ? <CountUp value={value} /> : value}</p>
      {hint && <p className="relative mt-1 text-xs text-mist-500">{hint}</p>}
      <span className={`absolute inset-x-5 bottom-0 h-px bg-gradient-to-r ${glow} via-transparent to-transparent opacity-60`} />
    </div>
  )
}

export const SeverityBadge = ({ value }) => value ? <span className={`chip ${SEVERITY_STYLE[value] || SEVERITY_STYLE.none}`}>{titleCase(value)}</span> : null
export const SentimentBadge = ({ value }) => value ? <span className={`chip ${SENTIMENT_STYLE[value]}`}>{titleCase(value)}</span> : null
export const CategoryBadge = ({ value }) => value ? <span className={`chip ${CATEGORY_STYLE(value)}`}>{CATEGORY_LABEL[value] || titleCase(value)}</span> : null

export function PlatformBadge({ platform }) {
  const label = { instagram: 'Instagram', youtube: 'YouTube' }[platform] || titleCase(platform)
  const color = platform === 'instagram' ? 'bg-accent-pink/10 text-tint-pink ring-accent-pink/30'
    : platform === 'youtube' ? 'bg-rose/10 text-tint-rose ring-rose/30' : 'bg-white/[0.04] text-mist-300 ring-white/10'
  return <span className={`chip ${color}`}>{label}</span>
}

export function LiveDot({ state = 'on', className = '' }) {
  return <span className={`live-dot ${state === 'on' ? '' : state} ${className}`} aria-hidden="true" />
}

export function Empty({ icon: Icon = Inbox, title, children, action }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <span className="bob relative mb-4">
        <span className="absolute inset-0 rounded-2xl bg-gradient-to-br from-accent-cyan/40 via-accent-lavender/40 to-accent-pink/40 blur-xl" />
        <span className="relative flex rounded-2xl border border-white/10 bg-ink-800/80 p-3.5 text-accent-lavender"><Icon size={22} /></span>
      </span>
      <p className="text-sm font-semibold text-mist-100">{title}</p>
      {children && <p className="mt-1.5 max-w-md text-sm text-mist-400">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm" onMouseDown={onClose} role="dialog" aria-modal="true">
      <div className={`fade-in card w-full bg-ink-800/95 ${width}`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-4">
          <h3 className="text-sm font-semibold">{title}</h3>
          <button onClick={onClose} className="rounded-full p-1 text-mist-400 transition hover:rotate-90 hover:bg-white/10 hover:text-mist-100" aria-label="Close"><X size={18} /></button>
        </div>
        <div className="px-5 py-4">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-white/[0.06] px-5 py-3.5">{footer}</div>}
      </div>
    </div>
  )
}

export function Select({ value, onChange, options, className = '', ...rest }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} className={`input w-auto cursor-pointer rounded-full py-1.5 pr-8 ${className}`} {...rest}>
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}

export function Toggle({ checked, onChange, label, description }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 py-2.5">
      <span>
        <span className="block text-sm font-medium text-mist-100">{label}</span>
        {description && <span className="mt-0.5 block text-xs text-mist-400">{description}</span>}
      </span>
      <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-6 w-11 shrink-0 rounded-full border transition-all duration-300 ${checked ? 'border-white/20 bg-gradient-to-r from-accent-cyan/55 via-accent-lavender/55 to-accent-pink/55 shadow-[0_0_16px_-4px_rgba(196,181,253,0.7)]' : 'border-white/10 bg-white/[0.06]'}`}>
        <span className={`absolute left-0 top-0.5 h-[18px] w-[18px] rounded-full bg-[#ffffff] shadow-md transition-transform duration-300 ${checked ? 'translate-x-[22px]' : 'translate-x-0.5'}`} />
      </button>
    </label>
  )
}

export function ConfidenceBar({ value }) {
  const [shown, setShown] = useState(false)
  useEffect(() => { const id = requestAnimationFrame(() => setShown(true)); return () => cancelAnimationFrame(id) }, [])
  if (value == null) return null
  const p = Math.round(value * 100)
  return (
    <span className="inline-flex items-center gap-2 text-xs tabular-nums text-mist-300" title="Model confidence">
      <span className="h-1.5 w-14 overflow-hidden rounded-full bg-white/[0.07]"><span className="block h-full rounded-full bg-gradient-to-r from-accent-cyan via-accent-lavender to-accent-pink transition-[width] duration-1000 ease-out" style={{ width: shown ? `${p}%` : 0 }} /></span>
      {p}%
    </span>
  )
}

export function Loading({ label = 'Loading…', compact = false }) {
  if (compact) {
    return (
      <div className="space-y-2.5 p-4" aria-busy="true" aria-label={label}>
        {[0, 1, 2].map((i) => <div key={i} className="skeleton h-12" style={{ opacity: 1 - i * 0.25 }} />)}
        <p className="flex items-center gap-2 pt-1 text-xs text-mist-500"><Spinner size={13} /> {label}</p>
      </div>
    )
  }
  return (
    <div className="fade-in space-y-4" aria-busy="true" aria-label={label}>
      <div className="skeleton h-8 w-64" />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-28" />)}</div>
      <div className="grid gap-4 lg:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="skeleton h-56" />)}</div>
      <p className="flex items-center gap-2 text-xs text-mist-500"><Spinner size={13} /> {label}</p>
    </div>
  )
}

export function ErrorNote({ children }) {
  if (!children) return null
  return <div className="rounded-xl border border-bad/30 bg-bad/[0.06] px-3.5 py-2.5 text-sm text-bad" role="alert">{children}</div>
}

export function Notice({ icon: Icon, tone = 'neutral', children }) {
  const t = { neutral: 'border-white/[0.07] bg-white/[0.03] text-mist-300', warn: 'border-warn/25 bg-warn/[0.06] text-warn', good: 'border-good/25 bg-good/[0.06] text-good' }[tone]
  return <div className={`flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs leading-relaxed ${t}`}>{Icon && <Icon size={15} className="mt-px shrink-0" />}<div>{children}</div></div>
}

export function HealthRing({ score, size = 132 }) {
  const r = (size - 16) / 2, c = 2 * Math.PI * r
  const p = Math.max(0, Math.min(100, useCountUp(score || 0, 1200)))
  const s = score || 0
  const ink = useChartInk()
  const color = s >= 70 ? ink.good : s >= 45 ? ink.warn : ink.bad
  const label = s >= 70 ? 'Healthy' : s >= 45 ? 'Needs attention' : 'At risk'
  return (
    <div className="flex flex-col items-center">
      <svg width={size} height={size} role="img" aria-label={`Community health ${s} out of 100, ${label}`} style={{ filter: `drop-shadow(0 0 14px ${color}40)` }}>
        <circle cx={size / 2} cy={size / 2} r={r} stroke={ink.track} strokeWidth="9" fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="9" fill="none" strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c * (1 - p / 100)} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
        <text x="50%" y="47%" textAnchor="middle" dominantBaseline="middle" className="fill-mist-100" style={{ fontSize: size / 3.6, fontWeight: 600 }}>{p}</text>
        <text x="50%" y="67%" textAnchor="middle" className="fill-mist-500" style={{ fontSize: 11 }}>/ 100</text>
      </svg>
      <span className="mt-1.5 text-xs font-medium" style={{ color }}>{label}</span>
    </div>
  )
}

// Pill switch between dark and light mode. The choice is saved on this device.
export function ThemeToggle({ className = '' }) {
  const { theme, toggle } = useTheme()
  const light = theme === 'light'
  return (
    <button type="button" onClick={toggle} role="switch" aria-checked={light}
      aria-label={light ? 'Switch to dark mode' : 'Switch to light mode'} title={light ? 'Switch to dark mode' : 'Switch to light mode'}
      className={`group relative inline-flex h-9 w-[68px] shrink-0 items-center rounded-full border border-white/10 bg-white/[0.05] p-1 backdrop-blur transition-colors hover:border-accent-lavender/40 ${className}`}>
      <span className={`absolute top-1 h-7 w-7 rounded-full bg-gradient-to-br from-accent-cyan/50 via-accent-lavender/50 to-accent-pink/50 shadow-soft ring-1 ring-inset ring-white/20 transition-transform duration-300 ease-out ${light ? 'translate-x-[30px]' : 'translate-x-0'}`} />
      <Moon size={14} className={`relative z-10 ml-[7px] transition-colors ${light ? 'text-mist-500' : 'text-mist-100'}`} />
      <Sun size={14} className={`relative z-10 ml-[17px] transition-colors ${light ? 'text-mist-100' : 'text-mist-500'}`} />
    </button>
  )
}
