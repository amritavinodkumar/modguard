import { Link } from 'react-router-dom'
import { FlaskConical, Radio } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export default function ModeBanner({ empty }) {
  const { user } = useAuth()
  const live = user?.active_mode === 'live'
  const connected = Object.keys(user?.connected || {})
  return (
    <div className="mb-5 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-ink-600/70 bg-ink-850 px-4 py-2.5 text-sm">
      {live ? <Radio size={15} className="text-accent-cyan" /> : <FlaskConical size={15} className="text-accent-violet" />}
      <span className="font-medium text-mist-100">{live ? 'Live Account mode' : 'Dataset mode'}</span>
      <span className="text-mist-400">
        {live
          ? connected.length ? `Showing comments fetched from your connected ${connected.join(' & ')} account(s) via official APIs.` : 'No platform account connected yet.'
          : 'Showing uploaded datasets and synthetic sample comments (not real user data).'}
      </span>
      {live && !connected.length && <Link to="/accounts" className="ml-auto text-accent-lavender hover:underline">Connect an account →</Link>}
      {!live && empty && <Link to="/analysis" className="ml-auto text-accent-lavender hover:underline">Load sample comments →</Link>}
    </div>
  )
}
