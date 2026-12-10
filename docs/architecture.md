# Conjury architecture (draft 4, 2026-12-07)

Product name: **Conjury** (renamed from Doctus on 2026-12-02; "space" and
"node" stay as working terms). This document describes the
**core platform** and how **mods** sit on it. It is the reference for all
planning chats and for Claude Code. Decisions marked *open* still need Apoorv.

Changes in draft 4: the three spaces (map, canvas, panels; section 5a) and
the utility-first method for designing every mod (principle 10). Widgets
move off the canvas into panels; nodes carry badges; the canvas holds the
information objects of the current layer.

Changes in draft 3: renamed to Conjury; the brief and outline step
(section 4.10); the first slice is the contributor mod on GitHub; the
Cartwheel test case is retired in favour of lumen.

Changes in draft 2: a kernel of atomic units (the cell is the data atom;
everything else is composed from the kernel); section 3 rewritten around it;
taint tracking; space organisation (section 4); design direction (section 5).

## 1. Framing
- **Core platform**: a small kernel of atomic units, and everything composed
  from it: nested nodes, records, shapes, views, widgets, rules, events,
  agents. It is not "for" anything on its own.
- **Mods**: packages that turn the core into a product for one use case. The
  first slice is the **contributor mod** (understand a GitHub repo and work on
  an issue); the larger target is the **PM mod**: a live, AI-maintained model
  of a software project, synced from the team's tools. Later mods: trips, research, worldbuilding,
  investigation; eventually a general version users customise.
- **Blocks are ours.** The team builds, tests and versions every kernel unit
  and every block composed from it. Customer-facing agents only compose tested
  blocks, and only write code against tested block APIs. Users never see this
  boundary.
- **Real first (decided 2026-12-01).** No simulation phase. The first slice
  is the **contributor mod**: a person describes what they want to do with a
  GitHub repo (for example, make a first contribution), Claude Code maps only
  what that needs into a live space over Conjury's MCP server, and the person
  then works on an issue with that space as context.
- Reference case: `docs/test-case-lumen.md`.

## 2. Principles
1. A small kernel; everything else is a composition of it.
2. Everything is a node; the space is the root node; nesting has no fixed depth.
3. Records live once, at node scope; widgets are windows onto them.
4. Every change is an operation; every applied operation is an event; current
   state is derived from events.
5. Deterministic engines verify; AI reasons and proposes.
6. Outside content is data, never instructions; it is tainted and the taint is
   enforced in code.
7. Every cell, event and read carries an actor and a scope (permission hooks
   from day one, even while single-user).
8. Spaces are built for a stated purpose: the agent starts from the user's
   brief and builds only what it needs (section 4.10).
9. Agents never fake a capability: a missing block means "not possible yet",
   and the gap is logged.
10. **Utility first, then the view.** For every mod, we play through a real
    scenario (a person doing the objective, or watching an agent do it),
    list what they need to know and do at each moment, and only then design
    the most effective view for it. The view is chosen per mod; the three
    spaces (section 5a) stay the same.

## 3. The kernel (atomic units)
Eight units. Only the team adds or changes kernel units.

### 3.1 Cell (the data atom)
- One value of one kind, with a stable address.
- Kinds: text, rich text run, number (with unit, currency, percent), date,
  datetime, duration, boolean, choice, url, email, file (image, video, audio,
  document), location, code, empty.
- **Computed cells**: the value is an expression over other cells (spreadsheet
  semantics), recomputed when any input changes.
- Metadata on every cell: provenance (which event/source set it, when),
  **taint** (whether its value came from outside), scope (for permissions),
  optional constraints (required, range, allowed choices).

### 3.2 Link (the relation atom)
- A typed, directed relation between any two addressable things: cells,
  records, nodes, actors, events.
- Link kinds are themselves defined in blocks (references, "blocks / blocked
  by", "decided in", "evidence for", "owner of", parent/child for trees and
  graphs), each with optional constraints (cardinality, no cycles).

### 3.3 Expression (the computation atom)
- One small, pure, safe language used everywhere: computed cells, rollups,
  query filters and sorts, rule conditions, view bindings.
