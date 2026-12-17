import { fileURLToPath } from 'node:url'

// Point Tailwind at this folder's config explicitly, so it never picks up a stale or different
// config depending on which folder the dev server was started from.
const config = fileURLToPath(new URL('./tailwind.config.js', import.meta.url))

export default { plugins: { tailwindcss: { config }, autoprefixer: {} } }
