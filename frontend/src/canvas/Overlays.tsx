/**
 * What floats over a space's canvas besides Activity: the root chat (with an
 * outline addition to approve), the delete requests waiting for you, and
 * the toasts for a refused write and for an agent that dropped mid-build.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { EventRow, Outline, SpaceStatus } from '../api/types'
import { Chat } from '../chat/Chat'
import { useLive } from '../live/context'
import { fromLine } from '../lib/format'
import { FloatingWindow } from '../shell/FloatingWindow'
import { ChatIcon, Check, MarkTag } from '../ui/bits'
import { SafeText } from '../ui/SafeText'

function seenKey(space: number) {
  return `conjury.seen-refusal.${space}`
}

function loadSeen(space: number): number {
  try {
    return Number(window.localStorage.getItem(seenKey(space)) ?? 0)
  } catch {
    return 0
  }
}

/** 10e: the latest refused agent write you have not seen yet. */
export function RefusedToast({ space, connected }: { space: number; connected: boolean }) {
  const { activity } = useLive()
  const [seen, setSeen] = useState(() => loadSeen(space))
  const ask = useMutation({ mutationFn: (text: string) => api.send(space, text) })
  const refused = activity.find(
    (r): r is { kind: 'event'; event: EventRow } => r.kind === 'event' && r.event.status === 'refused' && r.event.actor.startsWith('agent:'),
  )?.event
  if (!refused || refused.id <= seen) return null
  const dismiss = () => {
    setSeen(refused.id)
    try {
      window.localStorage.setItem(seenKey(space), String(refused.id))
    } catch {
      // per-viewer convenience only
    }
  }
  const named = refused.refusal?.message.match(/create node '([^']*)'/)?.[1]
  const outline = refused.refusal?.code === 'outline.approved_only'
  return (
    <div className="toast" role="alert">
      <span className="avatar avatar-refused" aria-hidden="true">✕</span>
      <div className="toast-text">
        <strong>
          Refused: <SafeText text={named ? `create node '${named}'` : refused.refusal?.message} />
        </strong>
        <span className="muted">
          {outline ? 'Not in the outline you approved. ' : ''}Nothing changed, and Claude Code was told why.
        </span>
        {ask.error && <span className="error-line">{describeError(ask.error)}</span>}
      </div>
      {named && connected && (
        <button
          type="button"
          className="btn btn-primary"
          onClick={() =>
            ask.mutate(`Please propose "${named}" as an outline addition, with a reason; don't build it before I approve.`, {
              onSuccess: dismiss,
            })
          }
        >
          Ask for {named}
        </button>
      )}
      <button type="button" className="btn" onClick={dismiss}>
        Dismiss
      </button>
    </div>
  )
}

/** 10d: the agent dropped while approved nodes are still unbuilt. */
export function DisconnectedToast({ space, status }: { space: number; status: SpaceStatus }) {
  const navigate = useNavigate()
  const [kept, setKept] = useState(false)
  const o = status.outline
  if (kept || status.agent.connected || !o.approved || o.built >= o.nodes) return null
  return (
    <div className="toast toast-watch" role="alert">
      <span className="glyph glyph-watch" style={{ width: 10, height: 10 }} aria-hidden="true" />
      <div className="toast-text">
        <strong>Lost the connection to Claude Code · build paused</strong>
        <span className="muted">
          Nothing is half-written: every write is all or nothing. {o.built} of {o.nodes} nodes are done; the rest stay as dashed cards until it is back. Restart Claude Code to carry on: its connection is still configured.
        </span>
      </div>
      <button type="button" className="btn" onClick={() => navigate(`/spaces/${space}/connect`)}>
        New connection
      </button>
      <button type="button" className="btn" onClick={() => setKept(true)}>
        Keep what is here
      </button>
    </div>
  )
}

