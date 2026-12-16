import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Loading, ErrorNote } from '../components/ui'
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
      .then((s) => { acceptSession(s); nav('/dashboard', { replace: true }) })
      .catch((e) => setErr(e.message))
  }, [params, acceptSession, nav])
  return (
    <div className="flex min-h-screen items-center justify-center bg-ink-900 px-5">
      {err ? <div className="w-full max-w-sm space-y-4"><ErrorNote>{err}</ErrorNote><Link to="/login" className="btn-secondary w-full">Back to sign in</Link></div> : <Loading label="Completing sign-in…" />}
    </div>
  )
}
