import { createContext, useCallback, useContext, useEffect, useState } from 'react'

// Dark is MODGUARD's default look; the choice is remembered on this device.
const KEY = 'modguard_theme'
const ThemeCtx = createContext({ theme: 'dark', toggle: () => {} })

export function initialTheme() {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved === 'light' || saved === 'dark') return saved
  } catch { /* storage blocked */ }
  return 'dark'
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(initialTheme)

  useEffect(() => {
    document.documentElement.classList.toggle('light', theme === 'light')
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'light' ? '#f5f6fa' : '#07070a')
    try { localStorage.setItem(KEY, theme) } catch { /* ignore */ }
  }, [theme])

  const toggle = useCallback(() => {
    const root = document.documentElement
    root.classList.add('theme-switching')
    setTheme((t) => (t === 'light' ? 'dark' : 'light'))
    setTimeout(() => root.classList.remove('theme-switching'), 400)
  }, [])

  return <ThemeCtx.Provider value={{ theme, toggle }}>{children}</ThemeCtx.Provider>
}

export const useTheme = () => useContext(ThemeCtx)

// Colours that SVG/Recharts need as literal values (they cannot read CSS variables).
export function useChartInk() {
  const light = useTheme().theme === 'light'
  return light
    ? { surface: '#ffffff', tick: '#5f5f6e', grid: 'rgba(24,24,40,0.08)', track: 'rgba(24,24,40,0.08)', cursor: 'rgba(124,58,237,0.06)',
        good: '#0f766e', warn: '#b45309', bad: '#be123c' }
    : { surface: '#0e0e13', tick: '#838391', grid: 'rgba(255,255,255,0.06)', track: 'rgba(255,255,255,0.07)', cursor: 'rgba(196,181,253,0.06)',
        good: '#5eead4', warn: '#fcd34d', bad: '#fda4af' }
}
