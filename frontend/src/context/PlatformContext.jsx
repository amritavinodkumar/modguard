import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { setScope } from '../lib/api'
import { useAuth } from './AuthContext'

// Which platform the whole app is showing: '' (all), 'instagram' or 'youtube'. Remembered on this device.
const KEY = 'modguard_platform'
const PlatformContext = createContext({ platform: '', setPlatform: () => {} })

export function PlatformProvider({ children }) {
  const { user } = useAuth()
  const [platform, setPlatformState] = useState(() => {
    const p = localStorage.getItem(KEY) || ''
    setScope(p)
    return p
  })
  const setPlatform = (p) => {
    setScope(p)  // set before the pages re-render, so their first request is already filtered
    p ? localStorage.setItem(KEY, p) : localStorage.removeItem(KEY)
    setPlatformState(p)
  }
  // a platform that is no longer connected falls back to "All"
  useEffect(() => {
    if (platform && user && !user.connected?.[platform]) setPlatform('')
  }, [platform, user]) // eslint-disable-line react-hooks/exhaustive-deps
  const value = useMemo(() => ({ platform, setPlatform }), [platform])
  return <PlatformContext.Provider value={value}>{children}</PlatformContext.Provider>
}

export const usePlatform = () => useContext(PlatformContext)
