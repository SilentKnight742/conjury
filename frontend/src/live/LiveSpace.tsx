/**
 * One space, live: the event stream keeps every query of this space fresh,
 * remembers what just arrived (for the NEW ring, the ripple and fresh
 * ticks), and feeds the Activity window. Engine (Cj) rows are made here,
 * in the browser, when a node's attention changes; they are not events and
 * do not survive a reload.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { openStream } from '../api/stream'
import type { Canvas, EventRow, Presence, SpaceStatus } from '../api/types'
import { LiveContext, type ActivityRow, type EngineRow } from './context'

const NEW_MS = 1600
const TICK_MS = 1400
const WRITING_MS = 2500

function signalKeys(canvas: Canvas | undefined): Map<string, EngineRow> {
  const out = new Map<string, EngineRow>()
  for (const child of canvas?.children ?? [])
    for (const s of child.signals)
      out.set(`${s.rule}:${s.record}`, {
        kind: 'engine',
        key: `${s.rule}:${s.record}`,
        time: Date.now(),
        severity: s.severity,
        label: s.label,
        node: child.title,
      })
  return out
}

export function LiveSpace({ space, children }: { space: number; children: ReactNode }) {
  const qc = useQueryClient()
  const [streamed, setStreamed] = useState<EventRow[]>([])
  const [engine, setEngine] = useState<EngineRow[]>([])
  const [streamOpen, setStreamOpen] = useState(false)
  const [fresh, setFresh] = useState<Set<number>>(new Set())
  const [ticked, setTicked] = useState<Set<number>>(new Set())
  const [writing, setWriting] = useState<Set<number>>(new Set())
  const pending = useRef<number | null>(null)

  const initial = useQuery({
    queryKey: ['events', space, 'activity'],
    queryFn: () => api.events(space, { limit: 60, refused: true }),
    staleTime: Infinity,
  })

  useEffect(() => {
    if (!initial.data) return
    const after = initial.data.events[0]?.id ?? 0
    const flash = (setter: typeof setFresh, ids: number[], ms: number) => {
      if (!ids.length) return
      setter((s) => new Set([...s, ...ids]))
      setTimeout(() => setter((s) => new Set([...s].filter((i) => !ids.includes(i)))), ms)
    }
    return openStream(space, after, {
      onOpen: setStreamOpen,
      onPresence: (p: Presence) => {
        qc.setQueryData<SpaceStatus>(['status', space], (s) => (s ? { ...s, agent: p } : s))
        void qc.invalidateQueries({ queryKey: ['connections', space] })
      },
      onEvent: (ev) => {
        setStreamed((list) => [...list, ev].slice(-300))
        if (ev.status === 'applied') {
          flash(
            setFresh,
            ev.operations.filter((o) => ['create_node', 'create_record', 'create_widget'].includes(o.op) && o.id).map((o) => o.id!),
            NEW_MS,
          )
          flash(
            setTicked,
            ev.operations.filter((o) => o.op === 'set_cell' && o.slot === 'done' && o.value === true).map((o) => o.record as number),
            TICK_MS,
          )
          if (ev.actor.startsWith('agent:')) flash(setWriting, ev.nodes ?? [], WRITING_MS)
        }
        // Everything this space shows may have changed: refetch, once per burst.
        if (pending.current === null)
          pending.current = window.setTimeout(() => {
            pending.current = null
            // Layer queries are keyed by node, not space: one page shows one
            // space, so everything but the activity list refreshes.
            void qc.invalidateQueries({
              predicate: (q) => q.queryKey[2] !== 'activity' && q.queryKey[0] !== 'tree',
            })
          }, 50)
      },
    })
  }, [initial.data, qc, space])

  // Engine rows: when a node's attention changes, say so (computed by Conjury).
  const root = useQuery({ queryKey: ['canvas', space, space], queryFn: () => api.canvas(space) })
  const seen = useRef<Map<string, EngineRow> | null>(null)
  useEffect(() => {
    if (!root.data) return
    const now = signalKeys(root.data)
    if (seen.current) {
      const added = [...now.entries()].filter(([k]) => !seen.current!.has(k)).map(([, r]) => r)
      if (added.length) setEngine((rows) => [...rows, ...added].slice(-50))
    }
    seen.current = now
  }, [root.data])

  const activity = useMemo<ActivityRow[]>(() => {
    const events = [...(initial.data?.events ?? []).slice().reverse(), ...streamed]
    const rows: ActivityRow[] = [
      ...events.map((event) => ({ kind: 'event' as const, event })),
      ...engine,
    ]
    const time = (r: ActivityRow) => (r.kind === 'event' ? r.event.time : r.time)
    return rows.sort((a, b) => time(b) - time(a))
  }, [initial.data, streamed, engine])

  const value = useMemo(
    () => ({ space, activity, streamOpen, fresh, ticked, writing }),
    [space, activity, streamOpen, fresh, ticked, writing],
  )
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>
}
