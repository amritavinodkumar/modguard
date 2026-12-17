import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { useAuth } from './AuthContext'
import { useToast } from '../components/Toast'

// Keeps MODGUARD current: pulls new comments from connected accounts every few minutes while the tab is open.
// YouTube quota: one sync costs roughly 10 units (10,000/day free), so a 5-minute interval stays well inside it.
const INTERVAL_MS = 5 * 60 * 1000
const MIN_GAP_MS = 2 * 60 * 1000
const KEY = 'modguard_last_sync'

const Ctx = createContext({ version: 0, syncing: false, lastSync: null, hasAccounts: false, syncNow: () => {}, bump: () => {} })
export const useSync = () => useContext(Ctx)

export function SyncProvider({ children }) {
  const { user } = useAuth()
  const toast = useToast()
  const [syncing, setSyncing] = useState(false)
  const [lastSync, setLastSync] = useState(() => localStorage.getItem(KEY))
  const [version, setVersion] = useState(0)
  const [, tick] = useState(0)
  const busy = useRef(false)
  const hasAccounts = !!user && Object.keys(user.connected || {}).length > 0

  const syncNow = useCallback(async (manual = false) => {
    if (busy.current) return
    busy.current = true
    setSyncing(true)
    try {
      const r = await api('/accounts/sync', { method: 'POST' })
      setLastSync(r.synced_at)
      localStorage.setItem(KEY, r.synced_at)
      r.accounts.filter((a) => a.error).forEach((a) => toast(`${a.platform === 'youtube' ? 'YouTube' : 'Instagram'} sync failed: ${a.error}`, 'error'))
      if (r.new) toast(`${r.new} new comment${r.new === 1 ? '' : 's'} synced and analysed`, 'success')
      else if (manual) toast('Up to date: no new comments', 'info')
      if (r.new || manual) setVersion((v) => v + 1)
    } catch (e) {
      if (manual) toast(e.message, 'error')
    } finally {
      busy.current = false
      setSyncing(false)
    }
  }, [toast])

  useEffect(() => {
    if (!hasAccounts) return
    const due = () => { const l = localStorage.getItem(KEY); return !l || Date.now() - new Date(l).getTime() > MIN_GAP_MS }
    if (due()) syncNow()
    const id = setInterval(() => { if (document.visibilityState === 'visible') syncNow() }, INTERVAL_MS)
    const onVis = () => { if (document.visibilityState === 'visible' && due()) syncNow() }
    document.addEventListener('visibilitychange', onVis)
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', onVis) }
  }, [hasAccounts, syncNow])

  // re-render every 20s so "synced 3m ago" stays accurate
  useEffect(() => { const id = setInterval(() => tick((n) => n + 1), 20000); return () => clearInterval(id) }, [])

  // lets pages force a refresh of other views after they change data themselves
  const bump = useCallback(() => setVersion((v) => v + 1), [])

  return <Ctx.Provider value={{ version, syncing, lastSync, hasAccounts, syncNow, bump }}>{children}</Ctx.Provider>
}
