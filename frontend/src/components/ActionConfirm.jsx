import { useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { Modal, Spinner } from './ui'
import { ACTION_LABEL, handle } from '../lib/format'
import { api } from '../lib/api'
import { useToast } from './Toast'

const DESCRIPTIONS = {
  approve: 'Marks the comment(s) as reviewed and acceptable. Hidden/held live comments are made visible again.',
  hide: 'Instagram: hides the comment from everyone except its author and you (reversible). Demo/dataset: hidden inside MODGUARD only.',
  unhide: 'Makes a hidden comment visible again.',
  hold: 'YouTube: moves the comment to "Held for review" in YouTube Studio.',
  reject: 'YouTube: rejects the comment so it is no longer public. Restoring may be possible from YouTube Studio but is not guaranteed.',
  delete: 'Instagram: permanently deletes the comment. This cannot be undone on Instagram. Demo/dataset: removed inside MODGUARD only.',
  restore: 'Reverts the comment to pending. For live comments, MODGUARD attempts to unhide/republish where the platform allows.',
}

// Every moderation decision goes through this explicit confirmation step.
export default function ActionConfirm({ pending, onClose, onDone }) {
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  if (!pending) return null
  const { action, comments } = pending
  const live = comments.filter((c) => ['instagram', 'youtube'].includes(c.source))
  const destructive = ['delete', 'reject'].includes(action)
  const run = async () => {
    setBusy(true)
    try {
      const r = await api('/moderation/actions', { method: 'POST', body: { comment_ids: comments.map((c) => c.id), action, confirm: true } })
      if (r.succeeded.length) toast(`${ACTION_LABEL[action]}: ${r.succeeded.length} comment(s) updated${live.length ? '' : ' (in MODGUARD only)'}`)
      if (r.failed.length) toast(`${r.failed.length} failed: ${r.failed[0].error}`, 'error')
      onDone?.(r)
      onClose()
    } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={busy ? undefined : onClose} title={`Confirm: ${ACTION_LABEL[action]} ${comments.length} comment${comments.length > 1 ? 's' : ''}`}
      footer={<><button className="btn-ghost" onClick={onClose} disabled={busy}>Cancel</button><button className={destructive ? 'btn-danger' : 'btn-primary'} onClick={run} disabled={busy}>{busy && <Spinner />}{ACTION_LABEL[action]}</button></>}>
      <p className="text-sm text-mist-300">{DESCRIPTIONS[action]}</p>
      {live.length > 0 && (
        <div className="mt-3 flex gap-2 rounded-lg border border-[#5c4719] bg-[#3a2e14]/50 px-3 py-2 text-xs text-[#f0d28f]">
          <AlertTriangle size={15} className="shrink-0" /> {live.length} live comment(s) will be changed on the platform via the official API.
        </div>
      )}
      <ul className="mt-3 max-h-48 space-y-1.5 overflow-y-auto">
        {comments.slice(0, 20).map((c) => <li key={c.id} className="truncate rounded-md bg-ink-850 px-3 py-1.5 text-xs text-mist-300"><span className="text-mist-500">{handle(c.author_name)}</span> {c.text}</li>)}
        {comments.length > 20 && <li className="text-xs text-mist-500">+ {comments.length - 20} more</li>}
      </ul>
    </Modal>
  )
}
