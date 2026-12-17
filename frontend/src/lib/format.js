export const CATEGORY_LABEL = {
  safe: 'Safe', criticism: 'Constructive criticism', negative_opinion: 'Negative opinion', sarcasm: 'Sarcasm',
  joke: 'Joke / banter', spam: 'Spam', profanity: 'Profanity', harassment: 'Harassment', hate_speech: 'Hate speech',
  threat: 'Threat', sexual: 'Sexual', blocked_term: 'Blocked term',
}
export const HARMFUL = ['harassment', 'hate_speech', 'threat', 'sexual', 'profanity', 'blocked_term']
export const ALL_CATEGORIES = Object.keys(CATEGORY_LABEL)
export const SEVERITIES = ['none', 'low', 'medium', 'high', 'critical']

// Status-style colors (reserved for severity / risk); always paired with a text label.
export const SEVERITY_STYLE = {
  none: 'bg-ink-700 text-mist-300 ring-ink-500',
  low: 'bg-[#1c2b45] text-[#8fb4f0] ring-[#2c4470]',
  medium: 'bg-[#3a2e14] text-[#e8b851] ring-[#5c4719]',
  high: 'bg-[#40201f] text-[#f08a7e] ring-[#6a2f2c]',
  critical: 'bg-[#4a1621] text-[#ff8fa3] ring-[#7a2236]',
}
export const SENTIMENT_STYLE = {
  positive: 'bg-[#0f3331] text-[#4fd1b5] ring-[#1a5350]',
  neutral: 'bg-ink-700 text-mist-300 ring-ink-500',
  negative: 'bg-[#3b1e26] text-[#f0899a] ring-[#5e2a37]',
}
export const CATEGORY_STYLE = (c) =>
  ['threat', 'hate_speech'].includes(c) ? 'bg-[#4a1621] text-[#ff8fa3] ring-[#7a2236]'
  : ['harassment', 'sexual', 'blocked_term'].includes(c) ? 'bg-[#40201f] text-[#f08a7e] ring-[#6a2f2c]'
  : c === 'spam' ? 'bg-[#3a2e14] text-[#e8b851] ring-[#5c4719]'
  : c === 'profanity' ? 'bg-[#3a2a1a] text-[#e3a06a] ring-[#5c3f22]'
  : c === 'criticism' ? 'bg-[#1c2b45] text-[#8fb4f0] ring-[#2c4470]'
  : ['sarcasm', 'joke'].includes(c) ? 'bg-[#2a2448] text-[#b3a8f5] ring-[#40386b]'
  : 'bg-ink-700 text-mist-300 ring-ink-500'

export const ACTION_LABEL = { approve: 'Approve', review: 'Review', hide: 'Hide', reject: 'Reject', hold: 'Hold for review', delete: 'Delete', unhide: 'Unhide', restore: 'Restore' }

// Chart palette — validated (dark surface #111a2e) with the dataviz palette validator.
export const SERIES = ['#338ced', '#e76624', '#00a888', '#d28e05', '#9887ef']
export const SENTIMENT_COLORS = { positive: '#00a888', neutral: '#6b7894', negative: '#eb6263' }

export const fmtDate = (s) => (s ? new Date(s.endsWith('Z') || s.includes('+') ? s : s + 'Z').toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—')
export const fmtShortDate = (s) => (s ? new Date(s).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '')
export const pct = (n, d) => (d ? Math.round((100 * n) / d) : 0)
export const titleCase = (s) => (s || '').replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

// YouTube display names already start with "@"; never show "@@name".
export const handle = (name) => '@' + String(name || 'unknown').replace(/^@+/, '')

// What "remove" does for each source (mirrors backend resolve_remove)
export const removeLabel = (source) =>
  source === 'youtube' ? 'Reject on YouTube' : source === 'instagram' ? 'Delete on Instagram' : 'Delete in MODGUARD'
