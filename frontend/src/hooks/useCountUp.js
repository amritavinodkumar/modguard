import { useEffect, useRef, useState } from 'react'

// Animates a number from its previous value to `target` (ease-out), for live-feeling stats.
export function useCountUp(target, duration = 900) {
  const [val, setVal] = useState(0)
  const from = useRef(0)
  useEffect(() => {
    const to = Number(target) || 0
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { setVal(to); from.current = to; return }
    const start = performance.now(), a = from.current
    let raf
    const step = (t) => {
      const p = Math.min(1, (t - start) / duration), e = 1 - Math.pow(1 - p, 3)
      setVal(Math.round(a + (to - a) * e))
      if (p < 1) raf = requestAnimationFrame(step)
      else from.current = to
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [target, duration])
  return val
}
