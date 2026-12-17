// Slow-moving aurora of cyan, lavender and pink light behind the whole app, plus a faint grid.
export default function Background() {
  return (
    <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-ink-900" aria-hidden="true">
      <div className="absolute -left-[10%] -top-[20%] h-[60vh] w-[55vw] animate-float rounded-full bg-accent-cyan/[0.14] blur-[120px]" />
      <div className="absolute -right-[10%] top-[5%] h-[55vh] w-[45vw] animate-float-slow rounded-full bg-accent-lavender/[0.16] blur-[120px]" />
      <div className="absolute -bottom-[25%] left-[25%] h-[55vh] w-[50vw] animate-float rounded-full bg-accent-pink/[0.12] blur-[130px] [animation-delay:-9s]" />
      <div className="absolute inset-0 opacity-[0.5] [background-image:linear-gradient(rgba(255,255,255,0.025)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.025)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:radial-gradient(ellipse_at_top,black_20%,transparent_75%)]" />
    </div>
  )
}
