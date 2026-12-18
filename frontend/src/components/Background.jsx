import { useEffect, useRef } from 'react'

// Slow-moving aurora of cyan, lavender and pink light behind the whole app, plus a faint grid.
// The light also drifts a little towards the mouse, so the page feels alive (off for reduced motion / touch).
export default function Background() {
  const layer = useRef(null)
  useEffect(() => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || !window.matchMedia?.('(pointer: fine)').matches) return
    let frame = 0, tx = 0, ty = 0, x = 0, y = 0
    const onMove = (e) => { tx = (e.clientX / window.innerWidth - 0.5) * 40; ty = (e.clientY / window.innerHeight - 0.5) * 30 }
    const tick = () => {
      x += (tx - x) * 0.05; y += (ty - y) * 0.05 // ease towards the pointer
      if (layer.current) layer.current.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`
      frame = requestAnimationFrame(tick)
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    frame = requestAnimationFrame(tick)
    return () => { window.removeEventListener('pointermove', onMove); cancelAnimationFrame(frame) }
  }, [])
  return (
    <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-ink-900" aria-hidden="true">
      <div ref={layer} className="absolute inset-[-40px] will-change-transform">
        <div className="absolute -left-[10%] -top-[20%] h-[60vh] w-[55vw] animate-float rounded-full bg-accent-cyan/[0.14] blur-[120px]" />
        <div className="absolute -right-[10%] top-[5%] h-[55vh] w-[45vw] animate-float-slow rounded-full bg-accent-lavender/[0.16] blur-[120px]" />
        <div className="absolute -bottom-[25%] left-[25%] h-[55vh] w-[50vw] animate-float rounded-full bg-accent-pink/[0.12] blur-[130px] [animation-delay:-9s]" />
      </div>
      <div className="absolute inset-0 opacity-[0.5] [background-image:linear-gradient(rgb(var(--white)/0.03)_1px,transparent_1px),linear-gradient(90deg,rgb(var(--white)/0.03)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:radial-gradient(ellipse_at_top,black_20%,transparent_75%)]" />
    </div>
  )
}
