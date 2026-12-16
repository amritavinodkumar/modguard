export default function Logo({ size = 28, withText = true }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
        <defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#25304d" /><stop offset="1" stopColor="#141c30" /></linearGradient></defs><rect width="32" height="32" rx="8" fill="url(#lg)" /><rect x="0.5" y="0.5" width="31" height="31" rx="7.5" fill="none" stroke="rgba(255,255,255,0.08)" />
        <path d="M16 5l9 3.5v6.8c0 5.6-3.8 10-9 11.7-5.2-1.7-9-6.1-9-11.7V8.5L16 5z" fill="none" stroke="#b8b0ff" strokeWidth="2.2" strokeLinejoin="round" />
        <path d="M11.5 16l3 3 6-6.5" fill="none" stroke="#8ee6f2" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {withText && <span className="text-[15px] font-semibold tracking-[0.14em] text-mist-100">MODGUARD</span>}
    </span>
  )
}