- No side effects, deterministic, time- and memory-limited. *Open*: syntax.

### 3.4 Operation (the change atom)
- The smallest change: set a cell, insert/remove a cell in a collection,
  create/delete a record, link/unlink, create/move/delete a node, place/move/
  resize something, grant/revoke.
- Every change from a person, agent, connector or rule is a batch of
  operations, validated by the block engine (shapes, constraints, links,
  permissions, taint policy) before it is applied.

### 3.5 Event (the history atom)
- An applied operation batch: id, time, actor, scope, operations, cause (the
  event or proposal that led to it), taint of its inputs.
- Append-only. Gives history, "what changed since…", undo, audit, replay, and
  drives reactions.

### 3.6 Placement (the space atom)
- Where something sits on a canvas: canvas (node), position, size, layer,
  optional section.

### 3.7 Render atom (the visual atom)
- The smallest visual pieces: text, number, badge/chip, icon, image, media
  player, bar, chart mark (point, line, area, rect), container (stack, grid,
  free), divider, and controls (button, input, toggle, select).
- Bound to cells through expressions. All views are compositions of these.

### 3.8 Grant (the permission atom)
- Actor + ability (view, comment, edit, approve, administer, run agent) +
  scope (a node subtree, a shape, a record, or a single cell).
- Actors: users, teams, agents, connectors.

## 4. Compositions (built from the kernel)

### 4.1 Records, collections and shapes
- **Record (object)**: named cells under one identity, home in one node. A
  Decision is a record of question, options, status, owner and due cells.
- **Collections**: arrangements of cells and links: list (ordered cells), table
  (rows x columns; every cell addressable), tree and graph (records + links),
  sequence (ordered, optionally time-based).
- **Document**: a list of rich-text cells (one per paragraph or block), so any
  record can link to the exact paragraph that justifies it.
- **Shape (type)**: a reusable recipe for a record: named slots, cell kinds,
  constraints, default views and rules. Versioned; belongs to a mod.
- **Sources**: a record or cell can be bound to an outside field (a Linear
  ticket's status, a PR's state). Connector-written cells are tainted.

### 4.2 Views and widgets
- **View**: render atoms arranged and bound to cells by expressions. Card,
  document, table, list, checklist, board, timeline/Gantt, calendar, map,
  graph, chart, gallery, metric/progress, form and embed are saved view
  compositions in the block library. Agents can compose new views from atoms.
- **Widget** (revised 2026-12-07): a tool for acting on, explaining or
  tracking things = view + binding + **scope**, shown in a **panel**, not
  placed on the canvas. Scopes: universal (always available), layer/node
  (available inside a node), resource-bound (appears when an object is
  selected, for example a file), task-bound (for example "working on #431").
  Every widget has a compact form (row) and a full form.
- **Object**: an information item shown on the canvas of the current layer
  (a file, a diagram, a flow, an issue pin): placement + view of a record.
- **Badge**: a small informational or alert element on a node on the map
  (attention signals, "agent writing cursor.rs", counts).

### 4.3 Behaviours
- **Formulas and rollups**: computed cells.
- **Queries**: expression-based filter/sort/group/aggregate across nodes;
  always permission-filtered.
- **Rules**: event pattern (trigger) + expression (condition) + operations or
  agent run (action). Triggers: cell/record change, source event, time, manual
  (button), proposal outcome.
- **Scripts** (*later*): code against the tested block SDK, sandboxed, with the
  caller's grants.

### 4.4 Nodes
- A node = a scope (grants, policies, its agent) + a canvas of placements
  (widgets, child nodes, sections) + the records whose home it is.
- The space is the root node.

### 4.5 Blocks and the block library
- A **block** is any tested, versioned unit agents may use: kernel units,
  shapes, view compositions, link kinds, rule triggers/actions, connector
  capabilities, SDK functions.
- **Capability gaps**: a request needing a missing block gets "not possible
  yet", and a gap record (request, context, mod). Gaps drive our roadmap.

### 4.6 Connectors
- Bring outside tools in as operations (and so events), mostly as MCP clients
  to the tools' own MCP servers; webhooks or polling where needed.
