/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      // Every colour is a CSS variable (see index.css) so the whole site can switch between dark and light.
      colors: {
        white: 'rgb(var(--white) / <alpha-value>)', black: 'rgb(var(--black) / <alpha-value>)',  // overlays: in light mode "white" tints darken and "black" wells lighten
        ink: { 950: 'rgb(var(--ink-950) / <alpha-value>)', 900: 'rgb(var(--ink-900) / <alpha-value>)', 850: 'rgb(var(--ink-850) / <alpha-value>)', 800: 'rgb(var(--ink-800) / <alpha-value>)', 700: 'rgb(var(--ink-700) / <alpha-value>)', 600: 'rgb(var(--ink-600) / <alpha-value>)', 500: 'rgb(var(--ink-500) / <alpha-value>)' },
        mist: { 100: 'rgb(var(--mist-100) / <alpha-value>)', 200: 'rgb(var(--mist-200) / <alpha-value>)', 300: 'rgb(var(--mist-300) / <alpha-value>)', 400: 'rgb(var(--mist-400) / <alpha-value>)', 500: 'rgb(var(--mist-500) / <alpha-value>)' },
        accent: { cyan: 'rgb(var(--cyan) / <alpha-value>)', lavender: 'rgb(var(--lavender) / <alpha-value>)', pink: 'rgb(var(--pink) / <alpha-value>)' },
        tint: { cyan: 'rgb(var(--tint-cyan) / <alpha-value>)', lav: 'rgb(var(--tint-lav) / <alpha-value>)', pink: 'rgb(var(--tint-pink) / <alpha-value>)', rose: 'rgb(var(--tint-rose) / <alpha-value>)' },
        good: 'rgb(var(--good) / <alpha-value>)', warn: 'rgb(var(--warn) / <alpha-value>)', bad: 'rgb(var(--bad) / <alpha-value>)',
        orange: 'rgb(var(--orange) / <alpha-value>)', rose: 'rgb(var(--rose) / <alpha-value>)', danger: 'rgb(var(--danger) / <alpha-value>)',
      },
      boxShadow: {
        card: 'var(--shadow-card)',
        glow: '0 0 0 1px rgba(196,181,253,0.25), 0 10px 40px -12px rgba(196,181,253,0.35), 0 4px 18px -8px rgba(103,232,249,0.25)',
        soft: 'var(--shadow-soft)',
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
