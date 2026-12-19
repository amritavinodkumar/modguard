import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, ExternalLink, Link2Off, RefreshCw, ShieldCheck } from 'lucide-react'
import { Card, ErrorNote, LiveDot, Loading, Modal, PageHeader, Spinner } from '../components/ui'
import { InstagramGlyph, YouTubeGlyph } from '../components/PlatformIcons'
import { useToast } from '../components/Toast'
import { api } from '../lib/api'
import { fmtDate, timeAgo } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import { useSync } from '../context/SyncContext'

const META = {
  instagram: { name: 'Instagram', Glyph: InstagramGlyph, api: 'Instagram API with Unified Login (Meta)', perms: ['instagram_basic — profile & media', 'instagram_manage_comments — read, hide & delete comments'], req: 'Requires an Instagram professional account (Business or Creator). You sign in on Meta’s page with Instagram or Facebook.', manage: 'https://www.instagram.com/accounts/manage_access/' },
  youtube: { name: 'YouTube', Glyph: YouTubeGlyph, api: 'Google OAuth 2.0 + YouTube Data API v3', perms: ['openid, email, profile — identify your Google account', 'youtube.force-ssl — read comments on your videos & set moderation status'], req: 'Requires a Google account with a YouTube channel.', manage: 'https://myaccount.google.com/permissions' },
}

function AccountCard({ platform, acct, configured, setupHints, onChange }) {
  const m = META[platform]
  const toast = useToast()
  const { refresh } = useAuth()
  const { lastSync } = useSync()
  const [busy, setBusy] = useState(''), [confirm, setConfirm] = useState(false), [err, setErr] = useState('')
  const connect = async () => {
    setBusy('connect'); setErr('')
    try { const { authorize_url } = await api(`/oauth/${platform}/start?purpose=connect`); window.location.assign(authorize_url) } catch (e) { setErr(e.message); setBusy('') }
  }
  const disconnect = async () => {
    setBusy('disc')
    try { const r = await api(`/accounts/${platform}`, { method: 'DELETE' }); toast(r.message); setConfirm(false); onChange(); refresh() } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }
  const resync = async () => {
    setBusy('sync')
    try { await api(`/accounts/${platform}/refresh`, { method: 'POST' }); toast('Account details refreshed'); onChange() } catch (e) { toast(e.message, 'error'); onChange() } finally { setBusy('') }
  }
  const status = acct?.status
  const glow = platform === 'instagram' ? 'from-accent-pink/40' : 'from-rose/40'
  return (
    <Card className="card-lift overflow-hidden">
      <span className={`pointer-events-none absolute -right-16 -top-16 h-40 w-40 rounded-full bg-gradient-to-br ${glow} to-transparent blur-3xl ${acct ? 'opacity-70' : 'opacity-30'}`} />
      <div className="relative flex items-start gap-4">
        <span className={`rounded-2xl bg-white/[0.05] p-3 ring-1 ring-inset ring-white/10 ${platform === 'instagram' ? 'text-accent-pink' : 'text-bad'}`}><m.Glyph size={24} /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold">{m.name}</h2>
            {!acct ? <span className="chip bg-white/[0.05] text-mist-400 ring-white/10">Not connected</span>
              : status === 'connected' ? <span className="chip bg-good/10 text-good ring-good/30"><LiveDot className="mr-1 !h-1.5 !w-1.5" /> Connected · live</span>
              : <span className="chip bg-bad/10 text-bad ring-bad/30"><AlertTriangle size={11} /> {status === 'expired' ? 'Token expired' : 'Error'}</span>}
          </div>
          <p className="mt-0.5 text-xs text-mist-400">{m.api}</p>
        </div>
      </div>

      {acct ? (
        <div className="relative mt-5 space-y-4">
          <div className="panel flex items-center gap-3 p-3">
            {acct.profile_picture ? <img src={acct.profile_picture} alt="" className="h-11 w-11 rounded-full object-cover ring-2 ring-accent-lavender/40" referrerPolicy="no-referrer" /> : <div className="h-11 w-11 rounded-full bg-white/[0.07]" />}
            <div className="min-w-0 flex-1">
              <p className="truncate font-medium">{acct.display_name || acct.username}</p>
              <p className="truncate text-xs text-mist-400">{platform === 'instagram' ? `@${acct.username} · ${acct.account_type || 'professional'}` : acct.username}</p>
            </div>
          </div>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div className="panel p-3"><dt className="text-xs text-mist-400">{platform === 'youtube' ? 'Subscribers' : 'Followers'}</dt><dd className="mt-0.5 font-semibold tabular-nums">{acct.followers?.toLocaleString() ?? 'Hidden'}</dd></div>
            <div className="panel p-3"><dt className="text-xs text-mist-400">{platform === 'youtube' ? 'Videos' : 'Posts'}</dt><dd className="mt-0.5 font-semibold tabular-nums">{acct.media_count ?? '—'}</dd></div>
          </dl>
          <div className="text-xs text-mist-400">
            <p>Connected {fmtDate(acct.connected_at)}{lastSync ? ` · comments synced ${timeAgo(lastSync)}` : ''} · Token {platform === 'youtube' ? 'auto-refreshes' : `valid until ${fmtDate(acct.token_expires_at)} (auto-renewed when used)`}</p>
            <p className="mt-1 break-words">Granted scopes: {acct.scopes || '—'}</p>
          </div>
          {acct.last_error && <ErrorNote>{acct.last_error}</ErrorNote>}
          <div className="flex flex-wrap gap-2">
            {status !== 'connected' && <button className="btn-primary" onClick={connect} disabled={!!busy}>{busy === 'connect' ? <Spinner /> : null}Reconnect</button>}
            <button className="btn-secondary" onClick={resync} disabled={!!busy}>{busy === 'sync' ? <Spinner /> : <RefreshCw size={14} />} Refresh details</button>
            <button className="btn border border-bad/30 text-bad hover:-translate-y-0.5 hover:bg-bad/10" onClick={() => setConfirm(true)} disabled={!!busy}><Link2Off size={14} /> Disconnect</button>
          </div>
        </div>
      ) : (
        <div className="relative mt-5 space-y-4">
          <div>
            <p className="text-xs font-medium text-mist-300">Permissions requested</p>
            <ul className="mt-1.5 space-y-1 text-xs text-mist-400">{m.perms.map((p) => <li key={p} className="flex gap-2"><ShieldCheck size={13} className="mt-px shrink-0 text-accent-cyan" />{p}</li>)}</ul>
            <p className="mt-2 text-xs text-mist-500">{m.req}</p>
          </div>
          {!configured && <div className="rounded-xl border border-warn/25 bg-warn/[0.06] px-3 py-2 text-xs text-warn">{setupHints ? <>Not configured on this server yet. Add the developer credentials to <code>backend/.env</code> (see README).</> : <>Connecting {m.name} is not available yet. Please check back soon.</>}</div>}
          <ErrorNote>{err}</ErrorNote>
          <button className="btn-primary" onClick={connect} disabled={!!busy || !configured}>{busy === 'connect' ? <Spinner /> : <m.Glyph size={16} />} Connect {m.name}</button>
        </div>
      )}
      <Modal open={confirm} onClose={() => setConfirm(false)} title={`Disconnect ${m.name}?`}
        footer={<><button className="btn-ghost" onClick={() => setConfirm(false)}>Cancel</button><button className="btn-danger" onClick={disconnect} disabled={!!busy}>{busy === 'disc' && <Spinner />}Disconnect</button></>}>
        <p className="text-sm text-mist-300">MODGUARD will delete its stored access token{platform === 'youtube' ? ' and revoke Google access' : ''}. All of its {m.name} comments, analysed posts and moderation history are also deleted from MODGUARD, so its numbers go back to 0. Nothing is changed on {m.name} itself.</p>
        <a href={m.manage} target="_blank" rel="noreferrer noopener" className="mt-3 inline-flex items-center gap-1 text-xs link">Also manage app access on {m.name} <ExternalLink size={12} /></a>
      </Modal>
    </Card>
  )
}

