/**
 * The Activity window: the approved outline as stages, counts, and every
 * event newest first (Claude Code, You, and Conjury's attention rows).
 */
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { SpaceStatus } from '../api/types'
import { useLive } from '../live/context'
import { actorName, clock, summarise, SEVERITY_WORD } from '../lib/format'
import { FloatingWindow } from '../shell/FloatingWindow'
import { Avatar, Glyph } from '../ui/bits'
import { stages } from './stages'
import { SafeText } from '../ui/SafeText'

export function Activity({
  space,
  status,
  titles,
  rootDone,
  minimised = false,
  node,
}: {
  space: number
  status: SpaceStatus
  titles: Map<number, string>
  rootDone: boolean
  minimised?: boolean
  /** Only what happened in this node (and below it). */
  node?: { id: number; title: string }
}) {
  const live = useLive()
  const { streamOpen } = live
  const outlines = useQuery({ queryKey: ['outlines', space], queryFn: () => api.outlines(space) })
  const inNode = useQuery({
    queryKey: ['events', space, 'node', node?.id],
    queryFn: () => api.nodeEvents(node!.id),
    enabled: !!node,
  })
  const ids = new Set((inNode.data?.events ?? []).map((e) => e.id))
  const activity = node
    ? live.activity.filter((r) => r.kind === 'event' && (ids.has(r.event.id) || r.event.nodes?.includes(node.id)))
    : live.activity
  const st = node ? [] : stages(outlines.data ?? [], status, rootDone)
  const paused = !status.agent.connected && status.outline.approved && status.outline.built < status.outline.nodes
  const waiting = status.agent.connected && status.questions.open > 0
  return (
    <FloatingWindow
      storeKey={`conjury.win.activity.${space}${node ? `.${node.id}` : ''}`}
      title={node ? `Activity · in ${node.title}` : 'Activity'}
      meta={
        paused ? (
          <span className="mini-pill tone-paused">Paused · connection lost</span>
        ) : waiting ? (
          <span className="mini-pill tone-you">Waiting for you</span>
        ) : !streamOpen ? (
          <span className="mini-pill">Reconnecting…</span>
        ) : null
      }
      pill={(() => {
        const n = node ? activity.filter((r) => r.kind === 'event').length : status.counts.events
        return `${n} event${n === 1 ? '' : 's'}`
      })()}
      width={460}
      height={380}
      at={{ right: 20, bottom: 20 }}
      minimised={minimised}
    >
      <div className="activity">
        {st.length > 0 && (
          <div className="stages">
            {st.map((s) => (
              <span key={s.label} className={`stage stage-${s.state}`}>
                {s.state === 'done' && '✓ '}
                {s.state === 'you' && '● '}
                {s.label}
              </span>
            ))}
          </div>
        )}
        {!node && (
        <div className="counts">
          <span><b>{status.counts.records}</b> records</span>
          <span><b>{status.outline.built}</b> of {status.outline.nodes} nodes</span>
          <span><b>{status.counts.events}</b> events</span>
          <span><b>{status.counts.gaps}</b> gaps</span>
        </div>
        )}
        <ol className="events">
          {activity.map((row) => {
            if (row.kind === 'engine')
              return (
                <li key={`cj-${row.key}`} className="event-row">
                  <Avatar actor="conjury" />
                  <span className="event-text">
                    <span>
                      <Glyph severity={row.severity} size={7} /> Raised <b>{SEVERITY_WORD[row.severity]}</b> on <b>{row.node}</b>
                    </span>
                    <span className="event-src">Conjury · <SafeText text={row.label} /></span>
                  </span>
                  <span className="mono event-time">{clock(row.time, true)}</span>
                </li>
              )
            const ev = row.event
            const s = summarise(ev, titles)
            return (
              <li key={ev.id} className={`event-row${s.refused ? ' is-refused' : ''}`}>
                {s.refused ? <span className="avatar avatar-refused" aria-hidden="true">✕</span> : s.gap ? <span className="avatar avatar-gap" aria-hidden="true" /> : <Avatar actor={ev.actor} />}
                <span className="event-text">
                  <span>
                    {s.verb} <b><SafeText text={s.target} /></b>
                    {s.refused && ev.refusal?.code === 'outline.approved_only' && ' · not in the outline you approved'}
                    {s.refused && ' · nothing changed'}
                  </span>
                  <span className="event-src">
                    {actorName(ev.actor)}
                    {s.source && ` · ${s.source}`}
                  </span>
                </span>
                <span className="mono event-time">{clock(ev.time, true)}</span>
              </li>
            )
          })}
        </ol>
        <footer className="dev-links">
          <Link to={`/spaces/${space}/dev/gaps`}>Gap log</Link>
          <Link to={`/spaces/${space}/dev/events`}>Event inspector</Link>
        </footer>
      </div>
    </FloatingWindow>
  )
}
