import { useId } from 'react'

export default function Logo({ size = 30, withText = true }) {
  const id = `mg-${useId().replace(/:/g, '')}`
  return (
    <span className="group inline-flex items-center gap-2.5">
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="transition-transform duration-500 group-hover:rotate-[8deg]">
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#67e8f9" /><stop offset=".5" stopColor="#c4b5fd" /><stop offset="1" stopColor="#f9a8d4" /></linearGradient>
        </defs>
        <rect width="32" height="32" rx="9" fill="#0e0e13" /><rect x="0.5" y="0.5" width="31" height="31" rx="8.5" fill="none" stroke="rgba(255,255,255,0.1)" />
        <path d="M16 5l9 3.5v6.8c0 5.6-3.8 10-9 11.7-5.2-1.7-9-6.1-9-11.7V8.5L16 5z" fill="rgba(196,181,253,0.12)" stroke={`url(#${id})`} strokeWidth="2.1" strokeLinejoin="round" />
        <path d="M11.5 16l3 3 6-6.5" fill="none" stroke={`url(#${id})`} strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {withText && <span className="text-[15px] font-semibold tracking-[0.18em] text-mist-100">MOD<span className="text-gradient">GUARD</span></span>}
    </span>
  )
}
