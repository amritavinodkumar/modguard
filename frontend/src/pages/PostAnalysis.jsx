import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, Link2, ListChecks, RefreshCw, Sparkles, Wand2, ExternalLink, ImageOff } from 'lucide-react'
import { Card, CategoryBadge, ConfidenceBar, Empty, ErrorNote, Loading, PageHeader, PlatformBadge, SentimentBadge, SeverityBadge, Spinner } from '../components/ui'
import CommentCard from '../components/CommentCard'
import ActionConfirm from '../components/ActionConfirm'
import { InstagramGlyph, YouTubeGlyph } from '../components/PlatformIcons'
import { useToast } from '../components/Toast'
import { usePlatform } from '../context/PlatformContext'
import { api, qs } from '../lib/api'
import { ACTION_LABEL, ENGINE_LABEL } from '../lib/format'
import { useAuth } from '../context/AuthContext'
import { useSync } from '../context/SyncContext'

function FetchPanel({ onFetched }) {
  const { user } = useAuth()
  const toast = useToast()
  const { platform: scope } = usePlatform()
  const [platform, setPlatform] = useState(scope || (user.connected?.instagram && !user.connected?.youtube ? 'instagram' : 'youtube'))
  const [url, setUrl] = useState('')
  const [media, setMedia] = useState(null)
  const [mediaErr, setMediaErr] = useState('')
  const [busy, setBusy] = useState('')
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
    setBusy(media_id || 'url')
    try {
      const r = await api('/accounts/fetch-comments', { method: 'POST', body: { platform, media_id, url: media_id ? null : url.trim(), analyze: true } })
      toast(`Fetched ${r.fetched} comments (${r.new} new), analysed with ${ENGINE_LABEL(r.engine)}`)
      r.warnings?.forEach((w) => toast(w, 'info'))
      onFetched(r.post_id)
    } catch (e) { setErr(e.message) } finally { setBusy('') }
  }

  return (
    <div className="space-y-5">
      <div className="tabs">
        {[['youtube', 'YouTube', YouTubeGlyph], ['instagram', 'Instagram', InstagramGlyph]].filter(([k]) => !scope || k === scope).map(([k, l, G]) => (
          <button key={k} onClick={() => setPlatform(k)} className={`tab ${platform === k ? 'tab-active' : ''}`}><G size={15} /> {l}</button>
        ))}
      </div>
      {!connected ? (
        <div className="panel flex flex-wrap items-center justify-between gap-4 border-dashed p-5">
          <div className="max-w-xl text-sm text-mist-300">
            Live fetching uses the official {platform === 'youtube' ? 'YouTube Data API v3' : 'Instagram API'} and needs a connected account.
            <p className="mt-1.5 text-xs text-mist-500">Platforms only allow reading and moderating comments on <b>your own</b> posts/videos. MODGUARD does not scrape public pages.</p>
          </div>
          <Link to="/accounts" className="btn-primary"><Link2 size={15} /> Connect {platform === 'youtube' ? 'YouTube' : 'Instagram'}</Link>
        </div>
      ) : (
        <>
          <div>
            <label className="label" htmlFor="posturl">{platform === 'youtube' ? 'Video URL' : 'Post URL'}</label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input id="posturl" className="input rounded-full px-4" placeholder={platform === 'youtube' ? 'https://www.youtube.com/watch?v=…' : 'https://www.instagram.com/p/…'} value={url} onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && fetchComments()} />
              <button className="btn-primary shrink-0" onClick={() => fetchComments()} disabled={!!busy}>{busy === 'url' ? <Spinner /> : <Download size={15} />} Fetch & analyse</button>
            </div>
          </div>
          <ErrorNote>{err}</ErrorNote>
          <div>
            <p className="label">Or pick one of your recent {platform === 'youtube' ? 'videos' : 'posts'}</p>
            <ErrorNote>{mediaErr}</ErrorNote>
            {!media && !mediaErr ? <Loading compact label="Loading your media…" /> : media && (
              media.items.length === 0 ? <p className="panel p-4 text-sm text-mist-400">No media found on this account.</p> : (
                <ul className="grid max-h-[340px] gap-3 overflow-y-auto pr-1 sm:grid-cols-2 xl:grid-cols-3">
                  {media.items.map((m) => (
                    <li key={m.id} className="group panel flex items-center gap-3 p-2.5 transition-all duration-200 hover:-translate-y-0.5 hover:border-accent-lavender/30 hover:bg-white/[0.05]">
                      {m.thumbnail ? <img src={m.thumbnail} alt="" className="h-12 w-20 shrink-0 rounded-lg object-cover ring-1 ring-white/10 transition-transform duration-300 group-hover:scale-105" /> : <div className="grid h-12 w-20 shrink-0 place-items-center rounded-lg bg-white/[0.05] text-mist-500 ring-1 ring-white/10"><ImageOff size={16} /></div>}
                      <p className="min-w-0 flex-1 text-sm leading-snug text-mist-200 [display:-webkit-box] [-webkit-line-clamp:2] [-webkit-box-orient:vertical] overflow-hidden">{m.title}</p>
                      <button className="btn-secondary btn-sm shrink-0" disabled={!!busy} onClick={() => fetchComments(m.id)}>{busy === m.id ? <Spinner size={13} /> : 'Analyse'}</button>
                    </li>
                  ))}
                </ul>
              )
            )}
          </div>
        </>
      )}
    </div>
  )
}

