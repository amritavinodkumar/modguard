/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        ink: { 950: '#070b16', 900: '#0b1120', 850: '#0e1527', 800: '#111a2e', 700: '#18233b', 600: '#223050', 500: '#2e3d60' },
        mist: { 100: '#e6ebf5', 200: '#c9d2e3', 300: '#9aa6bd', 400: '#7584a0', 500: '#566381' },
        accent: { lavender: '#b8b0ff', violet: '#cdb8ff', cyan: '#8ee6f2' },
      },
      boxShadow: {
        // Layered "3D" depth: top highlight, bottom inner shade, soft ambient + contact shadow
        card: 'inset 0 1px 0 0 rgba(255,255,255,0.06), inset 0 -1px 0 0 rgba(0,0,0,0.35), 0 2px 4px -1px rgba(0,0,0,0.45), 0 14px 32px -14px rgba(0,0,0,0.75)',
        'card-hover': 'inset 0 1px 0 0 rgba(255,255,255,0.09), inset 0 -1px 0 0 rgba(0,0,0,0.35), 0 4px 8px -2px rgba(0,0,0,0.5), 0 22px 40px -16px rgba(0,0,0,0.85), 0 0 0 1px rgba(184,176,255,0.10)',
        raised: 'inset 0 1px 0 0 rgba(255,255,255,0.45), inset 0 -2px 0 0 rgba(20,16,60,0.25), 0 1px 2px rgba(0,0,0,0.4), 0 6px 16px -6px rgba(184,176,255,0.55)',
        pressed: 'inset 0 2px 4px rgba(20,16,60,0.35), 0 1px 1px rgba(0,0,0,0.3)',
        soft: 'inset 0 1px 0 0 rgba(255,255,255,0.07), 0 1px 2px rgba(0,0,0,0.4), 0 4px 10px -6px rgba(0,0,0,0.6)',
      },
    },
  },
  plugins: [],
}