- A connector maps outside records to shapes and outside changes to
  operations. Credentials belong to a node and a user. Everything it writes is
  tainted.

### 4.7 Agents
- **Node agents** (scoped to a node and its descendants) and the **space
  agent** (root). Mods supply their instructions and allowed tools.
- Tools: queries, operations, "define a shape", "compose a view", place
  widgets, open proposals, write scripts (*later*). Nothing outside the block
  library.
- **Plan → verify → preview → apply**: the agent plans operations; the block
  engine validates them; a preview or a proposal where policy requires; then
  events.
- Agents wake on events (rules or subscriptions) for judgement work, for
  example turning a meeting note into proposed decision changes.

### 4.8 Jurisdiction and proposals
- Roles per node (owner, editor, commenter, viewer) expand to grants.
  Visibility inherits down the tree unless a node restricts it.
- **Proposals**: operation batches that need confirmation. Node policy decides
  what an agent may apply directly; proposals route up the hierarchy to whoever
  has jurisdiction; the outcome is an event.
- Single-user now: one user, owner everywhere; every check still runs.

### 4.9 Mods
- **Manifest**: name, version, required blocks and versions, shapes, link
  kinds, view compositions, widget templates, rules, connectors and mappings,
  agent instructions and tools, starter spaces, onboarding.
- **Base mod**: note, document, image, link, table, checklist.
- **Code mod (first slice; section 5a)**: repository, area, issue, pull request,
  code reference (file, symbol, line range), guide (how to build, test and
  contribute), plan step, note; links: touches, fixes, related, part of;
  attention for a contributor (maintainer replied, someone else took the
  issue, a rule to follow). Only the shapes the outline needs are used.
- **PM mod (larger target)**: project, team, workstream, feature, task, decision,
  meeting, risk, milestone, endpoint, design frame, release, incident, metric;
  connectors for the repo, CI/CD, tickets, chat, meetings, design, monitoring;
  rules such as "a meeting note changes a decision → propose updates to
  affected nodes"; a project-health tracker on the root; role-based views.

### 4.10 The brief and the outline (how every space starts)
- A space starts with a **brief**: what the person wants to do, in their own
  words, plus the sources (for the first slice, a GitHub repo).
- The agent may ask up to three short questions, then proposes an
  **outline**: the nodes it will create and what goes in each, with a one-line
  reason per node tied to the brief. Nothing is built until the person
  approves it (they can remove nodes or add a note).
- The agent builds only the approved outline. Asking for more later goes
  through the same propose-approve step. This keeps spaces free of things the
  person did not ask for, and it is the space-level form of plan → preview →
  apply.
- The brief is stored on the root node; it is part of every agent's context
  in that space.

## 5. Organising a space (no connection lines)
Connections were dropped (2026-11-29). What they provided comes from four
compositions:
- **Nesting** (abstraction): lasting ownership; a node inside a node.
- **Sections** (segregation): labelled regions on a canvas (placements);
  loose grouping without a new level.
- **Lenses**: temporary rearrangement of a node's children by any cell (team,
  status, owner, milestone, severity); a view over the children; the user's
  layout is untouched.
- **Relation focus**: selecting a node lights up related nodes with a reason
  chip, from links ("touches cursor.rs"); everything else dims; nothing
  drawn permanently.
- The agent may propose sections or a new parent node when a canvas gets
  crowded.
- *Open*: direct relations only or chains; collapsible sections (discuss after
  the architecture).

## 5a. The three spaces (decided 2026-12-07)
Conjury for code is **an IDE, but a much better one**: you open a repo in it
the way you open one in an IDE. It has no built-in purposes. What you want
to do (contribute, study, review, evaluate) you ask the agent for, and it
composes the widgets for it from tested widget blocks; a missing block is a
logged gap. The screen separates three kinds of things:

