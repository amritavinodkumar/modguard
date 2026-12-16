import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from '../lib/api'

const AuthCtx = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(!!getToken())

  const refresh = useCallback(async () => {
    if (!getToken()) { setUser(null); setLoading(false); return }
    try { setUser(await api('/auth/me')) } catch { setToken(null); setUser(null) } finally { setLoading(false) }
  }, [])

  useEffect(() => { refresh() }, [refresh])
  useEffect(() => {
    const onUnauth = () => { setToken(null); setUser(null) }
    window.addEventListener('modguard:unauthorized', onUnauth)
    return () => window.removeEventListener('modguard:unauthorized', onUnauth)
  }, [])

  const acceptSession = (s) => { setToken(s.access_token); setUser(s.user) }
  const logout = () => { setToken(null); setUser(null) }
  const setMode = async (mode) => setUser(await api('/auth/mode', { method: 'PUT', body: { mode } }))

  return <AuthCtx.Provider value={{ user, setUser, loading, acceptSession, logout, refresh, setMode }}>{children}</AuthCtx.Provider>
}

export const useAuth = () => useContext(AuthCtx)
