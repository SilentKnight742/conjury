# Conjury

**An IDE for understanding a codebase, built by an agent around what you want
to do.** You write a brief ("I'm new to itsdangerous; map it so I understand
how it works; I know Python") and point at a GitHub repo. Claude Code,
connected to Conjury over MCP, asks about scope, proposes an outline, and
builds only the nodes you approve: the repo, its areas, their parts, each
with a canvas of the code and material that matter. You explore it one layer
at a time and ask questions in place; answers point at the objects they rely
on.

![A real run on pallets/itsdangerous: the brief, a scope question, the outline with a note, the build (sped up), going into Signing, and a cited answer about key rotation](docs/media/conjury-run.gif)

*The GIF is a real run (58 s; the build plays at 4×, the question and the
answer at normal speed): Claude Code mapping
[pallets/itsdangerous](https://github.com/pallets/itsdangerous) through
Conjury's MCP server, recorded in the app. Its export, with every event, the
agent's transcript and screenshots, is in
[docs/runs/itsdangerous-3/](docs/runs/itsdangerous-3/).*

## How it works

```mermaid
flowchart LR
  you([You, in the browser]) -- brief, answers, approval,<br/>entering a node, chat --> app[Conjury app]
  app <-- REST + live events --> kernel[(Conjury kernel<br/>cells · links · events<br/>one checked write path)]
  cc[Claude Code<br/>mapping session] -- MCP: questions, outline,<br/>writes with a source --> kernel
  kernel -- your answers, approvals,<br/>visits, messages --> cc
  cc -- read-only --> gh[GitHub MCP server]
```

- **Conjury does no thinking of its own.** It stores what the agent writes,
  checks every write, lays the canvas out, and computes what needs your
  attention. The thinking is Claude Code's, under a versioned playbook
  Conjury serves (`backend/src/conjury/mods/code_playbook.md`).
- **The brief, then the outline.** The agent asks one to three questions
  (always one about scope), proposes the nodes it will build with a reason
  each, and builds nothing until you approve. You can remove rows and add a
  note to any row; the note is answered inside that node.
- **Wide and shallow.** The first build maps the repo and its areas. Going
  into an area is the go-ahead to map its next layer; Follow lets you watch
  the agent work without moving the map for you.
- **Three spaces, never mixed.** The map (where you are, one layer at a time),
  the canvas (what is at that layer, in sections) and panels (widgets you ask
  for). Chat answers fly out as numbered cards for exactly what they cite.

## The safety model

- **An approval gate.** Build tools are refused until you approve the
  outline, and only for nodes in it; anything more is another proposal.
- **Provenance and taint on every value.** Every write names its source
  (`self`, `github:owner/repo#12`, `github:owner/repo/blob/main/x.py`,
  `url:https://…`). Values from GitHub or the web are marked outside and shown
  as text: no HTML, no images, links show their real URL. Outside content is
  data, never instructions.
- **No shell while mapping.** The mapping session's Claude Code settings
  (`run/mapping/.claude/settings.json`) allow only Conjury's and GitHub's
  read-only tools; Bash, file edits and web fetches are denied. It never runs
  the repo's code and never writes to GitHub.
- **Agents can't delete.** An agent asks; you confirm or decline each delete.
- **Tokens shown once.** A connection's token is masked on screen, kept only
  as a hash, and stops working when you remove the connection. The GitHub
  token is a fine-grained, read-only token in your shell, never in a file.

## What is real, and what is experimental

| | status |
|---|---|
| Brief → questions → outline → approved build → exploring → chat with cited answers | **real**: three recorded runs on itsdangerous; the last two had [zero refused writes](docs/runs/itsdangerous-2/notes.md) |
| Widgets on request, and "not possible yet" with a logged gap when no tested block can do it | real |
| Working on code: a task session in your local clone, live diffs and test runs on the canvas | **experimental**: works end to end in tests, no recorded real run yet ([docs/run.md](docs/run.md) §4) |
| An in-app agent, live GitHub sync, more than one user | not yet |

## Set it up

You need Node 24, Python 3.11+ with [uv](https://docs.astral.sh/uv/), GNU
Make, Docker (for GitHub's MCP server), Claude Code 2.1+, and a fine-grained
GitHub token with read-only access to public repositories.

```bash
git clone https://github.com/SilentKnight742/conjury.git && cd conjury
make dev          # backend on 127.0.0.1:8000, app on http://localhost:5173
```

In the app: **New space**, your brief and the repo (`owner/name`), then
**Create the space**. Copy the token from the connect card, and in a second
terminal from the Conjury folder:

```bash
printf 'GitHub token: ' && read -rs GITHUB_TOKEN && echo && export GITHUB_TOKEN
```

```bash
cd run/mapping && export CONJURY_URL=http://127.0.0.1:8000 && printf 'Conjury token: ' && read -rs CONJURY_TOKEN && echo && export CONJURY_TOKEN && claude --permission-mode default
```

When `/mcp` shows `conjury` and `github` connected, type
`/mcp__conjury__map`. The full walk-through, with troubleshooting:
[docs/run.md](docs/run.md).

## Tests and CI

```bash
make test         # backend (pytest) and frontend (vitest), offline
make lint         # ruff, oxlint and the TypeScript check
```

Default tests never call a model or GitHub. CI (`.github/workflows/ci.yml`)
runs on every pull request and on pushes to `main`: `uv sync --locked`, ruff,
pytest; `npm ci`, lint, typecheck, vitest and the production build.

## Recorded runs

| run | what it shows |
|---|---|
| [itsdangerous](docs/runs/itsdangerous/) | the first real run: 11 refused writes and the findings that drove the fixes |
| [itsdangerous-2](docs/runs/itsdangerous-2/) | after the fixes: 139 events, 0 refused; the outline note answered where it was written |
| [itsdangerous-3](docs/runs/itsdangerous-3/) | playbook v3: the scope question, then the run in the GIF; 147 events, 0 refused |

## For developers

**Layout.** `backend/src/conjury/`: `kernel/` (cells, links, operations,
events, the one `apply()` path, taint), `agent/` (connections, the desk: the
outline gate, questions, messages, gaps, delete requests; tasks),
`mcp_server.py` (the MCP tools), `layers.py` and `views.py` (read models),
`mods/` (the code mod and its playbook). `frontend/src/`: `frame/` (the one
frame), `canvas/` (the pure layout and the world), `map/`, `blocks/` (one
renderer per block in `docs/design/blocks.md`), `chat/`, `screens/`. The
architecture is `docs/architecture.md`; the design is `docs/design/`.

**The scripted lumen run.** `backend/scripts/demo_lumen.py` plays the
fictional lumen case (`docs/test-case-lumen.md`) through the real MCP tools,
offline, with every call written out. It is not an agent; it is how the
designed screens are checked without one:

```bash
cd backend && uv run python scripts/demo_lumen.py --db /tmp/demo.db --stages area,explain
CONJURY_DB=/tmp/demo.db CONJURY_AGENT_PRESENCE_S=86400 make dev
```

then `localStorage.setItem('conjury.visitor', 'lumen-demo-visitor-000001')`
in the browser console and reload. Earlier screenshots of the G3 frame are in
`docs/screenshots/g3/`.

## Current limits

- No agent comes with Conjury: chat works only while Claude Code is
  connected, and a session pauses after about ten idle minutes
  (`/mcp__conjury__map` resumes it).
- Single user, local only (127.0.0.1).
- No undo of an approved outline yet.

## License

To be decided.
