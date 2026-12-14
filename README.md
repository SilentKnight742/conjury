# Conjury

**A visual map of your code**

![A real run on pallets/itsdangerous](docs/media/conjury-run.gif)

## How it works

```mermaid
flowchart LR
  you([You]) -- brief, approvals, questions --> app[Conjury]
  cc[Claude Code] -- MCP --> app
  app -- your answers --> cc
  cc -- read-only --> gh[GitHub]
```

Claude Code reads the repo, asks what to cover, and proposes an outline. Nothing is built
until you approve it. Then it builds the map live, and answers your questions by pointing
at the cards they rely on.

Conjury itself calls no AI model: it stores what the agent writes, checks every write
against your approval, and draws the map.

## Status

Work in progress. Mapping and chat work on real repos; working on code is experimental.

## Run it

Needs Node 24, Python 3.11+ with uv, Docker, Claude Code, and a read-only GitHub token.

```bash
make dev   # app on http://localhost:5173
```

Create a space in the app, copy its token, then follow [docs/run.md](docs/run.md) to connect Claude Code.

Recorded runs with full exports: [docs/runs/](docs/runs/).
