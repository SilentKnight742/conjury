/** Small formatting helpers shared by the screens. */
import type { Cell, Connection, SpaceStatus, Count, EventRow, FieldMap, Mark, RecordView, Rollup, Severity, Signal } from '../api/types'

export const SEVERITY_ORDER: Severity[] = ['act_now', 'needs_you', 'watch', 'changed']
export const SEVERITY_WORD: Record<Severity, string> = {
  act_now: 'act now',
  needs_you: 'needs you',
  watch: 'watch',
  changed: 'changed',
}

export function sortSignals(signals: Signal[]): Signal[] {
  return [...signals].sort(
    (a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity),
  )
}

export type ActorKind = 'agent' | 'user' | 'engine'

export function actorKind(actor: string): ActorKind {
  if (actor.startsWith('agent:')) return 'agent'
  if (actor.startsWith('user:')) return 'user'
  return 'engine'
}

export function actorName(actor: string): string {
  return { agent: 'Claude Code', user: 'You', engine: 'Conjury' }[actorKind(actor)]
}

const pad = (n: number) => String(n).padStart(2, '0')

export function clock(ms: number, seconds = false): string {
  const d = new Date(ms)
  return `${pad(d.getHours())}:${pad(d.getMinutes())}${seconds ? `:${pad(d.getSeconds())}` : ''}`
}

/** A day as a date: "14 Jun 2025" (widgets show dates, not "546 d ago"). */
export function shortDate(ms: number): string {
  return new Date(ms).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** "12 s ago", "5 min ago", "3 h ago"; older: "14 Jun 2025, 14:02". */
export function seenAgo(ms: number, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - ms) / 1000))
  if (s < 60) return `${s} s ago`
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${new Date(ms).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}, ${clock(ms)}`
}

/** A GitHub repo as https://github.com/owner/name (the backend's canonical
 * form), from owner/name, github.com/owner/name or a URL inside the repo;
 * null when it is not one. */
export function canonicalRepo(given: string): string | null {
  const s = given.trim().replace(/\/+$/, '')
  const host = /^(?:https?:\/\/)?(?:www\.)?github\.com\//i
  const rest = host.test(s) ? s.replace(host, '') : s.includes('://') || s.split('/').length !== 2 ? null : s
  if (rest === null) return null
  const m = /^([A-Za-z0-9_.-]{1,100})\/([A-Za-z0-9_.-]{1,100})(?:\/.*)?$/.exec(rest)
  if (!m) return null
  const name = m[2].replace(/\.git$/, '')
  if (!name || m[1].startsWith('.') || name.startsWith('.')) return null
  return `https://github.com/${m[1]}/${name}`
}

/** The connect card's line above "New connection", from the real state:
 * a token is shown once, so only a live session is sure to still have it. */
export function connectHint(s: Pick<SpaceStatus, 'agent' | 'connections'>): string {
  const a = s.agent
  if (!s.connections) return 'Make a connection for this space: you get an address and a command for Claude Code.'
  if (a.connected)
    return `Claude Code is connected now (session ${String(a.connection ?? '').padStart(4, '0')}); nothing to do here. Make a new connection only for a second session.`
  if (a.paused)
    return `Claude Code paused but is still running: type ${a.resume ?? '/mcp__conjury__map'} in its terminal. If you closed that terminal, make a new connection.`
  if (a.last_seen)
    return 'The last session ended. Its token still works if you kept it (it was shown only once); otherwise make a new connection.'
  return "This space has a connection nothing has used yet. If you don't have its token (it was shown only once), make a new connection."
}

/** A connection's state, for the connections list. */
export function connectionState(c: Pick<Connection, 'connected' | 'paused' | 'last_seen'>, now = Date.now()): string {
  if (c.connected) return `connected · seen ${seenAgo(c.last_seen ?? now, now)}`
  if (c.paused) return `paused · last seen ${seenAgo(c.last_seen ?? now, now)}`
  if (c.last_seen) return `ended · last seen ${seenAgo(c.last_seen, now)}`
  return 'never connected'
}

