import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, FlaskConical, Link2, ListChecks, RefreshCw, Sparkles, Upload, Wand2 } from 'lucide-react'
import { Card, CategoryBadge, ConfidenceBar, Empty, ErrorNote, Loading, PageHeader, PlatformBadge, SentimentBadge, SeverityBadge, Spinner } from '../components/ui'
import CommentCard from '../components/CommentCard'
import ActionConfirm from '../components/ActionConfirm'
import ModeBanner from '../components/ModeBanner'
import { InstagramGlyph, YouTubeGlyph } from '../components/PlatformIcons'
import { useToast } from '../components/Toast'
import { api, qs } from '../lib/api'
import { ACTION_LABEL } from '../lib/format'
import { useAuth } from '../context/AuthContext'

function FetchPanel({ onFetched }) {
  const { user } = useAuth()
  const toast = useToast()
  const [platform, setPlatform] = useState('youtube')
  const [url, setUrl] = useState('')
  const [media, setMedia] = useState(null)
  const [mediaErr, setMediaErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const connected = user.connected?.[platform]

  useEffect(() => {
    setMedia(null); setMediaErr('')
    if (!connected) return
    api(`/accounts/${platform}/media`).then(setMedia).catch((e) => setMediaErr(e.message))
  }, [platform, connected])

  const fetchComments = async (media_id) => {
    setErr('')
    if (!media_id && !url.trim()) return setErr('Enter a post/video URL or choose one of your posts.')
    if (!media_id && platform === 'youtube' && !/(youtu\.be\/|v=|shorts\/)|^[\w-]{11}$/.test(url.trim())) return setErr('That does not look like a YouTube video URL.')
    if (!media_id && platform === 'instagram' && !/instagram\.com\/(p|reel|tv)\//.test(url)) return setErr('That does not look like an Instagram post URL.')
    setBusy(true)
    try {
      const r = await api('/accounts/fetch-comments', { method: 'POST', body: { platform, media_id, url: media_id ? null : url.trim(), analyze: true } })
      toast(`Fetched ${r.fetched} comments (${r.new} new) and analysed them with the ${r.engine} engine`)
      onFetched(r.post_id)
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  return (
    <div className="space-y-4">
      <div className="flex gap-2">
        {[['youtube', 'YouTube', YouTubeGlyph], ['instagram', 'Instagram', InstagramGlyph]].map(([k, l, G]) => (
          <button key={k} onClick={() => setPlatform(k)} className={`btn border ${platform === k ? 'border-accent-lavender/60 bg-accent-lavender/10 text-mist-100' : 'border-ink-600 text-mist-300 hover:bg-ink-700'}`}><G size={16} /> {l}</button>
        ))}
      </div>
      {!connected ? (
        <div className="rounded-lg border border-dashed border-ink-500 p-4 text-sm text-mist-300">
          Live fetching uses the official {platform === 'youtube' ? 'YouTube Data API v3' : 'Instagram API'} and needs a connected account.
          <Link to="/accounts" className="ml-1 text-accent-lavender hover:underline">Connect {platform === 'youtube' ? 'YouTube' : 'Instagram'} →</Link>
          <p className="mt-2 text-xs text-mist-500">Platforms only allow reading and moderating comments on <b>your own</b> posts/videos. MODGUARD does not scrape public pages.</p>
        </div>
      ) : (
        <>
          <div>
            <label className="label" htmlFor="posturl">{platform === 'youtube' ? 'Video URL' : 'Post URL'}</label>
            <div className="flex gap-2">
              <input id="posturl" className="input" placeholder={platform === 'youtube' ? 'https://www.youtube.com/watch?v=…' : 'https://www.instagram.com/p/…'} value={url} onChange={(e) => setUrl(e.target.value)} />
              <button className="btn-primary shrink-0" onClick={() => fetchComments()} disabled={busy}>{busy ? <Spinner /> : <Download size={15} />} Fetch & analyse</button>
            </div>
          </div>
          <ErrorNote>{err}</ErrorNote>
          <div>
            <p className="label">Or choose from your recent {platform === 'youtube' ? 'videos' : 'posts'}</p>
            <ErrorNote>{mediaErr}</ErrorNote>
            {!media && !mediaErr ? <Loading label="Loading your media…" /> : media && (
              <ul className="max-h-72 divide-y divide-ink-700 overflow-y-auto rounded-lg border border-ink-600/70">
                {media.items.length === 0 && <li className="p-4 text-sm text-mist-400">No media found on this account.</li>}
                {media.items.map((m) => (
                  <li key={m.id} className="flex items-center gap-3 px-3 py-2">
                    {m.thumbnail ? <img src={m.thumbnail} alt="" className="h-10 w-14 rounded object-cover" /> : <div className="h-10 w-14 rounded bg-ink-700" />}
                    <p className="min-w-0 flex-1 truncate text-sm">{m.title}</p>
                    <button className="btn-secondary px-2.5 py-1 text-xs" disabled={busy} onClick={() => fetchComments(m.id)}>Analyse</button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  )
}

function Playground() {
  const [text, setText] = useState("I don't like this video.\nYour editing needs improvement.\nYou are so ugly, nobody wants to see your face\nI will find you\nCheck my profile for free followers www.x.xyz\nSemma video bro!")
  const [res, setRes] = useState(null), [busy, setBusy] = useState(false), [err, setErr] = useState('')
  const run = async () => {
    const texts = text.split('\n').map((s) => s.trim()).filter(Boolean).slice(0, 50)
    if (!texts.length) return setErr('Enter at least one comment (one per line).')
    setBusy(true); setErr('')
    try { setRes(await api('/analyze/text', { method: 'POST', body: { texts } })) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-3">
      <label className="label" htmlFor="pg">One comment per line (max 50). Nothing is saved — this is a quick test using your preferences.</label>
      <textarea id="pg" rows={6} className="input font-mono text-[13px]" value={text} onChange={(e) => setText(e.target.value)} />
      <ErrorNote>{err}</ErrorNote>
      <button className="btn-primary" onClick={run} disabled={busy}>{busy ? <Spinner /> : <Wand2 size={15} />} Analyse text</button>
      {res && (
        <div className="space-y-2 pt-2">
          <p className="text-xs text-mist-400">Engine: {res.engine === 'demo' ? 'demo rule-based analyzer (no Gemini key configured)' : res.engine}{res.warnings.map((w) => ` · ${w}`)}</p>
          {res.results.map((r) => (
            <div key={r.comment_id} className="rounded-lg border border-ink-600/70 bg-ink-850 p-3">
              <p className="text-sm text-mist-100">{r.comment_text}</p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5"><CategoryBadge value={r.category} /><SeverityBadge value={r.severity} /><SentimentBadge value={r.sentiment} /><ConfidenceBar value={r.confidence} /><span className="text-xs text-mist-400">→ {ACTION_LABEL[r.recommended_action]}</span></div>
              <p className="mt-1.5 text-xs text-mist-400">{r.explanation}</p>
              <details className="mt-1.5 text-[11px] text-mist-500"><summary className="cursor-pointer">Structured JSON</summary><pre className="mt-1 overflow-x-auto rounded bg-ink-950 p-2">{JSON.stringify({ comment_id: r.comment_id, comment_text: r.comment_text, sentiment: r.sentiment, category: r.category, severity: r.severity, confidence: r.confidence, explanation: r.explanation, recommended_action: r.recommended_action, requires_human_review: r.requires_human_review }, null, 2)}</pre></details>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function PostAnalysis() {
  const { user } = useAuth()
  const toast = useToast()
  const [tab, setTab] = useState(user.active_mode === 'live' ? 'fetch' : 'sample')
  const [posts, setPosts] = useState(null)
  const [active, setActive] = useState(null)
  const [comments, setComments] = useState(null)
  const [filter, setFilter] = useState('')
  const [busy, setBusy] = useState('')
  const [pending, setPending] = useState(null)

  const loadPosts = useCallback(() => api('/posts').then((p) => { setPosts(p); setActive((a) => (a && p.some((x) => x.id === a) ? a : p[0]?.id ?? null)) }), [])
  useEffect(() => { loadPosts() }, [loadPosts, user.active_mode])
  const loadComments = useCallback(() => {
    if (!active) return setComments(null)
    api(`/comments${qs({ post_id: active, limit: 500, sort: 'risk' })}`).then(setComments)
  }, [active])
  useEffect(loadComments, [loadComments])

  const loadSample = async () => {
    setBusy('sample')
    try {
      if (user.active_mode === 'live') toast('Sample data is shown in Dataset mode — switch modes from the top bar to view it.', 'info')
      const r = await api('/sample/load', { method: 'POST' })
      toast(r.imported ? `Loaded ${r.imported} sample comments and analysed them (${r.engine} engine)` : 'Sample comments are already loaded', r.imported ? 'success' : 'info')
      await loadPosts()
    } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }
  const reanalyse = async () => {
    setBusy('re')
    try { const r = await api('/analyze', { method: 'POST', body: { post_id: active } }); toast(`Re-analysed ${r.analyzed} comments (${r.engine} engine)`); r.warnings?.forEach((w) => toast(w, 'info')); loadComments(); loadPosts() } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }
  const post = posts?.find((p) => p.id === active)
  const stats = comments?.items.reduce((s, c) => { s[c.category] = (s[c.category] || 0) + 1; return s }, {}) || {}

  return (
    <div className="fade-in">
      <PageHeader title="Post Analysis" subtitle="Fetch comments from a post, load sample comments or upload a dataset — all go through the same AI pipeline." />
      <ModeBanner />
      <Card bodyClass="p-0" className="mb-4">
        <div className="flex flex-wrap gap-1 border-b border-ink-600/60 px-3 pt-2">
          {[['fetch', 'Fetch from platform', Link2], ['sample', 'Sample comments', FlaskConical], ['upload', 'Upload dataset', Upload], ['text', 'Quick text test', Wand2]].map(([k, l, I]) => (
            <button key={k} onClick={() => setTab(k)} className={`-mb-px flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors ${tab === k ? 'border-accent-lavender text-mist-100' : 'border-transparent text-mist-400 hover:text-mist-100'}`}><I size={15} /> {l}</button>
          ))}
        </div>
        <div className="p-5">
          {tab === 'fetch' && <FetchPanel onFetched={(id) => { loadPosts().then(() => setActive(id)) }} />}
          {tab === 'sample' && (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="max-w-2xl text-sm text-mist-300">
                Load 60 hand-written <b>synthetic</b> comments across 2 Instagram-style and 2 YouTube-style posts (English, Tamil and Tanglish), including criticism, sarcasm, spam, harassment, threats and a cluster of near-identical abuse.
                <p className="mt-1 text-xs text-mist-500">These are not real users or real platform data. They exist only to demonstrate the pipeline until your team's dataset is ready.</p>
              </div>
              <button className="btn-primary" onClick={loadSample} disabled={!!busy}>{busy === 'sample' ? <Spinner /> : <FlaskConical size={15} />} Load & analyse sample</button>
            </div>
          )}
          {tab === 'upload' && (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <p className="max-w-2xl text-sm text-mist-300">Upload a CSV or JSON file of comments, map its columns (text, post ID, author, timestamp, language, labels) and import. Imported comments are analysed automatically and appear here grouped by post.</p>
              <Link to="/datasets" className="btn-primary"><Upload size={15} /> Go to Dataset Management</Link>
            </div>
          )}
          {tab === 'text' && <Playground />}
        </div>
      </Card>

      {!posts ? <Loading /> : posts.length === 0 ? (
        <Card><Empty icon={ListChecks} title="No posts yet">{user.active_mode === 'live' ? 'Fetch comments from one of your connected posts above.' : 'Load the sample comments or upload a dataset above.'}</Empty></Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[300px_1fr]">
          <Card title="Posts" bodyClass="p-0">
            <ul className="max-h-[640px] divide-y divide-ink-700 overflow-y-auto">
              {posts.map((p) => (
                <li key={p.id}>
                  <button onClick={() => setActive(p.id)} className={`w-full px-4 py-3 text-left transition-colors ${active === p.id ? 'bg-ink-700/70' : 'hover:bg-ink-850'}`}>
                    <p className="truncate text-sm font-medium text-mist-100">{p.title}</p>
                    <div className="mt-1.5 flex items-center gap-2"><PlatformBadge platform={p.platform} source={p.source} /></div>
                    <p className="mt-1.5 text-xs text-mist-400">{p.comments} comments · <span className="text-[#f0a090]">{p.flagged} flagged</span>{p.unanalyzed ? ` · ${p.unanalyzed} pending` : ''}</p>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <Card title={post?.title || 'Comments'} subtitle={post?.url ? <a href={post.url} target="_blank" rel="noreferrer noopener" className="text-accent-lavender hover:underline">{post.url}</a> : null} bodyClass="p-0"
            action={<button className="btn-secondary px-2.5 py-1.5 text-xs" onClick={reanalyse} disabled={!!busy || !active}>{busy === 're' ? <Spinner size={13} /> : <RefreshCw size={13} />} Re-analyse</button>}>
            <div className="flex flex-wrap items-center gap-2 border-b border-ink-600/60 px-4 py-2.5">
              <Sparkles size={14} className="text-accent-cyan" />
              {Object.entries(stats).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                <button key={k} onClick={() => setFilter(filter === k ? '' : k)} className={`rounded-md ring-offset-2 ring-offset-ink-800 ${filter === k ? 'ring-1 ring-accent-lavender' : ''}`}><CategoryBadge value={k} /><span className="ml-1 text-xs text-mist-400">{v}</span></button>
              ))}
              {filter && <button className="text-xs text-accent-lavender" onClick={() => setFilter('')}>Clear</button>}
            </div>
            {!comments ? <Loading /> : comments.items.length === 0 ? <Empty title="No comments" /> : comments.items.filter((c) => !filter || c.category === filter).map((c) => <CommentCard key={c.id} c={c} compact onAction={(action, cs) => setPending({ action, comments: cs })} />)}
          </Card>
        </div>
      )}
      <ActionConfirm pending={pending} onClose={() => setPending(null)} onDone={() => { loadComments(); loadPosts() }} />
    </div>
  )
}
