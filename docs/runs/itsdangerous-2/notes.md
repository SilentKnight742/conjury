# itsdangerous run 2: notes

The second real run (2026-12-13), after the demo-readiness pass on
`feat/g4-real-agent`. Same repo (`pallets/itsdangerous`) and the same brief
as run 1, on a new, empty database. Apoorv ran Claude Code (mapping session,
`run/mapping`, Conjury MCP + GitHub MCP read-only); Claude drove the app in a
recorded browser and gave the person's answers and approvals as Apoorv
directed. It is the evidence that a clean run has **no refused writes**.

## What is in this folder

| file | what |
|---|---|
| `summary.md` | brief, the connection's counters, events by actor and operation, node tree, timeline |
| `outline.md` | the outline with each item's decision and note (no questions were asked) |
| `refused.md` | refused writes: none |
| `gaps.md` | the gap log (empty) |
| `thread.md` | the chat thread |
| `events.jsonl` | every event (139) as stored |
| `mapping-session.jsonl` | the mapping session's Claude Code transcript (checked for tokens: none) |
| `mapping-tool-calls.md` | every tool call in that transcript (159; 142 to Conjury), with errors: none |
| `server-log.md` | the API server's status counts and every non-success line |
| `screenshots/` | the run as it happened: brief, connect, outline, build, the area, the answer |
| `video/` | the full recording (git-ignored; kept locally as a backup) |

`summary.md`, `outline.md`, `refused.md`, `gaps.md`, `thread.md` and
`events.jsonl` come from:

    uv run python scripts/export_run.py --db run-itsdangerous-2.db --space 1 --out ../docs/runs/itsdangerous-2

## The run in numbers

- 17 minutes of events, from the space's creation to the answer in Signing
  core; about 11 minutes from connecting to the built space.
- 139 events: 134 by the agent, 5 by the person. **0 refused.**
- 159 tool calls in Claude Code, 142 to Conjury; none returned an error.
- Built: the root (`code.repo`) and 7 areas; Signing core mapped one level
  deeper (3 parts) after the person entered it. 51 records after the build.

## What the fixes changed (against run 1)

| run 1 | run 2 |
|---|---|
| 11 refused writes (root kind, `as_of` dates); the night run 6 more (`source` with `@sha`) | 0 |
| repo stored as `https://pallets/itsdangerous` | `https://github.com/pallets/itsdangerous` (typed as `pallets/itsdangerous`) |
| the outline note answered under Tests › Signer test family | answered inside Timed signing, the row it was written on: "How max_age is checked" (4 steps) and "The check, and what SignatureExpired tells you" |
| Follow made the map descend on its own | Follow on for the whole build; no node was entered but the one the person entered |
| footers read "self" | footers name their maker ("Explainer · timed.py") |
| wing cards for the whole thread | the key rotation answer cites 2 objects (an explanation and the `sign`/`unsign` code); only those fly out |

## Findings

1. **No questions.** The agent read the repo and went straight to the
   outline. `get_brief` did not return a `resume` block on its first call
   (it was `null`), so the space did not look resumed; the playbook let it
   skip questions. Without one about scope, the outline pulled in Docs and
   Build and CI. Fixed in the playbook (v3): always ask at least one
   question about scope or depth unless the brief states it.
2. **Root canvas in one column.** At Whole canvas every section of the root
   sat in one vertical column, where the design spreads them.
3. **The Map section clipped its last card** (URL-safe serializers ran off
   its right edge).
4. **Section counts disagreed**: the header said "5 sections", the landing
   card listed 6 (the header leaves the Map out).
