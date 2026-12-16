import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowRight, Eye, EyeOff, Lock, Mail, User, ShieldCheck, Radar, BarChart3, FlaskConical } from 'lucide-react'
import Logo from '../components/Logo'
import { ErrorNote, Spinner } from '../components/ui'
import { InstagramGlyph, YouTubeGlyph } from '../components/PlatformIcons'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'

const emailOk = (e) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e)

function Field({ label, icon: Icon, error, right, ...props }) {
  return (
    <div>
      <label className="label" htmlFor={props.id}>{label}</label>
      <div className="relative">
        <Icon size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-mist-500" />
        <input {...props} className={`input pl-9 ${right ? 'pr-10' : ''} ${error ? 'border-[#a9363f] focus:border-[#c2414a] focus:ring-[#c2414a]/20' : ''}`} aria-invalid={!!error} />
        {right}
      </div>
      {error && <p className="mt-1 text-xs text-[#f08a7e]">{error}</p>}
    </div>
  )
}

export default function Login({ initialTab = 'login' }) {
  const [tab, setTab] = useState(initialTab)
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [info, setInfo] = useState(null)
  const [busy, setBusy] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [oauthCfg, setOauthCfg] = useState({ instagram: false, youtube: false })
  const { user, acceptSession } = useAuth()
  const nav = useNavigate()
  const loc = useLocation()
  const [params] = useSearchParams()

  useEffect(() => { setTab(initialTab) }, [initialTab])
  useEffect(() => { if (user) nav(loc.state?.from || '/dashboard', { replace: true }) }, [user, nav, loc.state])
  useEffect(() => { api('/oauth/config').then(setOauthCfg).catch(() => {}) }, [])
  useEffect(() => { if (params.get('oauth_error')) setServerError(`${params.get('platform') === 'youtube' ? 'YouTube' : 'Instagram'} sign-in failed: ${params.get('oauth_error')}`) }, [params])

  const set = (k) => (e) => { setForm({ ...form, [k]: e.target.value }); setErrors({ ...errors, [k]: undefined }) }
  const switchTab = (t) => { setTab(t); setErrors({}); setServerError(''); setInfo(null); nav(t === 'login' ? '/login' : t === 'register' ? '/register' : '/forgot-password', { replace: true }) }

  const validate = () => {
    const e = {}
    if (tab === 'register' && form.name.trim().length < 2) e.name = 'Enter your name (at least 2 characters)'
    if (!emailOk(form.email)) e.email = 'Enter a valid email address'
    if (tab !== 'forgot') {
      if (!form.password) e.password = 'Password is required'
      else if (tab === 'register' && (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))) e.password = 'At least 8 characters with a letter and a number'
    }
    if (tab === 'register' && form.confirm !== form.password) e.confirm = 'Passwords do not match'
    setErrors(e)
    return !Object.keys(e).length
  }

  const submit = async (ev) => {
    ev.preventDefault()
    setServerError(''); setInfo(null)
    if (!validate()) return
    setBusy('form')
    try {
      if (tab === 'login') acceptSession(await api('/auth/login', { method: 'POST', body: { email: form.email, password: form.password } }))
      else if (tab === 'register') acceptSession(await api('/auth/register', { method: 'POST', body: { name: form.name, email: form.email, password: form.password } }))
      else setInfo(await api('/auth/forgot-password', { method: 'POST', body: { email: form.email } }))
    } catch (e) { setServerError(e.message) } finally { setBusy('') }
  }

  const oauth = async (platform) => {
    setServerError(''); setBusy(platform)
    try {
      const { authorize_url } = await api(`/oauth/${platform}/start?purpose=login`)
      window.location.assign(authorize_url)
    } catch (e) { setServerError(e.message); setBusy('') }
  }

  const demo = async () => {
    setBusy('demo'); setServerError('')
    try { acceptSession(await api('/auth/demo', { method: 'POST' })) } catch (e) { setServerError(e.message) } finally { setBusy('') }
  }

  return (
    <div className="flex min-h-screen bg-ink-900">
      {/* Brand panel */}
      <div className="relative hidden w-[46%] flex-col justify-between overflow-hidden border-r border-ink-700 bg-ink-950 p-12 lg:flex">
        <div className="pointer-events-none absolute inset-0 opacity-[0.35]" style={{ backgroundImage: 'radial-gradient(circle at 1px 1px, #223050 1px, transparent 0)', backgroundSize: '28px 28px' }} />
        <div className="relative"><Logo size={34} /></div>
        <div className="relative max-w-md">
          <h1 className="text-3xl font-semibold leading-tight tracking-tight text-mist-100">Protect your community without silencing honest feedback.</h1>
          <p className="mt-4 text-[15px] leading-relaxed text-mist-300">MODGUARD separates harassment, threats and spam from genuine criticism across Instagram and YouTube — and explains every recommendation so you stay in control.</p>
          <ul className="mt-8 space-y-4">
            {[
              [ShieldCheck, 'Explainable moderation', 'Every flag comes with a reason, severity and confidence.'],
              [Radar, 'Harassment intelligence', 'Spot repeated targeting and similar abuse across posts.'],
              [BarChart3, 'Community health', 'Sentiment, trends and moderation history in one place.'],
            ].map(([I, t, d]) => (
              <li key={t} className="flex gap-3">
                <span className="mt-0.5 rounded-lg bg-ink-700 p-2 text-accent-cyan"><I size={16} /></span>
                <span><span className="block text-sm font-medium text-mist-100">{t}</span><span className="text-sm text-mist-400">{d}</span></span>
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-mist-500">Uses official Meta and Google APIs only. MODGUARD never asks for your Instagram password.</p>
      </div>

      {/* Form */}
      <div className="flex flex-1 items-center justify-center px-5 py-10">
        <div className="w-full max-w-[400px] fade-in">
          <div className="mb-8 lg:hidden"><Logo size={32} /></div>
          <h2 className="text-2xl font-semibold tracking-tight">{tab === 'login' ? 'Welcome back' : tab === 'register' ? 'Create your account' : 'Reset your password'}</h2>
          <p className="mt-1.5 text-sm text-mist-400">
            {tab === 'login' ? 'Sign in to your creator workspace.' : tab === 'register' ? 'Start protecting your community in minutes.' : 'Enter your account email and we will send a reset link.'}
          </p>

          {tab !== 'forgot' && (
            <>
              <div className="mt-7 grid grid-cols-2 gap-3">
                <button type="button" onClick={() => oauth('instagram')} disabled={!!busy} className="btn-secondary py-2.5" title={oauthCfg.instagram ? 'Sign in with Instagram (Business/Creator accounts)' : 'Instagram OAuth not configured on the server yet'}>
                  {busy === 'instagram' ? <Spinner /> : <InstagramGlyph />} Instagram
                </button>
                <button type="button" onClick={() => oauth('youtube')} disabled={!!busy} className="btn-secondary py-2.5" title={oauthCfg.youtube ? 'Sign in with Google / YouTube' : 'Google OAuth not configured on the server yet'}>
                  {busy === 'youtube' ? <Spinner /> : <YouTubeGlyph />} YouTube
                </button>
              </div>
              {(!oauthCfg.instagram || !oauthCfg.youtube) && (
                <p className="mt-2 text-[11px] text-mist-500">
                  {[!oauthCfg.instagram && 'Instagram', !oauthCfg.youtube && 'YouTube'].filter(Boolean).join(' and ')} sign-in needs developer credentials on the server (see README).
                </p>
              )}
              <div className="my-6 flex items-center gap-3 text-xs text-mist-500"><span className="h-px flex-1 bg-ink-600" />or continue with email<span className="h-px flex-1 bg-ink-600" /></div>
            </>
          )}
          {tab === 'forgot' && <div className="h-6" />}

          <form onSubmit={submit} noValidate className="space-y-4">
            {tab === 'register' && <Field id="name" label="Full name" icon={User} value={form.name} onChange={set('name')} error={errors.name} autoComplete="name" placeholder="Priya Raman" />}
            <Field id="email" label="Email" type="email" icon={Mail} value={form.email} onChange={set('email')} error={errors.email} autoComplete="email" placeholder="you@example.com" />
            {tab !== 'forgot' && (
              <Field id="password" label="Password" type={showPw ? 'text' : 'password'} icon={Lock} value={form.password} onChange={set('password')} error={errors.password}
                autoComplete={tab === 'login' ? 'current-password' : 'new-password'} placeholder={tab === 'register' ? 'At least 8 characters' : '••••••••'}
                right={<button type="button" onClick={() => setShowPw(!showPw)} className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-mist-500 hover:text-mist-200" aria-label={showPw ? 'Hide password' : 'Show password'}>{showPw ? <EyeOff size={15} /> : <Eye size={15} />}</button>} />
            )}
            {tab === 'register' && <Field id="confirm" label="Confirm password" type={showPw ? 'text' : 'password'} icon={Lock} value={form.confirm} onChange={set('confirm')} error={errors.confirm} autoComplete="new-password" placeholder="Repeat password" />}
            {tab === 'login' && <div className="flex justify-end"><button type="button" onClick={() => switchTab('forgot')} className="text-xs text-accent-lavender hover:underline">Forgot password?</button></div>}

            <ErrorNote>{serverError}</ErrorNote>
            {info && (
              <div className="rounded-lg border border-[#1a5350] bg-[#0f3331]/60 px-3 py-2 text-sm text-[#9fe5d3]">
                {info.message}
                {info.dev_reset_link && <p className="mt-1 text-xs text-mist-300">Development mode (no email service configured): <Link className="text-accent-lavender underline" to={info.dev_reset_link.replace(/^https?:\/\/[^/]+/, '')}>open reset link</Link></p>}
              </div>
            )}

            <button type="submit" className="btn-primary w-full py-2.5" disabled={!!busy}>
              {busy === 'form' ? <Spinner /> : null}
              {tab === 'login' ? 'Sign in' : tab === 'register' ? 'Create account' : 'Send reset link'} {busy !== 'form' && <ArrowRight size={16} />}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-mist-400">
            {tab === 'login' ? <>New to MODGUARD? <button onClick={() => switchTab('register')} className="font-medium text-accent-lavender hover:underline">Create an account</button></>
              : <>Already have an account? <button onClick={() => switchTab('login')} className="font-medium text-accent-lavender hover:underline">Sign in</button></>}
          </p>

          <div className="mt-8 rounded-lg border border-dashed border-ink-500 px-4 py-3">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="flex items-center gap-1.5 text-sm font-medium text-mist-100"><FlaskConical size={14} className="text-accent-violet" /> Explore the demo</p>
                <p className="mt-0.5 text-xs text-mist-400">Separate demo account with synthetic sample comments. Not a platform login.</p>
              </div>
              <button onClick={demo} className="btn-ghost shrink-0 border border-ink-500" disabled={!!busy}>{busy === 'demo' ? <Spinner /> : 'Try demo'}</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
