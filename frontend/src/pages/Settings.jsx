import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle2, CircleDashed, RotateCcw, Save } from 'lucide-react'
import { Card, ErrorNote, Modal, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../components/Toast'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'

const Row = ({ ok, label, detail, setup, showSetup }) => (
  <li className="flex items-start gap-3 py-3">
    {ok ? <CheckCircle2 size={17} className="mt-0.5 text-good" /> : <CircleDashed size={17} className="mt-0.5 text-mist-500" />}
    <div className="flex-1">
      <p className="text-sm font-medium">{label}</p><p className="text-xs text-mist-400">{detail}</p>
      {showSetup && setup && <p className="mt-0.5 font-mono text-[11px] text-mist-500">{setup}</p>}
    </div>
    <span className={`text-xs ${ok ? 'text-good' : 'text-mist-500'}`}>{ok ? 'Active' : 'Not set up'}</span>
  </li>
)

export default function SettingsPage() {
  const { user, setUser, logout } = useAuth()
  const toast = useToast()
  const nav = useNavigate()
  const [health, setHealth] = useState(null)
  const [name, setName] = useState(user.name)
  const [username, setUsername] = useState(user.username || '')
  const [email, setEmail] = useState(user.email || '')
  const [pw, setPw] = useState({ current_password: '', new_password: '' })
  const [err, setErr] = useState(''), [busy, setBusy] = useState(''), [del, setDel] = useState(false)
  const [ai, setAi] = useState(null)
  useEffect(() => { api('/health').then(setHealth).catch(() => {}); api('/analysis/status').then(setAi).catch(() => {}) }, [])

  const saveProfile = async () => {
    setBusy('name')
    try {
      const body = { name, username: username.trim().replace(/^@/, '') }
      if (email.trim()) body.email = email.trim()
      const u = await api('/auth/profile', { method: 'PUT', body })
      setUser(u); setUsername(u.username || ''); setEmail(u.email || ''); toast('Profile updated')
    } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }
  const savePw = async () => {
    setErr('')
    if (pw.new_password.length < 8 || !/[A-Za-z]/.test(pw.new_password) || !/\d/.test(pw.new_password)) return setErr('New password needs 8+ characters with a letter and a number.')
    setBusy('pw')
    try { await api('/auth/password', { method: 'PUT', body: pw }); toast(user.has_password ? 'Password updated' : 'Password added: you can now sign in with it'); setUser({ ...user, has_password: true }); setPw({ current_password: '', new_password: '' }) } catch (e) { setErr(e.message) } finally { setBusy('') }
  }
  const [fresh, setFresh] = useState(false)
  const resetAll = async () => {
    try { const r = await api('/accounts/reset', { method: 'POST' }); toast(`Reset done: ${r.cleared.comments} comments and ${r.cleared.posts} posts cleared`); setFresh(false); setAi((a) => a && { ...a, awaiting_ai: 0, learned_examples: 0 }) } catch (e) { toast(e.message, 'error') }
  }
  const deleteAccount = async () => { try { await api('/auth/account', { method: 'DELETE' }); logout(); nav('/login') } catch (e) { toast(e.message, 'error') } }
  const i = health?.integrations || {}
  const engine = health?.analysis_engine?.active

  return (
    <div className="stagger max-w-3xl">
      <PageHeader eyebrow="Configure" title="Settings" subtitle="Profile, security and integration status." />
      <div className="space-y-4">
        <Card title="Profile & sign-in details" subtitle="Sign in with your email or username plus your MODGUARD password, on any device.">
          <div className="grid gap-4 sm:grid-cols-2">
            <div><label className="label" htmlFor="nm">Display name</label><input id="nm" className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} /></div>
            <div><label className="label" htmlFor="un">Username</label><input id="un" className="input" value={username} onChange={(e) => setUsername(e.target.value)} maxLength={31} placeholder="e.g. priya.creates" autoCapitalize="none" spellCheck={false} /></div>
            <div className="sm:col-span-2"><label className="label" htmlFor="em">Email</label><input id="em" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" autoComplete="email" /></div>
          </div>
          <p className="mt-2 text-xs text-mist-500">Account created with {user.auth_provider === 'password' ? 'email & password' : user.auth_provider}. Usernames use 3–30 letters, numbers, dots or underscores.</p>
          <button className="btn-secondary mt-4" onClick={saveProfile} disabled={busy === 'name' || name.trim().length < 2}>{busy === 'name' ? <Spinner /> : <Save size={14} />} Save details</button>
        </Card>
        <Card title={user.has_password ? 'Password' : 'Add a password'} subtitle={user.has_password ? undefined : 'You signed up with Instagram or YouTube. Add a username or email above, then a password, to sign in directly without the platform.'}>
          <div className="grid gap-4 sm:grid-cols-2">
            {user.has_password && <div><label className="label" htmlFor="cp">Current password</label><input id="cp" type="password" className="input" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} autoComplete="current-password" /></div>}
            <div><label className="label" htmlFor="np">New password</label><input id="np" type="password" className="input" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} autoComplete="new-password" /></div>
          </div>
          <div className="mt-3"><ErrorNote>{err}</ErrorNote></div>
          <button className="btn-secondary mt-3" onClick={savePw} disabled={busy === 'pw'}>{busy === 'pw' && <Spinner />} {user.has_password ? 'Update password' : 'Add password'}</button>
        </Card>
        <Card title="Integrations & AI engine" subtitle={health?.setup_hints ? 'Server-side configuration (backend/.env). Keys are never sent to the browser.' : 'What powers your analysis and platform connections.'}>
          <p className="mb-2 text-sm">Active analysis engine: <span className="font-semibold text-gradient">{engine === 'demo' ? 'Built-in rules (add a Gemini key for AI analysis)' : engine === 'gemini' ? 'Gemini AI' : engine === 'n8n' ? 'n8n workflow → Gemini' : '…'}</span></p>
          {ai && engine !== 'demo' && (
            <div className="mb-3 space-y-1 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-xs text-mist-300">
              <p>Last successful AI analysis: <span className="text-white">{ai.gemini_last_ok ? new Date(ai.gemini_last_ok).toLocaleString() : 'not since the server started'}</span></p>
              {ai.gemini_paused_until && <p className="text-warn">AI paused until {new Date(ai.gemini_paused_until).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}: Google's free {ai.gemini_pause_daily ? 'daily quota is used up' : 'per-minute limit was reached'}. New comments use the built-in rules meanwhile and are re-checked by the AI automatically afterwards.</p>}
              {ai.gemini_last_error && !ai.gemini_paused_until && <p className="text-warn">Last AI problem ({new Date(ai.gemini_last_error_at).toLocaleString()}): {ai.gemini_last_error}</p>}
              <p>{ai.awaiting_ai ? `${ai.awaiting_ai} comment(s) were checked by the built-in rules only; they are re-sent to the AI automatically every few minutes.` : 'Every waiting comment has an AI analysis.'}</p>
              <p>{ai.learned_examples ? `The AI is using ${ai.learned_examples} of your recent decisions as examples of your standards.` : 'When you approve or remove comments differently from the AI, those decisions are used as examples for future analysis.'}</p>
            </div>
          )}
          <ul className="divide-y divide-white/[0.05]">
            <Row ok={i.gemini} showSetup={health?.setup_hints} label="Gemini AI" detail="Reads each comment for meaning, sarcasm and context. If it is unavailable, the built-in rules step in until it is back." setup="GEMINI_API_KEY" />
            {(i.n8n || health?.setup_hints) && <Row ok={i.n8n} showSetup={health?.setup_hints} label="n8n workflow (optional)" detail="Routes comment batches through your own n8n workflow before Gemini. Not needed for normal use." setup="N8N_WEBHOOK_URL · n8n/modguard_workflow.json" />}
            <Row ok={i.instagram} showSetup={health?.setup_hints} label="Instagram" detail="Official Instagram API with Meta sign-in." setup="META_APP_ID · META_APP_SECRET · INSTAGRAM_CONFIG_ID · HTTPS INSTAGRAM_REDIRECT_URI" />
            <Row ok={i.youtube} showSetup={health?.setup_hints} label="YouTube" detail="Official YouTube Data API v3 with Google sign-in." setup="GOOGLE_CLIENT_ID · GOOGLE_CLIENT_SECRET" />
          </ul>
        </Card>
        <Card title="Start fresh" subtitle="Clear all analysed posts, comments and moderation history. Your account, connected platforms and preferences stay.">
          <div className="flex items-center justify-between gap-4"><p className="text-sm text-mist-300">Nothing is changed on Instagram or YouTube. Analyse posts again whenever you want.</p><button className="btn-secondary shrink-0" onClick={() => setFresh(true)}><RotateCcw size={14} /> Reset analysis</button></div>
        </Card>
        <Card title="Danger zone" className="border-bad/20">
          <div className="flex items-center justify-between gap-4"><p className="text-sm text-mist-300">Permanently delete your account, connected-account tokens, synced comments and moderation history.</p><button className="btn-danger shrink-0" onClick={() => setDel(true)}>Delete account</button></div>
        </Card>
      </div>
      <Modal open={fresh} onClose={() => setFresh(false)} title="Reset all analysis?" footer={<><button className="btn-ghost" onClick={() => setFresh(false)}>Cancel</button><button className="btn-danger" onClick={resetAll}>Reset to 0</button></>}>
        <p className="text-sm text-mist-300">This deletes every analysed post, comment and history entry in MODGUARD. Your connected accounts stay connected.</p>
      </Modal>
      <Modal open={del} onClose={() => setDel(false)} title="Delete your account?" footer={<><button className="btn-ghost" onClick={() => setDel(false)}>Cancel</button><button className="btn-danger" onClick={deleteAccount}>Delete permanently</button></>}>
        <p className="text-sm text-mist-300">This cannot be undone. Comments already moderated on Instagram/YouTube are not affected.</p>
      </Modal>
    </div>
  )
}
