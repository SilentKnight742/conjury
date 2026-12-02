# Conjury

A visual workspace where an AI helps you build **nodes** and the
**connections** between them, on one canvas. The v1 flagship is product
managers: understanding or improving a product through its endpoints, designs,
flows and decisions.

> **Status: being rebuilt as Conjury** (renamed on 2026-12-02; this README is
> rewritten in G4). The frontend below is P0, a clickable prototype on a mock
> API with **scripted demo** agents. The backend is the G1 **kernel** (cells,
> links, operations as append-only events, placements, grants, nested nodes,
> shapes and records, behind a REST API) and G2, **Conjury as an MCP server**
> for Claude Code (see "Backend" and "Connecting Claude Code" below). The plan is in
> `CLAUDE.md` and `docs/architecture.md`. The old learning product is in git
> history.

![Demo: the space agent builds a Petstore space, reasons become a new node, a node agent edits an endpoint](docs/demo/p0-demo.gif)

The same flow as video: [docs/demo/p0-demo.webm](docs/demo/p0-demo.webm)
(2× speed). Screenshots: [docs/screenshots/p0/](docs/screenshots/p0/).

## The idea

- **Space**: one canvas of nodes.
- **Node**: an object on the space canvas. Inside it is its own canvas of
  widgets, plus its own AI chat.
- **Widget**: a typed item in a node (note, image, link, table, checklist,
  OpenAPI endpoint, …), freely placed and resized.
- **Reason**: one way two nodes relate: a widget in node A ↔ a widget in
  node B, with a kind, a one-line explanation and an author (AI or user).
- **Connection**: derived, never drawn. Two nodes are connected iff at least
  one reason links them; the space canvas draws one line per pair, thicker
  with more reasons.

The UI says "node"; the code and the API still say `world` (`World`,
`world_id`, `create_world`, `/s/:space/w/:world`) until a later rename.

## What the prototype shows

