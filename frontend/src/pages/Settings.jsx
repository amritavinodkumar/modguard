import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle2, CircleDashed, Save } from 'lucide-react'
import { Card, ErrorNote, Modal, PageHeader, Spinner } from '../components/ui'
import { useToast } from '../components/Toast'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'

const Row = ({ ok, label, detail, okText = 'Configured', offText = 'Not configured' }) => (
  <li className="flex items-start gap-3 py-2.5">
    {ok ? <CheckCircle2 size={17} className="mt-0.5 text-[#4fd1b5]" /> : <CircleDashed size={17} className="mt-0.5 text-mist-500" />}
    <div className="flex-1"><p className="text-sm font-medium">{label}</p><p className="text-xs text-mist-400">{detail}</p></div>
    <span className={`text-xs ${ok ? 'text-[#4fd1b5]' : 'text-mist-500'}`}>{ok ? okText : offText}</span>
  </li>
)

export default function SettingsPage() {
  const { user, setUser, logout } = useAuth()
  const toast = useToast()
  const nav = useNavigate()
  const [health, setHealth] = useState(null)
  const [name, setName] = useState(user.name)
  const [pw, setPw] = useState({ current_password: '', new_password: '' })
  const [err, setErr] = useState(''), [busy, setBusy] = useState(''), [del, setDel] = useState(false)
  useEffect(() => { api('/health').then(setHealth).catch(() => {}) }, [])

  const saveName = async () => { setBusy('name'); try { setUser(await api('/auth/profile', { method: 'PUT', body: { name } })); toast('Profile updated') } catch (e) { toast(e.message, 'error') } finally { setBusy('') } }
  const savePw = async () => {
    setErr('')
    if (pw.new_password.length < 8 || !/[A-Za-z]/.test(pw.new_password) || !/\d/.test(pw.new_password)) return setErr('New password needs 8+ characters with a letter and a number.')
    setBusy('pw')
    try { await api('/auth/password', { method: 'PUT', body: pw }); toast('Password updated'); setPw({ current_password: '', new_password: '' }) } catch (e) { setErr(e.message) } finally { setBusy('') }
  }
  const deleteAccount = async () => { try { await api('/auth/account', { method: 'DELETE' }); logout(); nav('/login') } catch (e) { toast(e.message, 'error') } }
  const i = health?.integrations || {}
  const engine = health?.analysis_engine?.active
  const ml = health?.analysis_engine?.ml
  const mlVerified = health?.analysis_engine?.ml_thresholds_verified
  const llmLabel = engine === 'gemini' ? 'Gemini API' : engine === 'n8n' ? 'n8n workflow → Gemini' : null
  const engineLabel = !health ? '…'
    : ml ? `Local ML models + rules; uncertain comments → ${llmLabel || 'human review (no Gemini configured)'}`
    : engine === 'demo' ? 'Demo rule-based analyzer' : llmLabel || '…'

  return (
    <div className="fade-in max-w-3xl">
      <PageHeader title="Settings" subtitle="Profile, security and integration status." />
      <div className="space-y-4">
        <Card title="Profile">
          <div className="grid gap-4 sm:grid-cols-2">
            <div><label className="label" htmlFor="nm">Display name</label><input id="nm" className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} /></div>
            <div><label className="label">Email</label><input className="input opacity-70" value={user.email || '—'} disabled /></div>
          </div>
          <p className="mt-2 text-xs text-mist-500">Signed in via {user.auth_provider}{user.is_demo ? ' (demo account — synthetic data only)' : ''}.</p>
          <button className="btn-secondary mt-4" onClick={saveName} disabled={busy === 'name' || name.trim().length < 2}>{busy === 'name' ? <Spinner /> : <Save size={14} />} Save profile</button>
        </Card>
        {!user.is_demo && (
          <Card title="Password" subtitle={user.auth_provider !== 'password' ? 'You signed up with a platform account; you can add a password for email sign-in.' : undefined}>
            <div className="grid gap-4 sm:grid-cols-2">
              {user.auth_provider === 'password' && <div><label className="label" htmlFor="cp">Current password</label><input id="cp" type="password" className="input" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} autoComplete="current-password" /></div>}
              <div><label className="label" htmlFor="np">New password</label><input id="np" type="password" className="input" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} autoComplete="new-password" /></div>
            </div>
            <div className="mt-3"><ErrorNote>{err}</ErrorNote></div>
            <button className="btn-secondary mt-3" onClick={savePw} disabled={busy === 'pw'}>{busy === 'pw' && <Spinner />} Update password</button>
          </Card>
        )}
        <Card title="Integrations & AI engine" subtitle="Server-side configuration (backend/.env). Keys are never exposed to the browser.">
          <p className="mb-2 text-sm">Active analysis engine: <span className="font-semibold text-accent-cyan">{engineLabel}</span></p>
          <ul className="divide-y divide-ink-700">
            <Row ok={ml} okText="Loaded" offText="Not found" label="Local ML models" detail={`backend/ml/models — offensive-language model (Tamil, Tanglish, English) and spam model. They only recommend; uncertain comments go to Gemini or to your review.${ml && !mlVerified ? ' Warning: the decision thresholds were tuned on different model files; re-run scripts/tune_thresholds.py.' : ''}`} />
            <Row ok={i.gemini} label="Gemini API" detail={ml
              ? 'GEMINI_API_KEY — classifies only the comments the ML models are unsure about. If it is missing or fails, those comments go to your review.'
              : 'GEMINI_API_KEY — LLM classification with structured JSON output. Falls back to the demo analyzer on failure.'} />
            <Row ok={i.n8n} label="n8n workflow" detail="N8N_WEBHOOK_URL — routes comment batches through the n8n workflow (n8n/modguard_workflow.json)." />
            <Row ok={i.instagram} label="Instagram (Meta) OAuth" detail="INSTAGRAM_APP_ID / INSTAGRAM_APP_SECRET — Instagram API with Instagram Login." />
            <Row ok={i.youtube} label="Google OAuth / YouTube Data API" detail="GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET — YouTube Data API v3." />
          </ul>
        </Card>
        {!user.is_demo && (
          <Card title="Danger zone">
            <div className="flex items-center justify-between gap-4"><p className="text-sm text-mist-300">Permanently delete your account, connected-account tokens, comments, datasets and history.</p><button className="btn-danger shrink-0" onClick={() => setDel(true)}>Delete account</button></div>
          </Card>
        )}
      </div>
      <Modal open={del} onClose={() => setDel(false)} title="Delete your account?" footer={<><button className="btn-ghost" onClick={() => setDel(false)}>Cancel</button><button className="btn-danger" onClick={deleteAccount}>Delete permanently</button></>}>
        <p className="text-sm text-mist-300">This cannot be undone. Comments already moderated on Instagram/YouTube are not affected.</p>
      </Modal>
    </div>
  )
}
