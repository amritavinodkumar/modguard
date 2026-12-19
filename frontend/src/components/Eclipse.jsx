import { useEffect, useRef } from 'react'

// "Eclipse" backdrop: a dark planet with a pink rim above, a dark planet with a blue rim below and a soft flare
// where they meet. `strong` is the sign-in page; `app` is the signed-in pages (the top rim sits just under the
// page title and scrolls with the page, see Layout); the default is a faint version for small pages.
// The planets drift a little towards the mouse (off for reduced motion and touch screens).
export default function Eclipse({ strong = false, app = false, innerRef }) {
  const layer = useRef(null)
  useEffect(() => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || !window.matchMedia?.('(pointer: fine)').matches) return
    let frame = 0, tx = 0, ty = 0, x = 0, y = 0
    const onMove = (e) => { tx = (e.clientX / window.innerWidth - 0.5) * 24; ty = (e.clientY / window.innerHeight - 0.5) * 16 }
    const tick = () => {
      x += (tx - x) * 0.05; y += (ty - y) * 0.05
      if (layer.current) layer.current.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`
      frame = requestAnimationFrame(tick)
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    frame = requestAnimationFrame(tick)
    return () => { window.removeEventListener('pointermove', onMove); cancelAnimationFrame(frame) }
  }, [])
  return (
    <div ref={innerRef} className={`eclipse ${strong ? 'eclipse-strong' : app ? 'eclipse-app' : 'eclipse-soft'}`} aria-hidden="true">
      <div ref={layer} className="absolute inset-0 will-change-transform">
        <div className="planet planet-top" />
        <div className="planet planet-bottom" />
        <div className="eclipse-flare" />
      </div>
      <div className="eclipse-grain" />
    </div>
  )
}