- **Map: the location space.** It shows the node you are in, the nodes
  inside it, and the **connections between them** (how it fits together:
  calls, uses, reads/writes), one layer at a time. A node with nothing
  inside says so. A **depth trail** (breadcrumb) shows how deep you are
  (lumen › Python bindings › Rust wrapper) and is how you go out, one level
  or straight to the root; the ↰ button and Backspace go up one level. Nodes carry attention signals and badges (what changed, what
  is busy, what needs you, agent activity) at three densities: minimal (dot,
  title, count), status (progress, due, counts) and pulse (the latest few
  events, people); see the node-card example from the design sessions.
  - **Minimap**: the same map, small, in a corner; centred on where you are
    and following you; drag to pan; click a node to go there; nodes show
    the minimal density.
  - **Full map**: the minimap expanded, with two tabs. Canvas: the
    silhouette, large. Map: the layer above, this layer and the layers
    below, laid out automatically (nobody moves nodes by hand); node cards
    at status density.
  - Unexplored depth shows as fog: mapped lightly until you or a widget go
    there.
  - No lens bar. "Changed" and "alive" are attention signals and badges;
    anything more specific is a widget the agent builds on request.
- **Canvas: the information space.** What is at the current layer. At the
  root, the bird's-eye view of the whole repo (what it is, how the areas fit
  together, how to build and run it). Inside an area, that area's code and
  material. **Files are not layers**: a file is an object on its layer's
  canvas and opens in place as a temporary section (the code, with
  Explainer marks). Infinite, with spread-out dotted sections, never
  stacked lists; sections keep their places, and the person can move and
  size them.
  - **Layout runs in the app** from stored intent: each section's width,
    columns, order and `after` reference, the person's moves and sizes,
    plus measured object heights. It is a pure, deterministic function (no
    randomness); the agent never gives coordinates. The backend enforces
    the countable split rule (at most 12 objects a section) at write time;
    height overflow shows as the fold ("+N · Grow to fit").
