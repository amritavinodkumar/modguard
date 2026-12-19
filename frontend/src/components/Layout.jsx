import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, ScanSearch, ShieldCheck, Radar, HeartPulse, SlidersHorizontal, History, Link2, Settings,
  LogOut, Menu, X, RefreshCw, Plus, LayoutGrid,
} from 'lucide-react'
import Logo from './Logo'
import Eclipse from './Eclipse'
import { LiveDot, ThemeToggle } from './ui'
import { useAuth } from '../context/AuthContext'
import { usePlatform } from '../context/PlatformContext'
import { InstagramGlyph, YouTubeGlyph } from './PlatformIcons'
import { SyncProvider, useSync } from '../context/SyncContext'
import { timeAgo } from '../lib/format'
import { APP_VERSION } from '../lib/version'

const NAV = [
  { section: 'Monitor', items: [
    { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
    { to: '/analysis', label: 'Post Analysis', icon: ScanSearch },
    { to: '/moderation', label: 'Moderation Centre', icon: ShieldCheck },
  ] },
  { section: 'Intelligence', items: [
    { to: '/intelligence', label: 'Harassment Intelligence', icon: Radar },
    { to: '/health', label: 'Community Health', icon: HeartPulse },
    { to: '/history', label: 'Moderation History', icon: History },
  ] },
  { section: 'Configure', items: [
    { to: '/preferences', label: 'Creator Preferences', icon: SlidersHorizontal },
    { to: '/accounts', label: 'Connected Accounts', icon: Link2 },
    { to: '/settings', label: 'Settings', icon: Settings },
  ] },
]

// All / Instagram / YouTube switch: every page then shows only the chosen platform.
function PlatformSwitch() {
  const { platform, setPlatform } = usePlatform()
  const { user } = useAuth()
  const opts = [
    { k: '', label: 'All', Icon: LayoutGrid },
    { k: 'instagram', label: 'Instagram', Icon: InstagramGlyph },
    { k: 'youtube', label: 'YouTube', Icon: YouTubeGlyph },
  ]
  return (
    <div role="radiogroup" aria-label="Show platform" className="relative flex items-center gap-0.5 rounded-full border border-white/10 bg-white/[0.04] p-1 backdrop-blur">
      {opts.map(({ k, label, Icon }) => {
        const on = platform === k
        const connected = !k || user?.connected?.[k]
        return (
          <button key={label} role="radio" aria-checked={on} disabled={!connected} onClick={() => setPlatform(k)}
            title={connected ? `Show ${k ? label + ' only' : 'all platforms'}` : `${label} is not connected`}
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-xs font-medium transition-all duration-300 disabled:cursor-not-allowed disabled:opacity-35 sm:px-3 ${on
              ? 'bg-gradient-to-r from-accent-cyan/40 via-accent-lavender/40 to-accent-pink/40 text-mist-100 shadow-[0_0_18px_-6px_rgba(196,181,253,0.8)] ring-1 ring-inset ring-white/20'
              : 'text-mist-400 hover:bg-white/[0.06] hover:text-mist-100'}`}>
            <Icon size={14} /><span className={k ? 'hidden sm:inline' : ''}>{label}</span>
          </button>
        )
      })}
    </div>
  )
}

function LiveStatus() {
  const { syncing, lastSync, hasAccounts, syncNow } = useSync()
  if (!hasAccounts) {
    return (
      <Link to="/accounts" className="btn-secondary btn-sm"><Plus size={14} /> Connect an account</Link>
    )
  }
  return (
    <div className="flex items-center gap-1 rounded-full border border-white/[0.08] bg-black/40 py-1 pl-3 pr-1 backdrop-blur">
      <LiveDot state={syncing ? 'busy' : 'on'} />
      <span className="ml-2 hidden text-xs text-mist-300 sm:inline">
        {syncing ? 'Syncing comments…' : <>Live <span className="text-mist-500">· synced {timeAgo(lastSync)}</span></>}
      </span>
      <button onClick={() => syncNow(true)} disabled={syncing} title="Fetch new comments now" aria-label="Sync now"
        className="ml-1 rounded-full p-1.5 text-mist-300 transition hover:bg-white/10 hover:text-mist-100 disabled:opacity-60">
        <RefreshCw size={14} className={syncing ? 'animate-spin' : ''} />
      </button>
    </div>
  )
}

const REDUCED = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// Moves a soft light inside whichever card the pointer is over (CSS vars --mx/--my, used by .card).
function useSpotlight() {
  const last = useRef(null)
  const pending = useRef(null)
  // at most one update per frame (pointermove fires far more often than the screen refreshes)
  return useCallback((ev) => {
    const first = !pending.current
    pending.current = { target: ev.target, clientX: ev.clientX, clientY: ev.clientY, pointerType: ev.pointerType }
    if (first) requestAnimationFrame(() => { const e = pending.current; pending.current = null; apply(e) })
  }, [])
  function apply(e) {
    const card = e.target.closest?.('.card')
    if (last.current && last.current !== card) for (const k of ['--mx', '--my', '--rx', '--ry']) last.current.style.removeProperty(k)
    last.current = card
    if (!card) return
    const r = card.getBoundingClientRect()
    card.style.setProperty('--mx', `${e.clientX - r.left}px`)
    card.style.setProperty('--my', `${e.clientY - r.top}px`)
    if (card.classList.contains('card-lift') && e.pointerType === 'mouse' && !REDUCED()) {
      // gentle 3D tilt towards the cursor (max ~5 degrees)
      card.style.setProperty('--ry', `${((e.clientX - r.left) / r.width - 0.5) * 10}deg`)
      card.style.setProperty('--rx', `${(0.5 - (e.clientY - r.top) / r.height) * 10}deg`)
    }
  }
}

function Shell() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const nav = useNavigate()
  const loc = useLocation()
  const spotlight = useSpotlight()
  const { platform } = usePlatform()
  const initials = (user?.name || 'U').split(' ').map((s) => s[0]).join('').slice(0, 2).toUpperCase()
  useEffect(() => { window.scrollTo(0, 0) }, [loc.pathname])

  // Put the pink rim of the top planet just under the page title (between the title and the first card).
  const eclipse = useRef(null)
  const root = useRef(null)
  useEffect(() => {
    const place = () => {
      const head = root.current?.querySelector('main [data-page-header]')
      if (!head || !eclipse.current) return
      const top = head.getBoundingClientRect().bottom - root.current.getBoundingClientRect().top
      eclipse.current.style.setProperty('--top-edge', `${Math.round(top + 44)}px`)
    }
    place()
    const ro = new ResizeObserver(place)
    const head = root.current?.querySelector('main [data-page-header]')
    if (head) ro.observe(head)
    window.addEventListener('resize', place)
    return () => { ro.disconnect(); window.removeEventListener('resize', place) }
  }, [loc.pathname, platform])

  const sidebar = (
    <nav className="flex h-full flex-col">
      <div className="flex h-[68px] items-center px-6"><Logo /></div>
      <div className="flex-1 space-y-7 overflow-y-auto px-3 py-4">
        {NAV.map((g) => (
          <div key={g.section}>
            <p className="eyebrow mb-2 px-3">{g.section}</p>
            <ul className="space-y-1">
              {g.items.map(({ to, label, icon: Icon }) => (
                <li key={to}>
                  <NavLink to={to} onClick={() => setOpen(false)}
                    className={({ isActive }) => `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-all duration-200 ${isActive
                      ? 'bg-gradient-to-r from-accent-cyan/[0.14] via-accent-lavender/[0.12] to-transparent text-mist-100 ring-1 ring-inset ring-white/[0.08]'
                      : 'text-mist-400 hover:translate-x-0.5 hover:bg-white/[0.04] hover:text-mist-100'}`}>
                    {({ isActive }) => (<>
                      {isActive && <span className="nav-bar absolute -left-3 top-[calc(50%-12px)] h-6 w-1 rounded-r-full bg-gradient-to-b from-accent-cyan via-accent-lavender to-accent-pink shadow-[0_0_12px_rgba(196,181,253,0.8)]" />}
                      <Icon size={17} className={`transition-all duration-300 group-hover:scale-110 group-hover:-rotate-6 ${isActive ? 'text-accent-lavender' : 'text-mist-500 group-hover:text-accent-cyan'}`} />{label}
                    </>)}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-white/[0.06] p-3">
        <div className="flex items-center gap-3 rounded-xl px-2 py-2 transition hover:bg-white/[0.04]">
          <span className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-accent-cyan/50 via-accent-lavender/50 to-accent-pink/50 text-xs font-semibold text-white ring-1 ring-white/20">{initials}</span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-mist-100">{user?.name}</p>
            <p className="truncate text-xs text-mist-500">{user?.email || `${user?.auth_provider} sign-in`}</p>
          </div>
          <button onClick={() => { logout(); nav('/login') }} className="rounded-full p-2 text-mist-400 transition hover:bg-white/10 hover:text-mist-100" title="Sign out" aria-label="Sign out"><LogOut size={16} /></button>
        </div>
        <p className="px-2 pt-1 text-[10px] text-mist-500">Version {APP_VERSION}</p>
      </div>
    </nav>
  )

  return (
    <div ref={root} className="relative min-h-screen overflow-x-clip" onPointerMove={spotlight}>
      <Eclipse app innerRef={eclipse} />
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-white/[0.06] bg-ink-950/40 backdrop-blur-2xl lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={() => setOpen(false)} />
          <aside className="fade-in relative h-full w-72 border-r border-white/[0.06] bg-ink-850">
            <button className="absolute right-3 top-5 text-mist-400" onClick={() => setOpen(false)} aria-label="Close menu"><X size={20} /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-[68px] items-center gap-3 border-b border-white/[0.05] bg-ink-950/35 px-4 backdrop-blur-2xl sm:px-6 lg:px-8">
          <button className="rounded-full p-2 text-mist-300 hover:bg-white/10 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
          <div className="hidden sm:block lg:hidden"><Logo withText={false} /></div>
          <PlatformSwitch />
          <div className="flex-1" />
          <LiveStatus />
          <ThemeToggle />
        </header>
        <main key={`${loc.pathname}:${platform}`} className="page-in mx-auto max-w-[1400px] px-4 pb-40 pt-8 sm:px-6 lg:px-8"><Outlet /></main>
      </div>
    </div>
  )
}

export default function Layout() {
  return <SyncProvider><Shell /></SyncProvider>
}
