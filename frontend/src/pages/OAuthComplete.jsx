import { useEffect, useRef, useState } from 'react'
import Eclipse from '../components/Eclipse'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ErrorNote, ThemeToggle } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../context/AuthContext'

// Receives the one-time code from the backend OAuth callback and exchanges it for a session.
export default function OAuthComplete() {
  const [params] = useSearchParams()
  const { acceptSession } = useAuth()
  const nav = useNavigate()
  const [err, setErr] = useState('')
  const ran = useRef(false)
  useEffect(() => {
    if (ran.current) return
    ran.current = true
    api('/auth/oauth-exchange', { method: 'POST', body: { code: params.get('code') || '' } })
      .then(async (s) => {
        const keep = sessionStorage.getItem('modguard_keep') === '1'
        sessionStorage.removeItem('modguard_keep')
        await acceptSession(s, { keep, fresh: !keep })
        nav('/dashboard', { replace: true })
      })
      .catch((e) => setErr(e.message))
  }, [params, acceptSession, nav])
  return (
    <div className="relative flex min-h-screen items-center justify-center px-5">
      <Eclipse />
      <div className="fixed right-4 top-4 z-30"><ThemeToggle /></div>
      {err ? <div className="w-full max-w-sm space-y-4"><ErrorNote>{err}</ErrorNote><Link to="/login" className="btn-secondary w-full">Back to sign in</Link></div> : <div className="card flex items-center gap-3 px-6 py-4 text-sm text-mist-300"><span className="live-dot busy" /> Completing sign-in…</div>}
    </div>
  )
}
