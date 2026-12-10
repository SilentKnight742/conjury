/**
 * Where the agent is and what it does, from the event stream: the live
 * line's text, the canvas it works on (Follow goes there) and the object it
 * just placed (the camera holds on it; the minimap blips there).
 */
import type { EventRow, Operation } from '../api/types'
import { BUSY_MS } from './pill'

export interface AgentAt {
  time: number
  event: number
  /** The layer it acts on. */
  canvas: number | null
  /** The object it just placed there, if any. */
  placement: number | null
  /** What it does, for the live line: "adding an explanation". */
  doing: string
}

const SHAPE_WORD: Record<string, string> = {
  explanation: 'an explanation',
  code_reference: 'a file',
  step: 'a step',
  issue: 'an issue',
  note: 'a note',
  snippet: 'code',
  ci_runs: 'CI runs',
  profile: 'what a node holds',
  change: 'a change',
  excerpt: 'an excerpt',
}

const num = (v: unknown): number | null => (typeof v === 'number' ? v : null)

function describe(ops: Operation[]): Omit<AgentAt, 'time' | 'event'> | null {
  let canvas: number | null = null
  let placement: number | null = null
  let doing = ''
  for (const o of ops) {
    if (o.op === 'place' && num(o.section_id) !== null) {
      canvas = num(o.canvas)
      placement = num(o.id) ?? null
      doing ||= 'adding to the canvas'
    } else if (o.op === 'create_section') {
      canvas ??= num(o.canvas)
      doing ||= `making a section`
    } else if (o.op === 'create_record') {
      canvas ??= num(o.node)
      const shape = String(o.shape ?? '').split('.').pop()!.split('@')[0]
      if (shape === 'message') doing ||= 'replying'
      else doing ||= `writing ${SHAPE_WORD[shape] ?? 'a record'}`
    } else if (o.op === 'create_node') {
      canvas ??= num(o.parent)
      doing ||= `mapping ${String(o.title ?? 'a node')}`
    } else if (o.op === 'set_cell' || o.op === 'link') {
      doing ||= o.op === 'link' ? 'connecting things' : 'updating'
    }
  }
  if (!doing) return null
  return { canvas, placement, doing }
}

/** The agent's latest action, or null when it hasn't acted for a while. */
export function agentAt(events: EventRow[], now: number, busyMs = BUSY_MS): AgentAt | null {
  const latest = [...events]
    .filter((e) => e.status === 'applied' && e.actor.startsWith('agent:'))
    .sort((a, b) => b.id - a.id)
  for (const e of latest) {
    if (now - e.time > busyMs) return null
    const d = describe(e.operations)
    if (d) return { ...d, canvas: d.canvas ?? e.nodes?.[0] ?? null, time: e.time, event: e.id }
  }
  return null
}

/** The objects placed by an event stream, in order (for pacing). */
export function placedIds(events: EventRow[]): number[] {
  return events.flatMap((e) => e.operations.filter((o) => o.op === 'place' && o.section_id !== undefined).map((o) => o.id!))
}
