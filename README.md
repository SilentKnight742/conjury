# Conjury

A space of nodes that an agent builds around your brief. You write what you
want to do ("my first contribution to this repo; I know Python; something
small"), point at a GitHub repo, and Claude Code, connected to Conjury over
MCP, asks at most three questions, proposes an outline, and builds only the
nodes you approve. Conjury does no thinking of its own: it stores what the
agent writes, checks every write, and computes what needs your attention.

> **Status (G3.5a, backend).** The backend is the kernel (G1), Conjury as an
> MCP server (G2) and the backend of the three spaces (G3.5a): node kinds and
> fog, connections projected per layer, node cards, canvas sections, widget
> scopes, search, and entering a node as the go-ahead to map its next layer.
> The frontend is still the G3 frame (`docs/design/archive/`); the new frame
> from `docs/design/` is G3.5a's second PR, and the screenshots and GIF below
> are from G3. This README is rewritten in G4. The plan is in `CLAUDE.md` and
> `docs/architecture.md`.

![The live build: Claude Code's approved outline filling in, a pick, attention arriving, and the in-place preview](docs/demo/g3-live-build.gif)

**The GIF and the screenshots come from a scripted run, not a real agent.**
`backend/scripts/demo_lumen.py` plays the lumen case (`docs/test-case-lumen.md`)
through Conjury's real MCP tools, offline, with every tool call and answer
written out. Screenshots of every screen and state:
[docs/screenshots/g3/](docs/screenshots/g3/); what was built without a design,
and where the build departs from it: [docs/design/archive/undesigned-g3.md](docs/design/archive/undesigned-g3.md).

## The screens

- **New space** (01-03): the brief and the repo; connecting Claude Code (an
  address and a command with a token shown once); its questions as choices;
  the outline to approve, with rows to remove and notes to add.
- **The space** (04-06): nodes appear as the agent builds them (a dot ripple,
  NEW, "writing"); dashed cards for what is approved but not built; the
  Activity window with every event (Claude Code, you, Conjury's attention).
  A card shows only what needs attention; clicking it grows that card into
  its preview in place, with the node's chat. Cards drag and snap to the dot
  grid.
- **Inside a node** (07-08): widgets from the kit (card, list, map,
  checklist, notes, table, metric) bound to queries through a field map; a
  record window with the code excerpt, every value's provenance and mark,
  links and history; plan steps you or the agent tick.
- **Asking for more, and the edges** (09-10): an outline addition in the
  root chat; delete requests you confirm; toasts for a refused write and a
  dropped agent; an empty node; the gap log and the event inspector.

Text from the agent or from GitHub is shown as text: no HTML, no markdown, no
images; links show their real URL and open without a referrer.

## Run it

Needs Node 24 with npm, Python 3.11+ with [uv](https://docs.astral.sh/uv/),
and GNU Make. No API key: Conjury does not call a model.

```bash
make dev    # backend on 127.0.0.1:8000, frontend on http://localhost:5173
```

To look around without an agent, fill a database with the scripted run and
point the backend at it:

```bash
cd backend && uv run python scripts/demo_lumen.py --db /tmp/demo.db --stages file
CONJURY_DB=/tmp/demo.db CONJURY_AGENT_PRESENCE_S=86400 make dev
```

then, in the browser's console on http://localhost:5173,
`localStorage.setItem('conjury.visitor', 'lumen-demo-visitor-000001')` and
reload. `--pace 1` makes the run slow enough to watch it build live. The
stages (`root`, `area`, `contribute`, `wrapper`, `file`, ...) are listed at the
top of the script; until the new frame lands, the G3 screens show only part
of what they hold.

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

## Connecting Claude Code

**The full runbook is [docs/run.md](docs/run.md)**: from an empty space to a
mapped repo to a change in your local clone, with the exact Claude Code
setup (Conjury MCP plus GitHub's MCP server read-only, allowed tools only).

Conjury is an MCP server at `http://127.0.0.1:8000/mcp` (streamable HTTP),
mounted on the same app as the REST API. Each connection belongs to one
space; its token is shown once and Conjury keeps only its hash. The mapping
session runs from `run/mapping/`, whose `.mcp.json` reads the token from
`${CONJURY_TOKEN}` (pasted at a hidden prompt, never saved). Remove the
connection when you are done (`DELETE /api/agents/{id}`): the token stops
working at once and the agent's grant is revoked. Over stdio:

```bash
claude mcp add conjury --env CONJURY_AGENT_TOKEN=cj_... --env CONJURY_DB=/path/to/conjury.db -- uv --directory /path/to/conjury/backend run python -m conjury.mcp_server
```

The agent's instructions are the code mod's playbook
(`backend/src/conjury/mods/code_playbook.md`), served in `get_brief`, as the
resource `conjury://playbook`, and through the prompts `/mcp__conjury__map`
and `/mcp__conjury__task <id>`.

The agent works as `agent:<connection id>`, on behalf of the person who made
the connection; every event it causes records both. Its 25 tools:

| Tool | What it does |
|---|---|
| `get_brief` | The brief, questions and answers, the outline (approved, pending), the nodes, the rules and limits |
| `ask_questions` | Up to 3 questions per outline round; answers arrive through `wait_for_user` |
| `propose_outline` | The nodes it will build, each with a one-line reason; `initial` or `addition` |
| `wait_for_user` | Long poll (up to 240 s): answers, outline decisions, chat messages, entered nodes, task, scope and delete decisions; `paused` after about 10 idle minutes |
| `list_shapes` | Shapes, node kinds, link kinds, widget and canvas views, section sizes, icons |
| `create_node` | Builds an approved outline item, or a direct child of a node the person entered; anything else is refused (`outline.approved_only`) |
| `set_node` | A node's kind, or `explored: mapped` once its next layer is built |
| `create_record`, `set_cell`, `link` | Writes inside the nodes it built (each with a `source`); connections carry a label |
| `create_section`, `add_to_canvas` | The canvas: a section by size, then objects in it; Conjury lays them out, and only the person moves them |
| `add_widget`, `remove_widget`, `show_on_canvas` | Widgets the person asked for (right rail; a fixed set of icons; scopes; overlays), and a widget's result as a temporary section |
| `query`, `recent_events` | Reads; every value carries its mark (`outside`, `agent`, `derived`, `none`) |
| `post_message` | Replies (or action lines) in a node's chat |
| `report_gap` | Logs a missing block |
| `request_delete` | Asks the person to delete something; nothing is deleted until they confirm |
| `propose_task` | A task from chat ("take #12"): the issue, the files it may change, a plan; the person approves on its card |
| `report_change`, `report_test_run` | Task sessions only: a file's diff (one Diff per file, live) and a test run, on the task's layer; files outside the scope are refused |
| `request_scope_change` | Task sessions: asks before editing a file outside the task |
| `report_handoff` | Task sessions: `git diff --stat`; Conjury flags files outside the scope; the person pushes and opens the PR |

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
                     # attention, limits, the tool sweep; G3.5: node kinds,
                     # sections, layer projection, cards, rails, search,
                     # layout, the entered-node gate, the scripted run
make test-frontend   # Vitest: the client, the stream, safe text, the header pill,
                     # geometry, event summaries, the theme, and the screens
                     # (questions, outline, preview, chat, plan, deletes)
```

Screenshots and the live-build GIF (not part of CI; Playwright with a
system Chromium; the backend must serve the scripted run's database and the
dev server must be running). The commands are at the top of
`frontend/scripts/screenshots.mjs` and `frontend/scripts/record-demo.mjs`;
`frames-to-gif.py` (Pillow) turns the recorded frames into the GIF.

## Layout

```
frontend/src/
  api/        HTTP client, the event stream (fetch + SSE parser), types
  live/       LiveSpace (stream -> fresh queries, highlights, Activity), the header pill
  canvas/     Board (cards, preview in place, drag and snap), the dot canvas,
              Activity, the record window, overlays (root chat, deletes, toasts)
  widgets/    the kit's views behind the widget frame, through the field map
  chat/       a node's chat
  screens/    home, new space, setup (brief, connect, questions, outline),
              space, node, developer screens
  shell/      header, floating windows
  ui/         safe text, glyphs, chips, marks
  theme.css   a copy of docs/design/theme.css (a test keeps them equal)
backend/src/conjury/
  kernel/     model.py (cell kinds, shapes, link kinds), ops.py (operations),
              store.py (schema, apply(), taint, reads, replay), query.py
  agent/      connections (tokens, presence, limits), shapes (the
              conversation records), desk.py (questions, outline gate,
              messages, gaps, delete requests)
  attention.py  attention v1: rules over cells, rolled up
  mcp_server.py the MCP tools (HTTP at /mcp, or stdio)
  views.py    read models for the G3 UI: canvas, status, record history, the stream
  layers.py   read models for the three spaces: a layer of the map, its canvas,
              the widget rails, search
  layout.py   where the agent's sections and canvas objects go (it never gives
              coordinates)
  mods/       code.py: the code mod's node kinds, shapes, link kinds, rules and
              default widgets
backend/scripts/demo_lumen.py   the scripted lumen run (not an agent)
  api.py      REST API, Origin and token gates, /mcp mount
  llm/        model providers (kept for later milestones; unused so far)
```

## Next

G4: the contributor mod's agent instructions, `docs/run.md`, a dry run with a
real agent on a small public repo, then the real run. See `CLAUDE.md`.

## Current limits

- No agent comes with Conjury: chat works only while Claude Code is
  connected. The screenshots and GIF come from a scripted run.
- Single user, local only (127.0.0.1); no sharing yet.
- Conjury's attention rows in Activity are made in the browser and do not
  survive a reload; attention itself is always computed on read.
- No undo of an approved outline yet; no "running" plan step state.

## License

To be decided.