export default function Accounts() {
  const [d, setD] = useState(null), [err, setErr] = useState('')
  const [params, setParams] = useSearchParams()
  const toast = useToast()
  const { refresh } = useAuth()
  const load = () => api('/accounts').then(setD).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])
  useEffect(() => {
    if (params.get('connected')) { toast(`${META[params.get('connected')]?.name} connected. Pulling in your latest comments…`); localStorage.removeItem('modguard_last_sync'); refresh() }
    if (params.get('oauth_error')) toast(`Connection failed: ${params.get('oauth_error')}`, 'error')
    if (params.get('connected') || params.get('oauth_error')) setParams({}, { replace: true })
  }, []) // eslint-disable-line
  if (err) return <ErrorNote>{err}</ErrorNote>
  if (!d) return <Loading />
  const by = Object.fromEntries(d.accounts.map((a) => [a.platform, a]))
  return (
    <div className="stagger">
      <PageHeader eyebrow="Configure" title="Connected Accounts" subtitle="Link Instagram and YouTube with their official sign-in. Nothing is analysed until you choose a post in Post Analysis; after that, MODGUARD keeps the posts you chose up to date every few minutes." />
      <div className="grid gap-4 lg:grid-cols-2">
        <AccountCard platform="instagram" acct={by.instagram} configured={d.configured.instagram} setupHints={d.setup_hints} onChange={load} />
        <AccountCard platform="youtube" acct={by.youtube} configured={d.configured.youtube} setupHints={d.setup_hints} onChange={load} />
      </div>
      <Card className="mt-4" title="How MODGUARD handles your accounts">
        <ul className="grid gap-3 text-sm text-mist-300 sm:grid-cols-2 [&>li]:flex [&>li]:gap-2.5">
          <li><ShieldCheck size={15} className="mt-0.5 shrink-0 text-accent-cyan" />MODGUARD never sees or stores your Instagram or Google password — sign-in happens on Meta/Google pages.</li>
          <li><ShieldCheck size={15} className="mt-0.5 shrink-0 text-accent-lavender" />Access tokens are encrypted at rest on the server and are never sent to your browser.</li>
          <li><ShieldCheck size={15} className="mt-0.5 shrink-0 text-accent-pink" />Only comments on your own posts/videos can be read or moderated — this is a platform rule.</li>
          <li><ShieldCheck size={15} className="mt-0.5 shrink-0 text-good" />Every moderation action needs your confirmation; nothing is hidden or deleted automatically.</li>
        </ul>
      </Card>
    </div>
  )
}