- **Panels: the action space.** Thin icon rails on the left and right
  (Miro-like); click an icon to open its widget as a compact flyout, use it,
  or watch the agent use it. Widgets fit the layer you are in (repo-level at
  the root, area-level in an area, file-level on an open file), chosen by the
  agent by the rules for that layer, plus any the person asks for. Scopes:
  universal, layer, resource-bound (a selected file), task-bound (a task
  such as working on #431). A widget whose result is information puts it on
  the canvas as a temporary section in focus, the rest faded.
- The chat is docked at the bottom centre and fades the canvas when open.
  What a thread refers to flies out as numbered wing cards; clicking one
  **peeks** it: a large card in the centre (about 520 wide) with the real
  content (a file's code with the lines the thread means highlighted, an
  issue's text, a test file's results, an explanation's full answer), with
  Show on canvas, Ask about it, Copy (lines, link or command) and Close.
  The canvas behind is at very low focus; the thread and its box dock as a
  460 px column on the other side. **What it is linked to is one strip of
  chips under the card**, each labelled by its relation with a direction
  arrow (↑ issue, ← called from, → calls, ↓ checked by); hover previews a
  chip, a click makes it the centre card, and ← goes back. (This replaces
  the related cards around the peek in the design.)
- Working on code: Conjury is the view, not the editor (for now). The agent
  codes in the person's fork, reports each change (diff + reason) and test
  run through MCP tools; files show live read-only diffs and an "agent
  editing" badge; edits outside the task need approval; the person reviews
  the full diff before commit and pushes and opens the PR themselves.
- An editable IDE view is integrated later, after the first mod is complete.
- Earlier designs put nodes, widgets and files on one canvas; that caused
  the clutter. Built-in purposes (a Contribute pack, a "where I can help"
  lens, built-in issue pins) were considered and dropped on 2026-12-07.

## 6. Attention and design direction
- **Attention**: a node's preview shows only what needs attention, by
  severity (act now, watch, needs you, changed); a healthy node is quiet.
  Attention rolls up to parents. Signals are computed cells over the node's
  records, so they follow the same reactivity and permissions.
- **Design direction (from the design chat, 2026-11-30)**: black and white,
  minimal colour (colour only for small signals); light mode first; a canvas
  of very light dots; free drag, with the dots under a dragged node darkening;
  clicking a node turns that node itself into its preview, in place: it grows
  to show what needs attention and the node's chat, while the rest of the
  space becomes mostly transparent (still visible, not removed); "Open"
  enters the node (changed 2026-12-02; the separate preview window and ghost
  are dropped). *Under revision 2026-12-07*: the preview and the frame are
  being redesigned around the three spaces (section 5a); the dot canvas,
  black-and-white look and signal colours stay.

## 7. Data model sketch (logical)
- `nodes` (id, parent_id, title, policies, canvas settings)
- `placements` (id, canvas node, target, x, y, w, h, layer, section)
- `grants` (actor, ability, scope)
- `shapes` (id, mod, version, slots, constraints, default views, rules)
- `records` (id, shape, shape_version, home_node) and their **cells**
  (address, kind, value or expression, provenance, taint, scope). Logical
  model is per cell; physical storage keeps a record's cells together per
  shape, with indexes, so queries stay fast.
- `links` (id, kind, from address, to address, provenance, taint)
- `events` (id, time, actor, scope, operations, cause, taint)
- `views` (id, composition of render atoms and bindings) and `widgets`
  (placement, view, binding)
- `rules` (id, scope, trigger pattern, condition, actions, enabled)
- `proposals` (id, scope, operations, author, status, approver)
- `sources` / `connections` (connector, node, credentials ref, mappings)
- `blocks` (id, kind, version, schema, tests), `mods` (manifest, version)
- `gaps` (request, context, mod, status)
Store: SQLite for single-user dev; the model must move to Postgres unchanged.

## 8. Flows
- **Write path**: actor, agent or connector → operations → block engine
  (shapes, constraints, links, grants, taint policy, node policy) → events, or
  a proposal → state updates → dependent computed cells and queries recompute
  → rules fire → subscribed agents wake → screens update live.
- **Read path**: widget binding/query → permission filter (to the cell) → view
  renders.
- **Agent path**: trigger → scoped context (tainted cells marked) → plan
  operations → verify → preview/proposal → events.

## 9. Security
- **Taint tracking**: cells, links and events written from outside sources are
  tainted; derived values inherit taint. Any agent operation whose inputs or
  stated justification include tainted values, and which is destructive,
  outward-facing or changes permissions, requires human confirmation.
- Untrusted content is labelled in agent context and never treated as
  instructions.
- Per-agent tool allowlists and grants; outward actions (closing issues,
  messaging people, writing to outside tools) always need confirmation.
- Expressions are pure and limited; scripts run in a sandbox with no network
  except connector blocks, time and memory limits, and only the caller's
  grants.
- Every agent action is an event with its cause: auditable and reversible.

## 10. Build sequence
Decided 2026-12-01/02: no simulation. The first slice is the **contributor
mod**: Conjury as an MCP server, Claude Code as the agent (GitHub's MCP
server, read-only), the brief → outline → build flow, a live UI, and working
on one issue with the space as context.
1. **G1, kernel**: cells, links, operations, events, placements, grants
   (hooks), nested nodes, shapes and records; one validated `apply` path; REST
   API; taint propagation; package renamed to `conjury`.
2. **G2, MCP server**: kernel operations and queries as MCP tools; `source` on
   every write (taint); the brief, questions and outline approval; node chat
   messages delivered to the connected agent; gap reporting; attention v1.
3. **G3, live UI**: the designed screens on the real API, live over SSE.
4. **G4, contributor mod and the real run**: shapes, views and attention rules
   for contributing; a real repo chosen together; a recorded run from brief to
   an opened PR.
5. Then: an in-app agent with BYOK (so node chat works without Claude Code);
   live GitHub sync; the rest of the PM mod; proposals by jurisdiction;
   expressions and rules engine; multi-user; scripts and sandbox; more mods.

## 11. Open questions
- Names (product, node, space, mod).
- Policy defaults: which agent changes apply directly vs as proposals, per mod.
- Expression language: our own small language vs a safe subset of an existing
  one.
- Relation focus depth; collapsible sections.
- Real-time transport (SSE vs WebSockets) once multi-user.
- Script sandbox technology (WASM, isolated workers, containers).