function Playground() {
  const [text, setText] = useState('')
  const [res, setRes] = useState(null), [busy, setBusy] = useState(false), [err, setErr] = useState('')
  const run = async () => {
    const texts = text.split('\n').map((s) => s.trim()).filter(Boolean).slice(0, 50)
    if (!texts.length) return setErr('Type or paste at least one comment (one per line).')
    setBusy(true); setErr('')
    try { setRes(await api('/analyze/text', { method: 'POST', body: { texts } })) } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="space-y-3">
      <label className="label" htmlFor="pg">Paste comments to check how MODGUARD would classify them, one per line (max 50). Nothing is saved; your preferences are applied.</label>
      <textarea id="pg" rows={6} className="input font-mono text-[13px]" placeholder={'Paste a comment here…\nAnother comment on the next line…'} value={text} onChange={(e) => setText(e.target.value)} />
      <ErrorNote>{err}</ErrorNote>
      <button className="btn-primary" onClick={run} disabled={busy}>{busy ? <Spinner /> : <Wand2 size={15} />} Analyse text</button>
      {res && (
        <div className="stagger space-y-2 pt-2">
          <p className="text-xs text-mist-400">Analysed with {ENGINE_LABEL(res.engine)}{res.warnings.map((w) => ` · ${w}`)}</p>
          {res.results.map((r) => (
            <div key={r.comment_id} className="panel p-3.5">
              <p className="text-sm text-mist-100">{r.comment_text}</p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5"><CategoryBadge value={r.category} /><SeverityBadge value={r.severity} /><SentimentBadge value={r.sentiment} /><ConfidenceBar value={r.confidence} /><span className="text-xs text-mist-400">→ {ACTION_LABEL[r.recommended_action]}</span></div>
              <p className="mt-1.5 text-xs text-mist-400">{r.explanation}</p>
              <details className="mt-1.5 text-[11px] text-mist-500"><summary className="cursor-pointer hover:text-mist-300">Structured JSON</summary><pre className="mt-1 overflow-x-auto rounded-lg bg-black/50 p-2.5">{JSON.stringify({ comment_id: r.comment_id, comment_text: r.comment_text, sentiment: r.sentiment, category: r.category, severity: r.severity, confidence: r.confidence, explanation: r.explanation, recommended_action: r.recommended_action, requires_human_review: r.requires_human_review }, null, 2)}</pre></details>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function PostAnalysis() {
  const toast = useToast()
  const { version } = useSync()
  const [tab, setTab] = useState('fetch')
  const [posts, setPosts] = useState(null)
  const [active, setActive] = useState(null)
  const [comments, setComments] = useState(null)
  const [filter, setFilter] = useState('')
  const [busy, setBusy] = useState('')
  const [pending, setPending] = useState(null)

  const loadPosts = useCallback(() => api('/posts').then((p) => { setPosts(p); setActive((a) => (a && p.some((x) => x.id === a) ? a : p[0]?.id ?? null)) }), [])
  useEffect(() => { loadPosts() }, [loadPosts, version])
  const loadComments = useCallback(() => {
    if (!active) return setComments(null)
    api(`/comments${qs({ post_id: active, limit: 500, sort: 'risk' })}`).then(setComments)
  }, [active])
  useEffect(loadComments, [loadComments, version])

  const reanalyse = async () => {
    setBusy('re')
    try { const r = await api('/analyze', { method: 'POST', body: { post_id: active } }); toast(`Re-analysed ${r.analyzed} comments with ${ENGINE_LABEL(r.engine)}`); r.warnings?.forEach((w) => toast(w, 'info')); loadComments(); loadPosts() } catch (e) { toast(e.message, 'error') } finally { setBusy('') }
  }
  const post = posts?.find((p) => p.id === active)
  const stats = comments?.items.reduce((s, c) => { s[c.category] = (s[c.category] || 0) + 1; return s }, {}) || {}

  return (
    <div className="stagger space-y-5">
      <PageHeader eyebrow="Analyse" title="Post Analysis" subtitle="Pull comments from one of your posts or videos and see how each one is classified, with the reason behind it." />
      <Card bodyClass="p-0">
        <div className="border-b border-white/[0.06] px-5 py-3.5">
          <div className="tabs">
            {[['fetch', 'Fetch from platform', Link2], ['text', 'Quick text test', Wand2]].map(([k, l, I]) => (
              <button key={k} onClick={() => setTab(k)} className={`tab ${tab === k ? 'tab-active' : ''}`}><I size={14} /> {l}</button>
            ))}
          </div>
        </div>
        <div key={tab} className="fade-in p-5">
          {tab === 'fetch' ? <FetchPanel onFetched={(id) => { loadPosts().then(() => setActive(id)) }} /> : <Playground />}
        </div>
      </Card>

      {!posts ? <Loading compact /> : posts.length === 0 ? (
        <Card><Empty icon={ListChecks} title="No posts analysed yet">Fetch comments from one of your posts above. New comments on your latest posts are also pulled in automatically.</Empty></Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
          <Card title="Posts" subtitle={`${posts.length} tracked`} bodyClass="p-2">
            <ul className="max-h-[680px] space-y-1 overflow-y-auto">
              {posts.map((p) => (
                <li key={p.id}>
                  <button onClick={() => setActive(p.id)} className={`w-full rounded-xl px-3 py-3 text-left transition-all duration-200 ${active === p.id ? 'bg-gradient-to-r from-accent-lavender/[0.14] to-accent-cyan/[0.06] ring-1 ring-inset ring-white/10' : 'hover:bg-white/[0.04]'}`}>
                    <div className="flex gap-3">
                      {p.thumbnail ? <img src={p.thumbnail} alt="" className="h-10 w-16 shrink-0 rounded-lg object-cover ring-1 ring-white/10" /> : null}
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-mist-100">{p.title}</p>
                        <p className="mt-1 text-xs text-mist-400">{p.comments} comments · <span className="text-accent-pink">{p.flagged} flagged</span>{p.unanalyzed ? ` · ${p.unanalyzed} pending` : ''}</p>
                      </div>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <Card title={post?.title || 'Comments'} subtitle={post ? <span className="inline-flex items-center gap-2"><PlatformBadge platform={post.platform} />{post.url && <a href={post.url} target="_blank" rel="noreferrer noopener" className="link inline-flex items-center gap-1">Open <ExternalLink size={11} /></a>}</span> : null} bodyClass="p-0"
            action={<button className="btn-secondary btn-sm" onClick={reanalyse} disabled={!!busy || !active}>{busy === 're' ? <Spinner size={13} /> : <RefreshCw size={13} />} Re-analyse</button>}>
            <div className="flex flex-wrap items-center gap-2 border-b border-white/[0.06] px-4 py-3">
              <Sparkles size={14} className="text-accent-cyan" />
              {Object.entries(stats).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                <button key={k} onClick={() => setFilter(filter === k ? '' : k)} className={`rounded-full transition hover:scale-105 ${filter === k ? 'ring-2 ring-accent-lavender/70 ring-offset-2 ring-offset-ink-850' : filter ? 'opacity-50 hover:opacity-100' : ''}`}><CategoryBadge value={k} /><span className="ml-1 mr-1 text-xs text-mist-400">{v}</span></button>
              ))}
              {filter && <button className="link text-xs" onClick={() => setFilter('')}>Clear</button>}
            </div>
            {!comments ? <Loading compact /> : comments.items.length === 0 ? <Empty title="No comments on this post" /> : <div className="rows" key={filter}>{comments.items.filter((c) => !filter || c.category === filter).map((c) => <CommentCard key={c.id} c={c} compact onAction={(action, cs) => setPending({ action, comments: cs })} />)}</div>}
          </Card>
        </div>
      )}
      <ActionConfirm pending={pending} onClose={() => setPending(null)} onDone={() => { loadComments(); loadPosts() }} />
    </div>
  )
}