export function today(ms = Date.now()): string {
  return new Date(ms).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
}

/** "github:lumen-db/lumen/bindings/python/src/cursor.rs" -> "cursor.rs", "#431", a host... */
export function shortSource(source: string): string {
  if (source === 'self') return 'its own words'
  if (source.startsWith('github:')) {
    const rest = source.slice(7)
    const issue = rest.match(/#(\d+)$/)
    if (issue) return `#${issue[1]}`
    const parts = rest.split('/')
    if (parts.length <= 2) return 'GitHub'
    const last = parts[parts.length - 1]
    return last || parts[parts.length - 2] + '/'
  }
  if (source.startsWith('url:')) {
    try {
      return new URL(source.slice(4)).host
    } catch {
      return source.slice(4)
    }
  }
  return source
}

/** "from README.md and GitHub" for a set of sources. */
export function fromLine(sources: (string | null | undefined)[]): string {
  const names = [...new Set(sources.filter((s): s is string => !!s && s !== 'self').map(shortSource))]
  if (!names.length) return ''
  if (names.length === 1) return `from ${names[0]}`
  return `from ${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}

/** The strongest mark among cells: outside > derived > agent > none. */
export function strongestMark(cells: Pick<Cell, 'mark'>[]): Mark {
  const order: Mark[] = ['outside', 'derived', 'agent']
  for (const m of order) if (cells.some((c) => c.mark === m)) return m
  return null
}

export function markText(mark: Mark | string | null | undefined): string {
  if (mark === 'outside') return '↗ outside data'
  if (mark === 'derived') return '↗ derived'
  return ''
}

export function cell(record: RecordView, slot: string | undefined): Cell | undefined {
  return slot ? record.cells.find((c) => c.slot === slot) : undefined
}

export function value(record: RecordView, slot: string | undefined): unknown {
  return cell(record, slot)?.value ?? null
}

const CONVENTIONS: Required<Record<keyof FieldMap, string[]>> = {
  main: ['title', 'path', 'name'],
  sub: ['reason', 'detail', 'summary', 'role', 'body'],
  meta: [],
  body: ['lines', 'body'],
  done: ['done'],
  badge: ['kind'],
  code: ['code', 'excerpt'],
  hot_line: ['hot_line'],
  quote: [],
}

/** The slot a widget uses for a part: its field map first, then the conventions. */
export function fieldSlot(record: RecordView, map: FieldMap, part: keyof FieldMap): string | undefined {
  if (map[part]) return map[part]
  return CONVENTIONS[part].find((s) => record.cells.some((c) => c.slot === s))
}

export function field(record: RecordView, map: FieldMap, part: keyof FieldMap): unknown {
  return value(record, fieldSlot(record, map, part))
}

export function asText(v: unknown): string {
  if (v === null || v === undefined) return ''
  if (typeof v === 'string') return v
  return String(v)
}

/** A count chip: "3 files", "0 of 7 plan steps". */
export function countLabel(c: { n: number; one: string; many: string; done?: number }): [string, string] {
  if (c.done !== undefined) return [`${c.done} of ${c.n}`, c.many]
  return [String(c.n), c.n === 1 ? c.one : c.many]
}

export interface EventSummary {
  verb: string
  target: string
  source: string
  refused: boolean
  gap: boolean
}

/** One Activity row for an event: what happened, to what, from where. */
export function summarise(ev: EventRow, titles: Map<number, string>): EventSummary {
  const ops = ev.operations
  const sources = ops.map((o) => o.source)
  const nodeTitle = (id: unknown) => (typeof id === 'number' ? (titles.get(id) ?? `node ${id}`) : '')
  const base = { source: fromLine(sources), refused: false, gap: false }
  if (ev.status === 'refused') {
    const msg = ev.refusal?.message ?? ''
    const named = msg.match(/^(create node '[^']*')/)
    return { ...base, refused: true, verb: 'Refused:', target: named ? named[1] : msg.split(':')[0] }
  }
  const first = ops[0]
  const shape = (o: (typeof ops)[number]) => String(o.shape ?? '').split('@')[0]
  const creates = ops.filter((o) => o.op === 'create_record')
  if (creates.some((o) => shape(o) === 'core.gap')) {
    const gap = creates.find((o) => shape(o) === 'core.gap')!
    return { ...base, gap: true, verb: 'Logged a gap:', target: asText((gap.cells as Record<string, unknown>).asked_for) }
  }
  const request = creates.find((o) => shape(o) === 'core.delete_request')
  if (request) {
    const c = request.cells as Record<string, unknown>
    return { ...base, verb: 'Asked to delete', target: asText(c.summary) }
  }
  if (creates.some((o) => shape(o) === 'core.outline')) {
    const items = creates.filter((o) => shape(o) === 'core.outline_item').length
    return { ...base, verb: 'Proposed', target: `an outline · ${items} node${items === 1 ? '' : 's'}` }
  }
  if (creates.length && creates.every((o) => shape(o) === 'core.question'))
    return { ...base, verb: 'Asked', target: `${creates.length} question${creates.length === 1 ? '' : 's'}` }
  if (creates.length && creates.every((o) => shape(o) === 'core.message')) {
    const cells = creates[0].cells as Record<string, unknown>
    const verb = cells.kind === 'action' ? asText(cells.text) : cells.kind === 'user' ? 'Wrote in' : 'Replied in'
    return { ...base, verb: cells.kind === 'action' ? '' : verb, target: cells.kind === 'action' ? verb : nodeTitle(creates[0].node) }
  }
  if (first.op === 'create_space') return { ...base, verb: 'Created the space', target: asText(first.title) }
  if (first.op === 'grant') return { ...base, verb: 'Connected', target: 'Claude Code' }
  if (first.op === 'revoke') return { ...base, verb: 'Removed', target: 'the agent connection' }
  if (first.op === 'create_node') return { ...base, verb: 'Created node', target: asText(first.title) }
  if (creates.length) {
    const nodes = [...new Set(creates.map((o) => o.node))]
    return {
      ...base,
      verb: `Wrote ${creates.length} record${creates.length === 1 ? '' : 's'} in`,
      target: nodes.map(nodeTitle).join(', '),
    }
  }
  const sets = ops.filter((o) => o.op === 'set_cell')
  if (sets.length) {
    const status = sets.find((o) => o.slot === 'status')
    if (status && status.value === 'approved') return { ...base, verb: 'Approved', target: 'the outline' }
    if (status && status.value === 'declined') return { ...base, verb: 'Asked for changes to', target: 'the outline' }
    if (status && status.value === 'confirmed') return { ...base, verb: 'Confirmed', target: 'a delete' }
    if (sets.some((o) => o.slot === 'answer')) return { ...base, verb: 'Answered', target: asText(sets[0].value) }
    if (sets.some((o) => o.slot === 'done' && o.value === true)) return { ...base, verb: 'Ticked', target: 'a plan step' }
    return { ...base, verb: `Set ${sets.length} value${sets.length === 1 ? '' : 's'}`, target: '' }
  }
  if (first.op === 'create_widget') return { ...base, verb: 'Added', target: asText(first.title) }
  if (first.op === 'place') return { ...base, verb: 'Arranged', target: nodeTitle(first.canvas) }
  if (first.op === 'link') return { ...base, verb: `Linked ${ops.length}`, target: asText(first.kind).split('.')[1] ?? '' }
  if (first.op.startsWith('delete')) return { ...base, verb: 'Deleted', target: asText(first.op.split('_')[1]) }
  return { ...base, verb: first.op.replace(/_/g, ' '), target: '' }
}

export function topSeverity(rollup: Rollup): Severity | null {
  return SEVERITY_ORDER.find((s) => rollup[s] > 0) ?? null
}

/** Same-label counts (two note shapes) merge into one fact. */
export function mergeCounts(counts: Count[]): Count[] {
  const by = new Map<string, Count>()
  for (const c of counts) {
    const prev = by.get(c.many)
    by.set(c.many, prev ? { ...prev, n: prev.n + c.n } : { ...c })
  }
  return [...by.values()]
}
