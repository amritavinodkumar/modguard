import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowRight, AtSign, Eye, EyeOff, Lock, Mail, User, ShieldCheck, Radar, BarChart3 } from 'lucide-react'
import Logo from '../components/Logo'
import Eclipse from '../components/Eclipse'
import { ErrorNote, RevealText, Spinner, ThemeToggle } from '../components/ui'
import { InstagramGlyph, YouTubeGlyph } from '../components/PlatformIcons'
import { LegalLinks } from './Legal'
import { api } from '../lib/api'
import { APP_VERSION } from '../lib/version'
import { useAuth } from '../context/AuthContext'

const emailOk = (e) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e)
const usernameOk = (u) => /^[a-z0-9](?:[a-z0-9._]{1,28}[a-z0-9])$/.test(u.trim().replace(/^@/, '').toLowerCase())

function Field({ label, icon: Icon, error, right, ...props }) {
  return (
    <div>
      <label className="label" htmlFor={props.id}>{label}</label>
      <div className="relative">
        <Icon size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-mist-500" />
        <input {...props} className={`input pl-9 ${right ? 'pr-10' : ''} ${error ? 'border-bad/60 focus:border-bad focus:ring-bad/20' : ''}`} aria-invalid={!!error} />
        {right}
      </div>
      {error && <p className="mt-1 text-xs text-bad">{error}</p>}
    </div>
  )
}

const FEATURES = [
  [ShieldCheck, 'Explainable moderation', 'Every flag comes with a reason, severity and confidence.', 'text-accent-cyan'],
  [Radar, 'Harassment intelligence', 'Spot repeated targeting and similar abuse across posts.', 'text-accent-lavender'],
  [BarChart3, 'Community health', 'Sentiment, trends and moderation history in one place.', 'text-accent-pink'],
]

function Feature({ I, t, d, c }) {
  return (
    <li className="card card-lift flex gap-3.5 p-4">
      <span className={`mt-0.5 h-fit rounded-xl bg-white/[0.05] p-2 ring-1 ring-inset ring-white/10 ${c}`}><I size={16} /></span>
      <span><span className="block text-sm font-medium text-mist-100">{t}</span><span className="text-sm text-mist-400">{d}</span></span>
    </li>
  )
}