/** Undesigned: deletes the agent asked for, waiting for you. */
export function DeleteRequests({ space }: { space: number }) {
  const qc = useQueryClient()
  const requests = useQuery({ queryKey: ['deletes', space], queryFn: () => api.deleteRequests(space) })
  const refresh = () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space })
  const confirm = useMutation({ mutationFn: api.confirmDelete, onSettled: refresh })
  const decline = useMutation({ mutationFn: api.declineDelete, onSettled: refresh })
  const pending = (requests.data ?? []).filter((r) => r.status === 'pending')
  if (!pending.length) return null
  return (
    <section className="delete-card" aria-label="Deletes waiting for you">
      <header>
        <span className="glyph glyph-needs_you" style={{ width: 9, height: 9 }} aria-hidden="true" />
        <strong>Claude Code asks to delete {pending.length === 1 ? 'something' : `${pending.length} things`}</strong>
      </header>
      <p className="muted small">An agent cannot delete. Nothing goes until you confirm; you can decline.</p>
      <ul>
        {pending.map((r) => (
          <li key={r.id}>
            <span className="delete-what">
              <strong>
                <SafeText text={r.summary} />
              </strong>
              <span className="muted">
                Why: <SafeText text={r.reason.value} /> {r.reason.source && r.reason.source !== 'self' && `· ${fromLine([r.reason.source])}`}{' '}
                <MarkTag mark={r.reason.mark === 'none' ? null : r.reason.mark} />
              </span>
            </span>
            <span className="delete-actions">
              <button type="button" className="btn" onClick={() => decline.mutate(r.id)}>
                Keep it
              </button>
              <button type="button" className="btn btn-danger" onClick={() => confirm.mutate(r.id)}>
                Delete
              </button>
            </span>
          </li>
        ))}
      </ul>
      {(confirm.error || decline.error) && <p className="error-line" role="alert">{describeError(confirm.error ?? decline.error)}</p>}
    </section>
  )
}

/** 09: an outline addition proposed in the root chat. */
function Addition({ space, outline, nodes }: { space: number; outline: Outline; nodes: number }) {
  const qc = useQueryClient()
  const refresh = () => qc.invalidateQueries({ predicate: (q) => q.queryKey[1] === space })
  const approve = useMutation({ mutationFn: () => api.approve(outline.id, [], {}), onSettled: refresh })
  const decline = useMutation({ mutationFn: () => api.decline(outline.id, null), onSettled: refresh })
  const items = outline.items.filter((i) => i.status !== 'removed')
  const approved = outline.status === 'approved'
  return (
    <div className="addition">
      <div className="addition-head">
        <strong>Outline addition</strong>
        <span className="muted">· +{items.length} node{items.length === 1 ? '' : 's'} · nothing removed or changed</span>
      </div>
      <div className="addition-body">
        {items.map((i) => (
          <div key={i.id} className="addition-row">
            <span className="outline-mark is-deferred" aria-hidden="true" />
            <span className="outline-text">
              <span className="outline-title">+ {i.title}</span>
              <span className="why">
                <span className="faint">Why: </span>
                <SafeText text={i.reason} />
              </span>
              <span className="contents">{[i.contents, fromLine(i.sources)].filter(Boolean).join(' · ')}</span>
            </span>
          </div>
        ))}
        <span className="muted small">The {nodes} nodes you have stay as they are.</span>
      </div>
      {approved ? (
        <div className="addition-ok" role="status">
          <Check /> Added. Claude Code may write {items.map((i) => i.title).join(', ')}, nothing else new.
        </div>
      ) : (
        <div className="addition-foot">
          <button type="button" className="btn btn-primary" onClick={() => approve.mutate()} disabled={approve.isPending}>
            Approve and add {items.length} node{items.length === 1 ? '' : 's'}
          </button>
          <button type="button" className="btn" onClick={() => decline.mutate()} disabled={decline.isPending}>
            Not now
          </button>
          <span className="muted small push">0 writes so far</span>
        </div>
      )}
      {(approve.error || decline.error) && <p className="error-line" role="alert">{describeError(approve.error ?? decline.error)}</p>}
    </div>
  )
}

/** The root chat: the agent here sees the whole space. */
export function RootChat({ space, status, nodes }: { space: number; status: SpaceStatus; nodes: number }) {
  const outlines = useQuery({ queryKey: ['outlines', space], queryFn: () => api.outlines(space) })
  const messages = useQuery({ queryKey: ['messages', space, space], queryFn: () => api.messages(space) })
  const additions = (outlines.data ?? []).filter((o) => o.kind === 'addition')
  const last = additions[additions.length - 1]
  const show = last && (last.status === 'proposed' || last.status === 'approved') ? last : null
  return (
    <FloatingWindow
      storeKey={`conjury.win.chat.root.${space}`}
      title="Chat"
      icon={<ChatIcon />}
      meta={<span className="faint">· {status.space.title} · the agent here sees the whole space</span>}
      pill={`${status.space.title} · ${messages.data?.length ?? 0} messages`}
      width={show ? 720 : 440}
      height={show ? 420 : 520}
      at={{ left: show ? 700 : 40, bottom: 20 }}
      minimised={!show || show.status !== 'proposed'}
      reveal={show?.status === 'proposed' ? `addition:${show.id}` : undefined}
    >
      <div className={`root-chat${show ? ' has-addition' : ''}`}>
        <Chat space={space} node={space} title={status.space.title} connected={status.agent.connected} scope="the agent here sees the whole space" head={false} />
        {show && <Addition space={space} outline={show} nodes={nodes} />}
      </div>
    </FloatingWindow>
  )
}
