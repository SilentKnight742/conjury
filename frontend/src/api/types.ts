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
  /** The mapping session stopped waiting after the idle time. */
  paused?: boolean
  /** The command that resumes it ("/mcp__conjury__map"). */
  resume?: string
  task?: number | null
  sessions?: { connection: number; label: string; task: number | null }[]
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
  paused?: boolean
}

export interface NewConnection {
  connection: Connection
  token: string
  url: string
  command: string
  /** What to type in Claude Code once its MCP servers connect ("/mcp__conjury__map"). */
  start: string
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

// ---------- G3.5: layers, the canvas as stored intent, blocks ----------

/** A cell as the layer read models give it: its value and where it came from. */
export interface MarkedCell {
  value: unknown
  mark: string
  source?: string
}
export type Fields = Record<string, MarkedCell>

/** The four signals: red failing, amber watch, blue needs you, gray changed. */
export type Tone = 'fail' | 'needs' | 'watch' | 'changed'

export interface ObjSignal {
  tone: Tone
  label: string
  tainted: boolean
}

export interface ObjTag {
  widget: number
  record: number
  tag: string
  tainted: boolean
}

export interface CanvasObject {
  id: number
  /** The block that draws it (docs/design/blocks.md). */
  block: string
  target: { type: 'node' | 'record'; id: number } | null
  made_by: string | null
  tags: ObjTag[]
  /** Added by Claude Code since you last looked. */
  fresh: { time: number; event: number } | null
  fields: Fields
  shape?: string
  node?: { id: number; title: string; kind: string; explored: string }
  signal: ObjSignal | null
}

export interface CanvasSection {
  id: number
  title: string
  sub: string | null
  width: number
  columns: number
  after: number | null
  /** Where you moved it, and the size you gave it (null: laid out). */
  x: number | null
  y: number | null
  w: number | null
  h: number | null
  temporary: boolean
  widget: number | null
  fog: boolean
  signal: ObjSignal | null
  objects: CanvasObject[]
}

export interface Badge {
  label: string
  tone: string
  tainted?: boolean
  widget?: number
  node?: number
}

export interface CanvasNodeCard {
  id: number
  title: string
  kind: string
  explored: string
  count: number | null
  count_unit: string | null
  /** The child's profile line. */
  summary?: MarkedCell | null
  contents: string[]
  signal: Tone | null
  badges: Badge[]
  touches: number[]
  placed: boolean
}

export interface Landing {
  title: string
  path: string[]
  purpose: MarkedCell | null
  core_idea: MarkedCell | null
  how_used: MarkedCell | null
  index: { section: number; title: string; count: number }[]
  parts: { id: number; title: string }[]
  cta: { kind: 'read' | 'ask'; text: string } | null
  empty: boolean
}

export interface LayerNode {
  id: number
  title: string
  kind: string
  explored: string
}

export interface LayerCanvas {
  node: LayerNode
  landing: Landing
  sections: CanvasSection[]
  nodes: CanvasNodeCard[]
  focus: number | null
  seen: number
  now: number
}

export interface LayerCard {
  id: number
  title: string
  kind: string
  explored: string
  short: string
  summary: MarkedCell | null
  count: number | null
  count_unit: string | null
  signal: Severity | null
  signals: number
  badges: Badge[]
  inside: { count: number; label: string | null }
  contents?: string[]
}

export interface LayerEdge {
  from: number
  to: number
  kind: string
  style: string
  label: string | null
  tainted: boolean
}

export interface LayerStub {
  side: 'in' | 'out'
  node: number | null
  record: number | null
  title: string | null
  kind: string | null
  label: string | null
}

export interface LayerView {
  node: LayerCard
  trail: { id: number; title: string; kind: string }[]
  depth: number
  children: LayerCard[]
  edges: LayerEdge[]
  stubs: LayerStub[]
  now: number
}

export interface RailRecord {
  id: number
  node: number
  shape: string
  cells: Record<string, MarkedCell>
}

export interface RailWidget {
  id: number
  title: string
  icon: string
  view: string
  scope: string
  badge: { type: 'count'; n: number } | { type: 'steps'; done: number; total: number } | null
  config: { main?: string; sub?: string; meta?: string; filter?: string; made_from?: string[] }
  overlay: { link_kind: string; tag: string; badge?: string | null } | null
  asked_at: string | null
  asked_in: { message: number; text: MarkedCell | null } | null
  placed: { section: number; canvas: number } | null
  signal: 'fail' | null
  records: RailRecord[]
}

export interface RelatedItem {
  /** "issue", "called from", "calls", "checked by"... */
  relation: string
  /** ↑ ← → ↓ */
  arrow: string
  label: string | null
  canvas: { id: number; title: string } | null
  object: CanvasObject
}

export interface ThreadRef {
  n: number
  canvas: { id: number; title: string }
  section: string | null
  object: CanvasObject
  related: RelatedItem[]
}

export type ThreadCard =
  | { type: 'widget'; id: number; title: string; icon: string; made_from: string[]; overlay: RailWidget['overlay'] }
  | { type: 'gap'; asked_for: string | null; missing: string | null; words: string | null; did_instead: string | null }
  | TaskCard
  | ScopeCard
  | HandoffCard

export type TaskStatus = 'proposed' | 'approved' | 'declined' | 'running' | 'handed_off'

/** A task the agent proposed from chat ("take #12"): its files are the scope. */
export interface TaskCard {
  type: 'task'
  id: number
  issue: number | null
  title: MarkedCell
  status: TaskStatus
  files: string[]
  scope: string[]
  plan: MarkedCell | null
  reason: MarkedCell | null
}

/** An edit outside the task's files, asked before it is made. */
export interface ScopeCard {
  type: 'scope'
  id: number
  task: number
  files: string[]
  reason: MarkedCell | null
  status: 'pending' | 'approved' | 'declined'
}

/** The handoff: git diff --stat as reported, checked against the scope. */
export interface HandoffCard {
  type: 'handoff'
  id: number
  task: number
  issue: number | null
  stat: MarkedCell | null
  files: string[]
  outside: string[]
  branch: MarkedCell | null
}

export interface TaskSession {
  token: string
  task: number
  issue: number | null
  title: string
  scope: string[]
  url: string
}

export interface ThreadMessage {
  id: number
  author: string
  time: number
  kind: 'user' | 'reply' | 'action'
  text: MarkedCell
  reply_to: number | null
  layer: { id: number; title: string }
  refs: ThreadRef[]
  card: ThreadCard | null
}

export interface Thread {
  thread: { id: string; title: string }
  messages: ThreadMessage[]
}

export interface Rails {
  left: { kind: string; widgets: { block: string; title: string; icon: string }[] }[]
  right: RailWidget[]
  agent: Presence
}

export interface TreeNode {
  id: number
  title: string
  kind?: string
  children?: TreeNode[]
}