export default function Login({ initialTab = 'login' }) {
  const [tab, setTab] = useState(initialTab)
  const [form, setForm] = useState({ name: '', email: '', username: '', password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [info, setInfo] = useState(null)
  const [busy, setBusy] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [keep, setKeep] = useState(false)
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
    if (tab === 'register') {
      if (!emailOk(form.email)) e.email = 'Enter a valid email address'
      if (form.username.trim() && !usernameOk(form.username)) e.username = '3–30 letters, numbers, dots or underscores'
    } else if (!form.email.trim()) e.email = tab === 'login' ? 'Enter your email or username' : 'Enter your email or username'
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
      if (tab === 'login') await acceptSession(await api('/auth/login', { method: 'POST', body: { identifier: form.email.trim(), password: form.password } }), { keep, fresh: !keep })
      else if (tab === 'register') acceptSession(await api('/auth/register', { method: 'POST', body: { name: form.name, email: form.email, username: form.username.trim() || null, password: form.password } }))
      else setInfo(await api('/auth/forgot-password', { method: 'POST', body: { email: form.email.trim() } }))
    } catch (e) { setServerError(e.message) } finally { setBusy('') }
  }

  const oauth = async (platform) => {
    setServerError(''); setBusy(platform)
    try {
      const { authorize_url } = await api(`/oauth/${platform}/start?purpose=login`)
      sessionStorage.setItem('modguard_keep', keep ? '1' : '0')
      window.location.assign(authorize_url)
    } catch (e) { setServerError(e.message); setBusy('') }
  }

  return (
    <div className="relative min-h-screen overflow-x-hidden">
      <Eclipse strong />
      <header className="relative z-20 mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-8">
        <Logo size={34} />
        <ThemeToggle />
      </header>
      <main className="relative z-10 mx-auto flex max-w-6xl flex-col items-center px-5 pb-10 sm:px-8">
        <p className="eyebrow fade-in mb-5 flex items-center gap-2"><span className="live-dot" /> Real-time comment protection</p>
        <h1 className="max-w-3xl text-center text-4xl font-light leading-[1.08] tracking-tight text-mist-100 sm:text-5xl lg:text-[58px]">
          <RevealText text="Protect your community" delay={0.35} /><br />
          <RevealText className="font-normal" wordClassName="text-gradient" text="without silencing honest feedback." delay={0.6} />
        </h1>
        <p className="fade-in mt-5 max-w-xl text-center text-[15px] leading-relaxed text-mist-300 [animation-delay:.9s]">MODGUARD separates harassment, threats and spam from genuine criticism on your Instagram and YouTube, and explains every recommendation so you stay in control.</p>

        <div className="mt-10 grid w-full items-center gap-6 lg:grid-cols-[1fr_430px_1fr]">
          <ul className="stagger order-2 hidden space-y-3 lg:order-1 lg:block">
            {FEATURES.slice(0, 2).map(([I, t, d, c]) => <Feature key={t} I={I} t={t} d={d} c={c} />)}
          </ul>
          <div className="order-1 mx-auto w-full max-w-[430px] lg:order-2">
        <div className="card-hero rise-late w-full p-8">
          <h2 className="text-2xl font-semibold tracking-tight text-mist-100">{tab === 'login' ? 'Welcome back' : tab === 'register' ? 'Create your account' : 'Reset your password'}</h2>
          <p className="mt-1.5 text-sm text-mist-400">
            {tab === 'login' ? 'Sign in to your creator workspace.' : tab === 'register' ? 'Start protecting your community in minutes.' : 'Enter your account email or username and we will send a reset link.'}
          </p>

          {tab !== 'forgot' && (
            <>
              <div className="mt-7 grid grid-cols-2 gap-3">
                <button type="button" onClick={() => oauth('instagram')} disabled={!!busy} className="btn-secondary py-2.5 hover:text-accent-pink" title={oauthCfg.instagram ? 'Sign in with Instagram (Business/Creator accounts)' : 'Instagram sign-in is not available yet'}>
                  {busy === 'instagram' ? <Spinner /> : <InstagramGlyph />} Instagram
                </button>
                <button type="button" onClick={() => oauth('youtube')} disabled={!!busy} className="btn-secondary py-2.5 hover:text-bad" title={oauthCfg.youtube ? 'Sign in with Google / YouTube' : 'YouTube sign-in is not available yet'}>
                  {busy === 'youtube' ? <Spinner /> : <YouTubeGlyph />} YouTube
                </button>
              </div>
              {oauthCfg.setup_hints && (!oauthCfg.instagram || !oauthCfg.youtube) && (
                <p className="mt-2 text-[11px] text-mist-500">
                  {[!oauthCfg.instagram && 'Instagram', !oauthCfg.youtube && 'YouTube'].filter(Boolean).join(' and ')} sign-in needs developer credentials on the server (see README).
                </p>
              )}
              <div className="my-6 flex items-center gap-3 text-xs text-mist-500"><span className="h-px flex-1 bg-white/10" />or use your MODGUARD password<span className="h-px flex-1 bg-white/10" /></div>
            </>
          )}
          {tab === 'forgot' && <div className="h-6" />}

          <form onSubmit={submit} noValidate className="space-y-4">
            {tab === 'register' && <Field id="name" label="Full name" icon={User} value={form.name} onChange={set('name')} error={errors.name} autoComplete="name" placeholder="Priya Raman" />}
            {tab === 'register'
              ? <>
                  <Field id="email" label="Email" type="email" icon={Mail} value={form.email} onChange={set('email')} error={errors.email} autoComplete="email" placeholder="you@example.com" />
                  <Field id="username" label="Username (optional)" icon={AtSign} value={form.username} onChange={set('username')} error={errors.username} autoComplete="username" placeholder="priya.creates" />
                </>
              : <Field id="email" label="Email or username" type="text" icon={User} value={form.email} onChange={set('email')} error={errors.email} autoComplete="username" autoCapitalize="none" spellCheck={false} placeholder="you@example.com or username" />}
            {tab !== 'forgot' && (
              <Field id="password" label="Password" type={showPw ? 'text' : 'password'} icon={Lock} value={form.password} onChange={set('password')} error={errors.password}
                autoComplete={tab === 'login' ? 'current-password' : 'new-password'} placeholder={tab === 'register' ? 'At least 8 characters' : '••••••••'}
                right={<button type="button" onClick={() => setShowPw(!showPw)} className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-mist-500 hover:text-mist-200" aria-label={showPw ? 'Hide password' : 'Show password'}>{showPw ? <EyeOff size={15} /> : <Eye size={15} />}</button>} />
            )}
            {tab === 'register' && <Field id="confirm" label="Confirm password" type={showPw ? 'text' : 'password'} icon={Lock} value={form.confirm} onChange={set('confirm')} error={errors.confirm} autoComplete="new-password" placeholder="Repeat password" />}
            {tab === 'login' && (
              <div className="flex items-center justify-between gap-3">
                <label className="flex cursor-pointer items-center gap-2 text-xs text-mist-300" title="Without this, you start with a fresh, empty workspace every time you sign in">
                  <input type="checkbox" className="h-3.5 w-3.5 accent-accent-lavender" checked={keep} onChange={(e) => setKeep(e.target.checked)} />
                  Keep me signed in
                </label>
                <button type="button" onClick={() => switchTab('forgot')} className="link text-xs">Forgot password?</button>
              </div>
            )}
            {tab === 'login' && <p className="-mt-2 text-[11px] text-mist-500">{keep ? 'Your analysis stays saved on this device.' : 'Each sign-in starts fresh: earlier analysis is cleared. Your connected accounts stay connected.'}</p>}

            <ErrorNote>{serverError}</ErrorNote>
            {info && (
              <div className="rounded-xl border border-good/25 bg-good/[0.06] px-3.5 py-2.5 text-sm text-good">
                {info.message}
                {info.dev_reset_link && <p className="mt-1 text-xs text-mist-300">Development mode (no email service configured): <Link className="link underline" to={info.dev_reset_link.replace(/^https?:\/\/[^/]+/, '')}>open reset link</Link></p>}
              </div>
            )}

            <button type="submit" className="btn-cta w-full justify-between py-1.5" disabled={!!busy}>
              <span className="flex items-center gap-2">{busy === 'form' ? <Spinner /> : null}{tab === 'login' ? 'Sign in' : tab === 'register' ? 'Create account' : 'Send reset link'}</span>
              <span className="cta-chip"><ArrowRight size={16} /></span>
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-mist-400">
            {tab === 'login' ? <>New to MODGUARD? <button onClick={() => switchTab('register')} className="link">Create an account</button></>
              : <>Already have an account? <button onClick={() => switchTab('login')} className="link">Sign in</button></>}
          </p>
          {tab === 'register' && <p className="mt-3 text-center text-xs text-mist-500">By creating an account you agree to the <Link to="/terms" className="link">Terms of service</Link> and <Link to="/privacy" className="link">Privacy policy</Link>.</p>}
        </div>
          </div>
          <ul className="stagger order-3 hidden space-y-3 lg:block">
            <Feature I={FEATURES[2][0]} t={FEATURES[2][1]} d={FEATURES[2][2]} c={FEATURES[2][3]} />
            <Feature I={Lock} t="Your passwords stay yours" d="Uses official Meta and Google sign-in. MODGUARD never asks for your Instagram password." c="text-good" />
          </ul>
        </div>
        <footer className="mt-10 flex flex-col items-center gap-2 text-center">
          <p className="text-xs text-mist-500">Uses official Meta and Google APIs only. MODGUARD never asks for your Instagram password.</p>
          <LegalLinks className="justify-center" />
          <p className="text-[10px] text-mist-500">Version {APP_VERSION}</p>
        </footer>
      </main>
    </div>
  )
}
