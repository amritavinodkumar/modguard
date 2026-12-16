/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        ink: { 950: '#070b16', 900: '#0b1120', 850: '#0e1527', 800: '#111a2e', 700: '#18233b', 600: '#223050', 500: '#2e3d60' },
        mist: { 100: '#e6ebf5', 200: '#c9d2e3', 300: '#9aa6bd', 400: '#7584a0', 500: '#566381' },
        accent: { blue: '#4f86e8', violet: '#8b7cf0', cyan: '#2bb3c8' },
      },
      boxShadow: { card: '0 1px 0 0 rgba(255,255,255,0.03) inset, 0 8px 24px -12px rgba(0,0,0,0.5)' },
    },
  },
  plugins: [],
}
