/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        // near-black neutrals (no blue cast)
        ink: { 950: '#040406', 900: '#07070a', 850: '#0b0b0f', 800: '#101015', 700: '#17171e', 600: '#22222b', 500: '#30303b' },
        mist: { 100: '#f2f2f6', 200: '#d6d6de', 300: '#a9a9b6', 400: '#838391', 500: '#62626f' },
        // brand accents: used at 40-60% opacity on the dark surface
        accent: { cyan: '#67e8f9', lavender: '#c4b5fd', pink: '#f9a8d4' },
        // status text (always paired with a label)
        good: '#5eead4', warn: '#fcd34d', bad: '#fda4af',
      },
      boxShadow: {
        card: 'inset 0 1px 0 0 rgba(255,255,255,0.06), 0 1px 2px rgba(0,0,0,0.6), 0 18px 40px -20px rgba(0,0,0,0.9)',
        glow: '0 0 0 1px rgba(196,181,253,0.25), 0 10px 40px -12px rgba(196,181,253,0.35), 0 4px 18px -8px rgba(103,232,249,0.25)',
        soft: 'inset 0 1px 0 0 rgba(255,255,255,0.06), 0 1px 2px rgba(0,0,0,0.5)',
      },
      keyframes: {
        float: { '0%,100%': { transform: 'translate3d(0,0,0) scale(1)' }, '50%': { transform: 'translate3d(4%,-3%,0) scale(1.08)' } },
        rise: { from: { opacity: 0, transform: 'translateY(10px)' }, to: { opacity: 1, transform: 'none' } },
        shimmer: { from: { backgroundPosition: '-200% 0' }, to: { backgroundPosition: '200% 0' } },
        sheen: { from: { backgroundPosition: '0% 50%' }, to: { backgroundPosition: '200% 50%' } },
      },
      animation: {
        float: 'float 18s ease-in-out infinite',
        'float-slow': 'float 26s ease-in-out infinite reverse',
        rise: 'rise .45s cubic-bezier(.2,.7,.2,1) both',
        shimmer: 'shimmer 1.6s linear infinite',
        sheen: 'sheen 6s linear infinite',
      },
    },
  },
  plugins: [],
}