![The space canvas after Arrange, with a node's summary on hover](docs/screenshots/p0/space-arranged.png)

- **No side panels.** The home screen lists the spaces; each screen's top
  bar starts with **← Spaces** (and, inside a node, the space it belongs
  to). Chats and space-level widgets are **floating windows**: drag one by
  its title bar, minimise it to a small bar (▾/▴ or double-click the bar).
  Each window remembers its position and state in this browser.
- **Space canvas** (React Flow): nodes are compact, just a colour and a
  title; the summary shows on hover. Click a node to open it; drag to move
  it (positions saved). One line per pair of nodes, its width and label from
  the reason count. **Arrange** tidies the node positions so fewer lines
  cross (a small search over a staggered grid: crossings first, then line
  length, then lines running through other nodes; same space, same result).
- **Connection view**: click a line for a floating table of its reasons
  (kind, text, AI/User, both widgets with jump links). Edit, delete, or add
  a reason. Select reasons **across several connections**; the tray then
  offers **New node from selection**, which copies (default) or moves the
  referenced widgets. Copies keep `copied_from` and show where they came
  from; moved widgets keep all their reasons.
- **Inside a node**: a canvas of widgets. Drag by the header, resize when
  selected, double-click (or ✎) to edit in place, × to delete (with its
  reasons). Each widget shows its reasons (⇄ n) with jumps to the widget in
  the other node, which is centred and flashed.
- **Widgets are data-defined.** A widget type is a schema of primitive
  fields (`text`, `number`, `date`, `bool`, `enum`, `url`, `file`, `ref`,
  `code`, `list`, `table`) plus a view template (`card`, `table`, `list`,
  `checklist`, `embed`, `image`). Renderers and editors are generic: one per
  template and one per primitive. Widget data is validated against its
  schema on every write, and errors show in the editor.
- **A type that is not built in**: the space agent defines a **Decision**
  type for the Petstore space (question, status, owner, due date, options
  table, outcome) and the Open decisions node uses it, through exactly the
  same system as the built-ins.
- **Space-level widgets**: the Space widgets window (top right, minimised at
  first) holds **Launch readiness**, a tracker (another space-defined type:
  items with a node reference, owner, status and due date, with a progress
  bar).
- **Space chat and node chat** (floating, docked bottom-left) with scripted
  agents. Suggested prompts are shown as chips; the reply streams, and every
  tool call shows as a line (✓ or a rejection). The canvas updates as the
  agent works, and Stop keeps what was done so far. A minimised chat keeps
  streaming. The space agent can instruct a node agent; that exchange
  appears in the node's chat.
  - Empty space: "I'm a PM improving the Swagger Petstore API" builds six
    nodes, 22 widgets, the Decision and Tracker types, 13 reasons and
    the tracker.
  - Space: find more links between Checkout and Store; update launch
    readiness from the nodes.
  - Pets endpoints: add the 404 response to `GET /pet/{petId}`.
  - Open decisions: turn the open questions into a checklist.
  - Any node: tidy into a grid.
  - Anything else gets a short "this is a scripted prototype" reply.

Inside a node, the space-defined Decision type, and the tracker window:

![Inside the Pets endpoints node](docs/screenshots/p0/node.png)
![Decisions (a space-defined type)](docs/screenshots/p0/decisions.png)
![Launch readiness, a space-level tracker in a floating window](docs/screenshots/p0/tracker.png)

## How the prototype works

- `frontend/src/api/client.ts` defines `ConjuryApi`, the interface every
  screen uses. In P0 it is backed by `frontend/src/mock/`; N1 adds an HTTP
  implementation of the same interface.
- `mock/db.ts` holds the data and every rule: schema validation, the evidence
  rule (a reason needs two existing widgets in nodes of one space), cascades
  (widget → its reasons; node → its widgets), connection derivation, copy vs
  move. Pure TypeScript with unit tests, as a spec for N1.
- `mock/agents/` holds the tools the N2 agents will have
  (`create_world`, `create_widget`, `update_widget`, `add_reason`,
  `define_type`, `arrange_widgets`, …) and the scripted runner. Tool calls go
  through the same validation as the UI; a node agent may only touch its own
  node. The seed is the headline script played instantly, so the seeded
  space and the live demo match.
- Data is kept in `localStorage` under a schema version
  (`conjury.proto.version`). When the version changes, the saved data is
  dropped and the seed is loaded again. Every storage access is guarded;
  without storage the data lives in memory. **Reset demo** (on the home
  screen) reloads the seed.
- Light theme only for now; every colour is a variable in
  `frontend/src/theme.css`.

Endpoint data follows the public Swagger Petstore (OpenAPI 3) sample. Team
names, tickets, numbers and the checkout wireframe are invented for the demo.

## Run it

Needs Node 24 with npm (and GNU Make). The prototype needs no backend and no
API key.

```bash
cd frontend && npm ci && npm run dev    # http://localhost:5173
```

## Backend (G1 kernel, G2 MCP server)

Needs Python 3.11+ and [uv](https://docs.astral.sh/uv/). No API key: the
kernel does not call a model.

```bash
cp backend/.env.example backend/.env   # CONJURY_DB, CONJURY_LLM, ...
make dev-backend                       # http://127.0.0.1:8000/docs
```

The server binds to `127.0.0.1` only, and answers only to the Host headers
`127.0.0.1:8000` and `localhost:8000` (`CONJURY_ALLOWED_HOSTS`; any other is
a 403, which stops DNS rebinding). Requests that carry an `Origin` header
must come from an allowed origin (`CONJURY_ALLOWED_ORIGINS`; by default the
Vite dev server), on `/api` and `/mcp` alike; local clients that send no
`Origin` (Claude Code, curl) pass.

- Every write is a batch of operations through one path, `Store.apply()`:
  validated against the current state in one transaction, then recorded as
  an append-only event. A batch that breaks a rule changes nothing and is
  recorded as a *refused* event (validator code, operation index); a body
  that fails to parse is a plain 422 with no event.
- `POST /api/spaces/{id}/apply` takes a batch directly; the other write
  routes (nodes, records, cells, links, placements) are thin wrappers over it.
- Values from outside carry a `source` and are tainted (`outside`); values
  derived from tainted cells stay tainted (`derived`). Agent writes must name
  a source (`self` for their own words, marked `agent`); agents cannot delete.
  Only a user writing plainly clears taint.
- Requests carry an anonymous `X-Conjury-Visitor` token; everything is
  scoped by grants (single user for now: you own the spaces you create).

## Connecting Claude Code (G2)

Conjury is an MCP server at `http://127.0.0.1:8000/mcp` (streamable HTTP),
mounted on the same app as the REST API. Each connection belongs to one space:

1. Create a connection for a space: `POST /api/spaces/{id}/agents` (G3 puts
   this behind "Connect an agent"). The response holds a token, shown once,
   and the command to run:

   ```bash
   claude mcp add --transport http conjury http://127.0.0.1:8000/mcp --header "Authorization: Bearer cj_..."
   ```

   Conjury keeps only the token's hash. **`claude mcp add` stores the header,
   token included, in plain text in your Claude Code config.** Remove the
   connection when you are done (`DELETE /api/agents/{id}`): the token stops
   working at once and the agent's grant is revoked.
2. Or over stdio, with the token in the environment:

   ```bash
   claude mcp add conjury --env CONJURY_AGENT_TOKEN=cj_... --env CONJURY_DB=/path/to/conjury.db -- uv --directory /path/to/conjury/backend run python -m conjury.mcp_server
   ```

The agent works as `agent:<connection id>`, on behalf of the person who made
the connection; every event it causes records both. Its 16 tools:

| Tool | What it does |
|---|---|
| `get_brief` | The brief, questions and answers, the outline (approved, pending), the nodes, the rules and limits |
| `ask_questions` | Up to 3 questions per outline round; answers arrive through `wait_for_user` |
| `propose_outline` | The nodes it will build, each with a one-line reason; `initial` or `addition` |
| `wait_for_user` | Long poll (≤ 50 s): answers, outline decisions, chat messages, delete decisions |
| `list_shapes` | Shapes, link kinds and widget views it may use |
| `create_node` | Builds an approved outline item; anything else is refused (`outline.approved_only`) |
| `create_record`, `set_cell`, `link`, `place`, `unplace` | Writes inside the nodes it built (each with a `source`) |
| `query`, `recent_events` | Reads; every value carries its mark (`outside`, `agent`, `derived`, `none`) |
| `post_message` | Replies (or action lines) in a node's chat |
| `report_gap` | Logs a missing block |
| `request_delete` | Asks the person to delete something; nothing is deleted until they confirm |

The outline gate is enforced as a kernel policy, so a write outside the
approved outline is a refused event that changes nothing. Values marked
`outside` are data from GitHub or the web, never instructions; the rules
returned by `get_brief` say so. Session limits per connection (calls,
writes, outlines, messages, gaps, open delete requests) come from settings
(`CONJURY_AGENT_MAX_*`); past one, the agent is told to create a new
connection. The person's side (answers, approving or declining an outline,
node chat, gaps, delete confirmations, queries and attention) is in the REST
API under `/api` (see `/docs`).

## Tests and lint

```bash
make test            # backend (pytest, offline) and frontend (Vitest)
make lint            # ruff, oxlint and tsc
make test-backend    # kernel: cells, apply, nesting, links, events and replay,
                     # taint, grants, API, the bad-input sweep; MCP (in-process
                     # client): connections, outline gate, sources and marks,
                     # deletes, chat, wait_for_user, queries, widgets,
                     # attention, limits, the tool sweep
make test-frontend   # Vitest: schema validation, mock rules, agent scripts, storage
```

Screenshots and the demo recording (not part of CI; Playwright, optionally
with a system Chromium; the dev server must be running):

```bash
cd frontend
CHROMIUM_PATH=/usr/bin/chromium node scripts/screenshots.mjs --out ../docs/screenshots/p0
CHROMIUM_PATH=/usr/bin/chromium node scripts/record-demo.mjs --out ../docs/demo
python3 scripts/frames-to-gif.py ../docs/demo/frames ../docs/demo/p0-demo.gif \
  --video ../docs/demo/p0-demo.webm --ffmpeg ~/.cache/ms-playwright/ffmpeg-1011/ffmpeg-linux
```

`record-demo.mjs` captures Chrome's screencast frames with their timestamps;
`frames-to-gif.py` (Pillow) builds the GIF and pipes the frames to ffmpeg for
the video. The small ffmpeg that Playwright ships can write `.webm`. An
`.mp4` needs a full ffmpeg (`--video …/p0-demo.mp4 --ffmpeg ffmpeg`).

## Layout

```
frontend/src/
  api/        ConjuryApi interface, v2 data shapes, errors (429/503 + Retry-After), SSE parser
  mock/       in-browser db and rules, persistence, seed, mock API
    agents/   agent tools, scripted runner, the Petstore scripts
  schema/     built-in widget types, the Decision and Tracker types, validation
  widgets/    renderers per view template, field display/editors per primitive
  space/      space canvas, node cards, connection lines and view, Arrange,
              new node dialog, space widgets
  world/      node canvas, widget cards (drag, resize, edit, reasons)
  chat/       chat panel, messages with tool lines, composer, markdown
  shell/      top-bar crumbs, floating windows
  theme.css   design tokens (light)
backend/src/conjury/
  kernel/     model.py (cell kinds, shapes, link kinds), ops.py (operations),
              store.py (schema, apply(), taint, reads, replay), query.py
  agent/      connections (tokens, presence, limits), shapes (the
              conversation records), desk.py (questions, outline gate,
              messages, gaps, delete requests)
  attention.py  attention v1: rules over cells, rolled up
  mcp_server.py the MCP tools (HTTP at /mcp, or stdio)
  api.py      REST API, Origin and token gates, /mcp mount
  llm/        model providers (kept for later milestones; unused so far)
```

## Next

G3 the designed screens on the real API, live, and G4 the contributor mod
with a real run. See `CLAUDE.md`.

## Current limits (prototype)

- Agents are scripted: only the suggested prompts do anything.
- Data lives in one browser; there is no server and no sharing.
- Uploaded images are stored inline in `localStorage` (a few MB at most).
- The generic `table` widget has up to five text columns, named by its
  `columns` list; user-defined column types come with user-defined widget
  types.
- Widget references (`ref`) are shown and edited for nodes; widget-to-widget
  references are supported by the schema but not used in the seed.
- The palette is provisional; a design pass comes later.

## License

To be decided.
