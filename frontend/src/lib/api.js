// Thin fetch wrapper. Only the MODGUARD session token is stored client-side;
// platform OAuth tokens and API keys live exclusively on the backend.
const TOKEN_KEY = 'modguard_session'

// "Keep me signed in" stores the session on this device; otherwise it ends when the browser is closed.
export const getToken = () => localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY)
export const setToken = (t, keep = true) => {
  localStorage.removeItem(TOKEN_KEY); sessionStorage.removeItem(TOKEN_KEY)
  if (t) (keep ? localStorage : sessionStorage).setItem(TOKEN_KEY, t)
}

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status }
}

// The platform chosen in the top bar ('' = all, 'instagram', 'youtube'). Every read of comments, posts,
// statistics and history is limited to it, so each page shows only that platform.
let scope = ''
export const setScope = (s) => { scope = s || '' }
const SCOPED = /^\/(comments|posts|dashboard|analytics\/health|intelligence|moderation\/history)(\?|$)/

export async function api(path, { method = 'GET', body, form, signal } = {}) {
  if (scope && method === 'GET' && SCOPED.test(path) && !/[?&]scope=/.test(path)) path += `${path.includes('?') ? '&' : '?'}scope=${scope}`
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let payload
  if (form) payload = form
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
  let res
  try {
    res = await fetch(`/api${path}`, { method, headers, body: payload, signal })
  } catch (e) {
    if (e.name === 'AbortError') throw e
    throw new ApiError('Cannot reach the MODGUARD server. Is the backend running on port 8000?', 0)
  }
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    if (res.status === 401 && token) window.dispatchEvent(new Event('modguard:unauthorized'))
    const detail = typeof data.detail === 'string' ? data.detail : Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join('; ') : `Request failed (${res.status})`
    throw new ApiError(detail, res.status)
  }
  return data
}

export const qs = (o) => {
  const p = new URLSearchParams()
  Object.entries(o).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined) p.set(k, v) })
  const s = p.toString()
  return s ? `?${s}` : ''
}
