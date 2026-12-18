export const CATEGORY_LABEL = {
  safe: 'Safe', criticism: 'Constructive criticism', negative_opinion: 'Negative opinion', sarcasm: 'Sarcasm',
  joke: 'Joke / banter', spam: 'Spam', profanity: 'Profanity', harassment: 'Harassment', hate_speech: 'Hate speech',
  threat: 'Threat', sexual: 'Sexual', blocked_term: 'Blocked term',
}
export const HARMFUL = ['harassment', 'hate_speech', 'threat', 'sexual', 'profanity', 'blocked_term']
export const ALL_CATEGORIES = Object.keys(CATEGORY_LABEL)
export const SEVERITIES = ['none', 'low', 'medium', 'high', 'critical']

// Status-style chips (reserved for severity / risk); always paired with a text label.
const NEUTRAL = 'bg-white/[0.04] text-mist-300 ring-white/10'
const CYAN = 'bg-accent-cyan/10 text-tint-cyan ring-accent-cyan/30'
const LAV = 'bg-accent-lavender/10 text-tint-lav ring-accent-lavender/30'
const AMBER = 'bg-warn/10 text-warn ring-warn/30'
const ORANGE = 'bg-orange/10 text-orange ring-orange/30'
const ROSE = 'bg-bad/10 text-bad ring-bad/30'
const CRIT = 'bg-danger/20 text-tint-rose ring-danger/50'
export const SEVERITY_STYLE = { none: NEUTRAL, low: CYAN, medium: AMBER, high: ROSE, critical: CRIT }
export const SENTIMENT_STYLE = {
  positive: 'bg-good/10 text-good ring-good/30',
  neutral: NEUTRAL,
  negative: 'bg-accent-pink/10 text-tint-pink ring-accent-pink/30',
}
export const CATEGORY_STYLE = (c) =>
  ['threat', 'hate_speech'].includes(c) ? CRIT
  : ['harassment', 'sexual', 'blocked_term'].includes(c) ? ROSE
  : c === 'spam' ? AMBER
  : c === 'profanity' ? ORANGE
  : c === 'criticism' ? CYAN
  : ['sarcasm', 'joke'].includes(c) ? LAV
  : NEUTRAL

export const ACTION_LABEL = { approve: 'Approve', review: 'Review', hide: 'Hide', reject: 'Reject', hold: 'Hold for review', delete: 'Delete', unhide: 'Unhide', restore: 'Restore' }

// Chart palette: cyan, lavender, pink, amber. Validated on a #0f0f14 surface with the dataviz palette
// validator (lightness band, chroma, colour-blind separation, contrast: all pass).
export const SERIES = ['#0f9fb4', '#8a73ec', '#d9579a', '#c98a1c']
export const SENTIMENT_COLORS = { positive: '#0f9fb4', neutral: '#62626f', negative: '#8a73ec' }
// Fixed meaning everywhere: harmful = pink, spam = amber, criticism = cyan
export const RISK_COLORS = { harmful: '#d9579a', spam: '#c98a1c', criticism: '#0f9fb4', negative: '#8a73ec', positive: '#0f9fb4' }

export const fmtDate = (s) => (s ? new Date(s.endsWith('Z') || s.includes('+') ? s : s + 'Z').toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—')
export const fmtShortDate = (s) => (s ? new Date(s).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '')
export const pct = (n, d) => (d ? Math.round((100 * n) / d) : 0)
export const titleCase = (s) => (s || '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

// YouTube display names already start with "@"; never show "@@name".
export const handle = (name) => '@' + String(name || 'unknown').replace(/^@+/, '')

// What "remove" does for each source (mirrors backend resolve_remove)
export const removeLabel = (source) =>
  source === 'youtube' ? 'Reject on YouTube' : source === 'instagram' ? 'Delete on Instagram' : 'Mark removed in MODGUARD'

export const ENGINE_LABEL = (e) => (e === 'demo' ? 'built-in rules (Gemini unavailable)' : e === 'gemini' ? 'Gemini AI' : e === 'n8n' ? 'n8n workflow' : e || '—')

export function timeAgo(d) {
  if (!d) return 'never'
  const s = Math.max(0, Math.round((Date.now() - new Date(d).getTime()) / 1000))
  if (s < 10) return 'just now'
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return `${Math.floor(s / 86400)}d ago`
}

export const PLATFORM_NAME = { youtube: 'YouTube', instagram: 'Instagram' }
