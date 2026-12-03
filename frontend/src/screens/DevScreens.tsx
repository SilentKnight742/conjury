/**
 * Developer screens (10a, 10b): the gap log and the event inspector. Plain,
 * on the kit's tokens. Both read through the same API as everything else.
 */
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { Fragment, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api/client'
import { describeError } from '../api/errors'
import type { EventRow } from '../api/types'
import { LiveSpace } from '../live/LiveSpace'
import { agentPill } from '../live/pill'
import { useSpace } from '../live/useSpace'
import { actorKind, actorName, clock, summarise } from '../lib/format'
import { Header } from '../shell/Header'
import { Avatar } from '../ui/bits'
import { SafeText } from '../ui/SafeText'

function DevFrame({ space, title, children }: { space: number; title: string; children: React.ReactNode }) {
  const { status, questions } = useSpace(space)
  return (
    <div className="screen">
      <Header
        crumbs={[{ label: status.data?.space.title ?? '…', to: `/spaces/${space}` }, { label: title }]}
        repo={status.data?.brief.repo}
        pill={status.data ? agentPill(status.data, questions.data ?? []) : null}
      />
      <main className="dev-page">
        <nav className="dev-tabs" aria-label="Developer screens">
          <Link to={`/spaces/${space}/dev/gaps`} aria-current={title === 'Gap log' ? 'page' : undefined}>
            Gap log
          </Link>
          <Link to={`/spaces/${space}/dev/events`} aria-current={title === 'Event inspector' ? 'page' : undefined}>
            Event inspector
          </Link>
        </nav>
        {children}
      </main>
    </div>
  )
}

export function GapLogRoute() {
  const space = Number(useParams().space)
  return (
    <LiveSpace space={space} key={space}>
      <DevFrame space={space} title="Gap log">
        <GapLog space={space} />
      </DevFrame>
    </LiveSpace>
  )
}

function GapLog({ space }: { space: number }) {
  const gaps = useQuery({ queryKey: ['gaps', space], queryFn: () => api.gaps(space) })
  const canvas = useQuery({ queryKey: ['canvas', space, space], queryFn: () => api.canvas(space) })
  const [open, setOpen] = useState<number | null>(null)
  const titles = new Map((canvas.data?.children ?? []).map((c) => [c.id, c.title]))
  if (gaps.error) return <p className="error-line" role="alert">{describeError(gaps.error)}</p>
  const rows = [...(gaps.data ?? [])].reverse()
  return (
    <section className="dev-panel" aria-label="Gap log">
      <header>
        <h1>Gap log</h1>
        <p className="muted">
          What the agent asked for that Conjury has no block for yet. Writes to outside systems are “Won't do” by design: Conjury
          never writes to GitHub.
        </p>
      </header>
      <table className="dev-table">
        <thead>
          <tr>
            <th>When</th>
            <th>Asked for</th>
            <th>Missing</th>
            <th>Node</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((g) => {
            const wont = g.missing === 'write' || g.status === 'wont_do'
            return (
              <Fragment key={g.id}>
                <tr className="clickable" onClick={() => setOpen(open === g.id ? null : g.id)} aria-expanded={open === g.id}>
                  <td className="mono faint">{clock(g.time)}</td>
                  <td>
                    <SafeText text={g.asked_for} />
                  </td>
                  <td>
                    <span className="kind-chip mono">{g.missing.toUpperCase()}</span>
                  </td>
                  <td>{g.node ? (titles.get(g.node) ?? `node ${g.node}`) : '—'}</td>
                  <td>{wont ? <span className="state-tag">WON'T DO</span> : g.status === 'done' ? 'Done' : 'Open'}</td>
                </tr>
                {open === g.id && (
                  <tr className="expanded">
                    <td />
                    <td colSpan={4}>
                      {g.words && (
                        <p>
                          <span className="faint">The agent: </span>“<SafeText text={g.words} />”
                        </p>
                      )}
                      {g.did_instead && (
                        <p>
                          <span className="faint">What it did instead: </span>
                          <SafeText text={g.did_instead} />
                        </p>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
        </tbody>
      </table>
      {!rows.length && <p className="muted">No gaps logged.</p>}
    </section>
  )
}

export function EventInspectorRoute() {
  const space = Number(useParams().space)
  return (
    <LiveSpace space={space} key={space}>
      <DevFrame space={space} title="Event inspector">
        <EventInspector space={space} />
      </DevFrame>
    </LiveSpace>
  )
}

function EventInspector({ space }: { space: number }) {
  const [actor, setActor] = useState<'all' | 'agent' | 'user'>('all')
  const [node, setNode] = useState<number | 'all'>('all')
  const [source, setSource] = useState('')
  const [refusedOnly, setRefusedOnly] = useState(false)
  const [open, setOpen] = useState<number | null>(null)
  const canvas = useQuery({ queryKey: ['canvas', space, space], queryFn: () => api.canvas(space) })
  const status = useQuery({ queryKey: ['status', space], queryFn: () => api.status(space) })
  const pages = useInfiniteQuery({
    queryKey: ['events', space, 'inspector'],
    queryFn: ({ pageParam }) => api.events(space, { before: pageParam ?? undefined, limit: 100, refused: true }),
    initialPageParam: null as number | null,
    getNextPageParam: (last) => last.next_before,
  })
  const titles = useMemo(() => {
    const m = new Map((canvas.data?.children ?? []).map((c) => [c.id, c.title]))
    m.set(space, status.data?.space.title ?? 'root')
    return m
  }, [canvas.data, status.data, space])
  const all: EventRow[] = (pages.data?.pages ?? []).flatMap((p) => p.events)
  const touches = (e: EventRow, n: number) =>
    e.operations.some((o) => [o.node, o.parent, o.canvas, o.id].includes(n)) || (e.nodes ?? []).includes(n)
  const shown = all.filter(
    (e) =>
      (actor === 'all' || actorKind(e.actor) === actor) &&
      (!refusedOnly || e.status === 'refused') &&
      (node === 'all' || touches(e, node)) &&
      (!source.trim() || e.operations.some((o) => String(o.source ?? '').includes(source.trim()))),
  )
  return (
    <section className="dev-panel" aria-label="Event inspector">
      <header>
        <h1>Event inspector</h1>
        <p className="muted">Every change is an event; a refused write is an event too, and changed nothing.</p>
      </header>
      <div className="dev-filters">
        <label>
          Node
          <select value={String(node)} onChange={(e) => setNode(e.target.value === 'all' ? 'all' : Number(e.target.value))}>
            <option value="all">All</option>
            {[...titles.entries()].map(([id, t]) => (
              <option key={id} value={id}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          Actor
          <select value={actor} onChange={(e) => setActor(e.target.value as typeof actor)}>
            <option value="all">All</option>
            <option value="agent">Claude Code</option>
            <option value="user">You</option>
          </select>
        </label>
        <label>
          Source
          <input type="text" placeholder="e.g. #431" value={source} onChange={(e) => setSource(e.target.value)} />
        </label>
        <label className="check">
          <input type="checkbox" checked={refusedOnly} onChange={(e) => setRefusedOnly(e.target.checked)} />
          Only refused
        </label>
        <span className="muted push">
          Showing {shown.length} of {all.length} events{pages.hasNextPage ? ' loaded' : ''}
        </span>
      </div>
      <table className="dev-table">
        <thead>
          <tr>
            <th>Time</th>
            <th>Actor</th>
            <th>What</th>
            <th>Source</th>
            <th>Id</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((e) => {
            const s = summarise(e, titles)
            return (
              <Fragment key={e.id}>
                <tr
                  className={`clickable${e.status === 'refused' ? ' is-refused' : ''}`}
                  onClick={() => setOpen(open === e.id ? null : e.id)}
                  aria-expanded={open === e.id}
                >
                  <td className="mono faint">{clock(e.time, true)}</td>
                  <td>
                    <span className="actor-cell">
                      <Avatar actor={e.actor} /> {actorName(e.actor)}
                    </span>
                  </td>
                  <td>
                    {e.status === 'refused' ? (
                      <>
                        <s>
                          <SafeText text={s.target} />
                        </s>{' '}
                        <span className="mono refused-code">{e.refusal?.code}</span>
                      </>
                    ) : (
                      <>
                        {s.verb} <b><SafeText text={s.target} /></b>
                      </>
                    )}
                  </td>
                  <td className="faint">{s.source.replace(/^from /, '')}</td>
                  <td className="mono faint">{e.id}</td>
                </tr>
                {open === e.id && (
                  <tr className="expanded">
                    <td colSpan={5}>
                      <pre className="json">{JSON.stringify(e, null, 2)}</pre>
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
        </tbody>
      </table>
      {pages.hasNextPage && (
        <button type="button" className="btn" onClick={() => void pages.fetchNextPage()} disabled={pages.isFetchingNextPage}>
          Load older events
        </button>
      )}
      {pages.error && <p className="error-line" role="alert">{describeError(pages.error)}</p>}
    </section>
  )
}
