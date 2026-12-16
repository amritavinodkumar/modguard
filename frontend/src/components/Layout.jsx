import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard, ScanSearch, ShieldCheck, Radar, HeartPulse, SlidersHorizontal, History, Link2, Database, Settings,
  LogOut, Menu, X, FlaskConical, Radio,
} from 'lucide-react'
import Logo from './Logo'
import { useAuth } from '../context/AuthContext'
import { useToast } from './Toast'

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
    { to: '/datasets', label: 'Dataset Management', icon: Database },
    { to: '/settings', label: 'Settings', icon: Settings },
  ] },
]

function ModeSwitch() {
  const { user, setMode } = useAuth()
  const toast = useToast()
  const live = user?.active_mode === 'live'
  const change = async (m) => {
    if (m === user.active_mode) return
    try { await setMode(m); toast(m === 'live' ? 'Switched to Live Account mode' : 'Switched to Dataset mode', 'info') } catch (e) { toast(e.message, 'error') }
  }
  return (
    <div className="flex items-center rounded-lg border border-white/[0.06] bg-ink-850 p-0.5 text-xs shadow-[inset_0_2px_4px_rgba(0,0,0,0.4)]" role="radiogroup" aria-label="Analysis mode">
      <button role="radio" aria-checked={!live} onClick={() => change('dataset')} className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition-colors ${!live ? 'bg-accent-lavender/20 text-mist-100 shadow-soft' : 'text-mist-400 hover:text-mist-200'}`}>
        <FlaskConical size={13} /> Dataset mode
      </button>
      <button role="radio" aria-checked={live} onClick={() => change('live')} className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 font-medium transition-colors ${live ? 'bg-accent-cyan/20 text-mist-100 shadow-soft' : 'text-mist-400 hover:text-mist-200'}`}>
        <Radio size={13} /> Live accounts
      </button>
    </div>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const nav = useNavigate()
  const initials = (user?.name || 'U').split(' ').map((s) => s[0]).join('').slice(0, 2).toUpperCase()

  const sidebar = (
    <nav className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5"><Logo /></div>
      <div className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        {NAV.map((g) => (
          <div key={g.section}>
            <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[0.12em] text-mist-500">{g.section}</p>
            <ul className="space-y-0.5">
              {g.items.map(({ to, label, icon: Icon }) => (
                <li key={to}>
                  <NavLink to={to} onClick={() => setOpen(false)}
                    className={({ isActive }) => `group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${isActive ? 'bg-accent-lavender/[0.12] text-mist-100 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_4px_12px_-6px_rgba(184,176,255,0.45)] ring-1 ring-inset ring-accent-lavender/20' : 'text-mist-300 hover:bg-white/[0.04] hover:text-mist-100'}`}>
                    {({ isActive }) => (<><Icon size={17} className={isActive ? 'text-accent-lavender' : 'text-mist-500 group-hover:text-mist-300'} />{label}</>)}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-ink-700 p-3">
        <div className="flex items-center gap-3 rounded-lg px-2 py-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-accent-lavender/40 to-accent-cyan/30 text-xs font-semibold text-mist-100 shadow-soft">{initials}</span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-mist-100">{user?.name}</p>
            <p className="truncate text-xs text-mist-500">{user?.is_demo ? 'Demo account' : user?.email || `${user?.auth_provider} sign-in`}</p>
          </div>
          <button onClick={() => { logout(); nav('/login') }} className="rounded-md p-1.5 text-mist-400 hover:bg-ink-700 hover:text-mist-100" title="Sign out" aria-label="Sign out"><LogOut size={16} /></button>
        </div>
      </div>
    </nav>
  )

  return (
    <div className="min-h-screen bg-ink-900">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-ink-700 bg-ink-950 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="relative h-full w-72 border-r border-ink-700 bg-ink-950">
            <button className="absolute right-3 top-4 text-mist-400" onClick={() => setOpen(false)} aria-label="Close menu"><X size={20} /></button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-ink-700 bg-ink-900/90 px-4 backdrop-blur sm:px-6">
          <button className="rounded-md p-1.5 text-mist-300 hover:bg-ink-700 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
          <div className="lg:hidden"><Logo withText={false} /></div>
          <div className="flex-1" />
          {user?.is_demo && <span className="chip hidden bg-accent-violet/10 text-accent-violet ring-accent-violet/30 sm:inline-flex">Demo account · synthetic sample data</span>}
          <ModeSwitch />
        </header>
        <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8"><Outlet /></main>
      </div>
    </div>
  )
}
