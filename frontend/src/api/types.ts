/** The shapes the Conjury API returns (backend: conjury.api and conjury.views). */

export type Mark = 'outside' | 'derived' | 'agent' | null
export type Severity = 'act_now' | 'needs_you' | 'watch' | 'changed'

export interface NodeRow {
  id: number
  space_id: number
  parent_id: number | null
  title: string
  created_event: number
  created_at: number
}

export interface Cell {
  slot: string
  kind: string
  value: unknown
  source: string | null
  tainted: boolean
  mark: Mark
  event_id: number
  updated_at: number
}

export interface Endpoint {
  type: 'node' | 'record' | 'cell' | 'widget'
  id: number
  slot?: string
}

export interface LinkRow {
  id: number
  kind: string
  from: Endpoint
  to: Endpoint
  source: string | null
  tainted: boolean
  mark: Mark
}

export interface Who {
  actor: string
  time: number
  event: number
}

export interface Signal {
  rule: string
  severity: Severity
  label: string
  detail?: string
  quote?: string
  record: number
  node?: number
  tainted: boolean
  sources: string[]
}

export interface RecordView {
  id: number
  space_id: number
  node_id: number
  shape: string
  shape_ref: string
  created_event: number
  cells: Cell[]
  links: LinkRow[]
  signals?: Signal[]
  created?: Who
  set_by?: Record<string, Who>
}

export interface Placement {
  id: number
  canvas_id: number
  target: Endpoint
  x: number
  y: number
  w: number
  h: number
  layer: number
  section: string | null
}

export type View = 'card' | 'list' | 'checklist' | 'map' | 'notes' | 'table' | 'metric'

/** Which slot fills which part of a view (conventions fill the gaps). */
export interface FieldMap {
  main?: string
  sub?: string
  meta?: string
  body?: string
  done?: string
  badge?: string
  code?: string
  hot_line?: string
  quote?: string
}

export interface Widget {
  id: number
  node_id: number
  view: View
  title: string
  binding: { query?: Record<string, unknown>; records?: number[] }
  config: FieldMap
  placement: Placement | null
  records: RecordView[]
}

export interface Count {
  shape: string
  n: number
  one: string
  many: string
  done?: number
}

export interface ChildCard extends NodeRow {
  placement: Placement | null
  signals: Signal[]
  signal_count: number
  counts: Count[]
  lead: string | null
  item: number | null
}

export interface Ghost {
  item: number
  outline: number
  kind: 'initial' | 'addition'
  title: string
  contents: string | null
  deferred: boolean
  state: 'approved' | 'proposed'
}

export type Rollup = Record<Severity, number>

export interface Canvas {
  node: NodeRow
  path: { id: number; title: string }[]
  lead: string | null
  item: number | null
  counts: Count[]
  signals: Signal[]
  rollup: Rollup
  children: ChildCard[]
  ghosts: Ghost[]
  widgets: Widget[]
  records: (RecordView & { placement: Placement })[]
}

export interface Presence {
  connected: boolean
  connection?: number
  label?: string
  last_seen?: number
}

export interface SpaceStatus {
  space: NodeRow
  brief: { text?: string; repo?: string }
  /** The space in a few lines (the root record's `lines`), for the top bar. */
  summary?: { text: string; source: string | null; tainted: boolean; mark: Mark } | null
  agent: Presence
  connections: number
  now: number
  last_agent_write: number | null
  questions: { open: number; asked: number; this_round_open: number }
  outline: {
    pending: number | null
    approved: boolean
    nodes: number
    built: number
    waiting: string[]
  }
  counts: { records: number; events: number; gaps: number }
}

export interface Operation {
  op: string
  id?: number
  mark?: Mark
  source?: string
  [key: string]: unknown
}

export interface EventRow {
  id: number
  space_id: number
  time: number
  actor: string
  on_behalf_of: string | null
  cause_id: number | null
  status: 'applied' | 'refused'
  tainted: boolean
  operations: Operation[]
  refusal: { index: number | null; code: string; message: string } | null
  /** Only on streamed events: the nodes the event touched. */
  nodes?: number[]
}

export interface MarkedValue {
  value: unknown
  mark: string
  source?: string
}

export interface Question {
  id: number
  text: string
  why: string | null
  choices: string[]
  free_text: boolean
  round: number | null
  answer: MarkedValue | null
}

export interface OutlineItem {
  id: number
  position: number
  title: string
  root: boolean
  parent_node: number | null
  parent_item: number | null
  reason: string
  contents: string | null
  sources: string[]
  deferred: boolean
  status: 'proposed' | 'approved' | 'removed'
  note: string | null
  node: number | null
}

export interface Outline {
  id: number
  created_event: number
  kind: 'initial' | 'addition'
  status: 'proposed' | 'approved' | 'declined' | 'superseded'
  note: string | null
  left_out: { title: string; reason: string }[]
  items: OutlineItem[]
}

export interface Message {
  id: number
  author: string
  time: number
  kind: 'user' | 'reply' | 'action'
  text: { value: string; mark: string; source?: string }
  reply_to: number | null
}

export interface Connection {
  id: number
  space_id: number
  actor: string
  label: string
  created_at: number
  last_seen: number | null
  revoked: boolean
  connected: boolean
}

export interface NewConnection {
  connection: Connection
  token: string
  url: string
  command: string
}

export interface Shape {
  key: string
  version: number
  slots: { name: string; kind: string }[]
  label?: { one: string; many: string }
}

export interface Gap {
  id: number
  time: number
  actor: string
  asked_for: string
  missing: 'view' | 'tool' | 'write' | 'expr' | 'connector'
  node: number | null
  words: string | null
  did_instead: string | null
  status: 'open' | 'wont_do' | 'done'
}

export interface DeleteRequest {
  id: number
  target_type: 'node' | 'record' | 'link'
  target_id: number
  summary: string | null
  status: 'pending' | 'confirmed' | 'declined'
  reason: MarkedValue
  created_event: number
}
