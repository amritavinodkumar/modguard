import { createContext, useCallback, useContext, useState } from 'react'
import { CheckCircle2, AlertTriangle, Info, X } from 'lucide-react'

const Ctx = createContext(() => {})
export const useToast = () => useContext(Ctx)

export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((message, type = 'success') => {
    const id = Math.random().toString(36).slice(2)
    setItems((xs) => [...xs, { id, message, type }])
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), type === 'error' ? 7000 : 4000)
  }, [])
  const Icon = { success: CheckCircle2, error: AlertTriangle, info: Info }
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="fixed bottom-5 right-5 z-[60] flex w-[360px] max-w-[calc(100vw-2.5rem)] flex-col gap-2" role="status" aria-live="polite">
        {items.map((t) => {
          const I = Icon[t.type] || Info
          return (
            <div key={t.id} className="fade-in card flex items-start gap-3 px-4 py-3 text-sm">
              <I size={18} className={t.type === 'error' ? 'text-[#f08a7e]' : t.type === 'info' ? 'text-accent-lavender' : 'text-[#4fd1b5]'} />
              <p className="flex-1 text-mist-100">{t.message}</p>
              <button onClick={() => setItems((xs) => xs.filter((x) => x.id !== t.id))} className="text-mist-400 hover:text-mist-100" aria-label="Dismiss"><X size={16} /></button>
            </div>
          )
        })}
      </div>
    </Ctx.Provider>
  )
}
