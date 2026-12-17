import { useState } from 'react'
import Background from '../components/Background'
import { Link, useSearchParams } from 'react-router-dom'
import Logo from '../components/Logo'
import { ErrorNote, Spinner, ThemeToggle } from '../components/ui'
import { api } from '../lib/api'

export default function ResetPassword() {
  const [params] = useSearchParams()
  const [pw, setPw] = useState(''), [pw2, setPw2] = useState('')
  const [err, setErr] = useState(''), [done, setDone] = useState(''), [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setErr('')
    if (pw.length < 8 || !/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return setErr('Password needs at least 8 characters with a letter and a number.')
    if (pw !== pw2) return setErr('Passwords do not match.')
    setBusy(true)
    try { setDone((await api('/auth/reset-password', { method: 'POST', body: { token: params.get('token') || '', password: pw } })).message) } catch (e2) { setErr(e2.message) } finally { setBusy(false) }
  }
  return (
    <div className="relative flex min-h-screen items-center justify-center px-5">
      <Background />
      <div className="fixed right-4 top-4 z-30"><ThemeToggle /></div>
      <div className="card fade-in w-full max-w-sm p-8 shadow-glow">
        <Logo />
        <h1 className="mt-6 text-xl font-semibold">Choose a new password</h1>
        {done ? (
          <div className="mt-4 space-y-4"><p className="text-sm text-good">{done}</p><Link to="/login" className="btn-primary w-full">Go to sign in</Link></div>
        ) : (
          <form onSubmit={submit} className="mt-5 space-y-4">
            <div><label className="label" htmlFor="pw">New password</label><input id="pw" type="password" className="input" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" /></div>
            <div><label className="label" htmlFor="pw2">Confirm password</label><input id="pw2" type="password" className="input" value={pw2} onChange={(e) => setPw2(e.target.value)} autoComplete="new-password" /></div>
            <ErrorNote>{err}</ErrorNote>
            <button className="btn-primary w-full" disabled={busy}>{busy && <Spinner />} Update password</button>
          </form>
        )}
      </div>
    </div>
  )
}
