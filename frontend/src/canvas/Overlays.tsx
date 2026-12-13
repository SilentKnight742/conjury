/**
 * What floats over a space's canvas: the delete requests waiting for you,
 * and the toasts for a refused write and for an agent that dropped
 * mid-build. (Carried over from G3; the info cards of the live line
 * replace the toasts at checkpoint 2.)
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { EventRow, SpaceStatus } from '../api/types'
import { useLive } from '../live/context'
import { fromLine } from '../lib/format'
import { MarkTag } from '../ui/bits'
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

/** How long a refusal stays before it fades (unless it asks you something
 * or you are pointing at it), and how many show at once. */
export const REFUSAL_MS = 6000
export const REFUSAL_MAX = 3
const RECENT_MS = 60_000

/** 10e: refused agent writes you have not seen, as one small stack in the
 * top-right corner (never over the middle of the canvas): newest first, at
 * most three, each fading after a few seconds. */
export function RefusedToasts({ space, connected }: { space: number; connected: boolean }) {
  const { activity } = useLive()
  const [seen, setSeen] = useState(() => loadSeen(space))
  const [gone, setGone] = useState<Set<number>>(new Set())
  // Only what happens while you watch (and the minute before you came):
  // opening a space doesn't replay a night of refusals. They stay in
  // Developer → Events.
  const [since] = useState(() => Date.now() - RECENT_MS)
  const refused = activity
    .flatMap((r) => (r.kind === 'event' && r.event.status === 'refused' && r.event.actor.startsWith('agent:') ? [r.event] : []))
    .filter((e) => e.id > seen && e.time >= since && !gone.has(e.id))
    .sort((x, y) => y.id - x.id)
  const shown = refused.slice(0, REFUSAL_MAX)
  const hide = (id: number) => {
    setGone((g) => {
      const next = new Set([...g, id])
      // Once nothing is left showing, remember the newest as seen.
      if (refused.every((e) => next.has(e.id))) {
        const top = Math.max(seen, ...next)
        setSeen(top)
        try {
          window.localStorage.setItem(seenKey(space), String(top))
        } catch {
          // per-viewer convenience only
        }
      }
      return next
    })
  }
  if (!shown.length) return null
  return (
    <div className="cj-refusals" aria-label="Refused writes">
      {shown.map((e) => (
        <RefusedToast key={e.id} space={space} event={e} connected={connected} onGone={() => hide(e.id)} />
      ))}
      {refused.length > shown.length && (
        <button type="button" className="cj-refusals-more" onClick={() => refused.forEach((e) => hide(e.id))}>
          +{refused.length - shown.length} more refused · clear all
        </button>
      )}
    </div>
  )
}

function RefusedToast({ space, event, connected, onGone }: { space: number; event: EventRow; connected: boolean; onGone: () => void }) {
  const ask = useMutation({ mutationFn: (text: string) => api.send(space, text) })
  const [hold, setHold] = useState(false)
  const named = event.refusal?.message.match(/create node '([^']*)'/)?.[1]
  const outline = event.refusal?.code === 'outline.approved_only'
  const asks = !!named && connected
  // Fades on its own unless it offers you an action or you point at it. The
  // callback is read through a ref so a re-render doesn't restart the clock.
  const goneRef = useRef(onGone)
  useEffect(() => {
    goneRef.current = onGone
  })
  useEffect(() => {
    if (asks || hold) return
    const t = window.setTimeout(() => goneRef.current(), REFUSAL_MS)
    return () => window.clearTimeout(t)
  }, [asks, hold])
  return (
    <div className="toast cj-refusal" role="alert" onPointerEnter={() => setHold(true)} onPointerLeave={() => setHold(false)}>
      <span className="avatar avatar-refused" aria-hidden="true">✕</span>
      <div className="toast-text">
        <strong>
          Refused: <SafeText text={named ? `create node '${named}'` : event.refusal?.message} />
        </strong>
        <span className="muted">
          {outline ? 'Not in the outline you approved. ' : ''}Nothing changed, and Claude Code was told why.
        </span>
        {ask.error && <span className="error-line">{describeError(ask.error)}</span>}
      </div>
      {asks && (
        <button
          type="button"
          className="btn btn-primary"
          onClick={() =>
            ask.mutate(`Please propose "${named}" as an outline addition, with a reason; don't build it before I approve.`, {
              onSuccess: onGone,
            })
          }
        >
          Ask for {named}
        </button>
      )}
      <button type="button" className="btn" aria-label="Dismiss" onClick={onGone}>
        ✕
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
