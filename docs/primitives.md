# The primitives layer (Dec 17 spec, first build)

Backend only, in `backend/src/conjury/prims/`. The canvas, panels and Monaco
editor that use it are not built yet. The map and its old MCP tools at `/mcp`
work as before.

## What is there

- **Blocks.** The kernel's cell, link, expression, operation, event, placement
  and render atom, plus grant levels, actions (runs are action records),
  viewers, environments and sources. `expr.py` is the expression language
  (a safe subset: no names with underscores, no calls but a short list).
- **Sources.** Every write carries its actor: the person (`user:N`), each
  agent connection (`agent:N`), an outside service (`service:N`) or Conjury
  itself (`system:*`, always on behalf of a person). Services' values are
  marked outside data.
- **Grant levels.** `allowed`, `confirm`, `denied` per source, ability and
  scope; the most specific rule wins. `confirm` turns an agent's request into
  a pending proposal the person accepts or declines. Only the person sets
  levels.
- **Actions and runs.** Built-ins (`parse_code`, `run_tests`, `explain`,
  `git_diff`, `chat`) and commands from the person's environments (argv,
  never a shell). Each run is a record with status, output, result and its
  declared undo: `read_only`, `none` (needs the person's yes) or
  `inverse:<action>`.
- **Environments and secrets.** Variables and commands per environment.
  Secret values are write-only: stored apart from the event log, handed to
  the process, scrubbed from its output.
- **Storage.** Code on disk (a workspace folder, confined to it); a code
  index of anchors (`path::Qual.name`); understanding cached by content hash
  and marked stale when the code or what it calls changes; views as cheap,
  versioned data.
- **Saving.** The person's typing autosaves after a short pause (a setting
  per workspace). Agent edits are proposed until kept, or kept at once where
  a `keep_edit` grant allows it and the person is not editing the same
  function. Every change has buffer history and can be undone.
- **Viewers.** The contract (subject, layers, reports, actions, sizes) and
  five starters: editor, log, test runner, diff, diagram.
- **Widgets.** Data bundles: a row, a full view, viewers to place, rules
  (`manual`, `report:*`, `run_end:*`, `timer:*`), shapes and the grants they
  ask for. Agents' widgets are always proposals. Built-ins: tests, deploy,
  explain.
- **Undo** through the event log for the common operations.

## The 9 tools, at `/mcp/prims`

`get_context`, `query`, `read_code`, `describe`, `apply`, `propose_edit`,
`run_action`, `read_run`, `save_widget`. Same token gate as `/mcp`. No tool
reaches grants, secrets, environments, installs or buffer writes.

## The person's routes, under `/api/prims/{space}`

Workspace and index, files, anchors and code, buffers (open, edit, save,
reload, history, undo), edits (keep or decline), proposals, grant levels,
environments and secrets, actions and runs (call, output, cancel, undo),
viewers (place, move, state, report), focus, widgets (rows, install, fire,
remove), chat, undo of an event.

## The in-app chat

Each message starts a `chat` run: the server runs `claude -p` with only the
Conjury tools (`--tools ""`, `--allowedTools mcp__conjury`,
`--strict-mcp-config`). The MCP config goes in a 0600 temp file with a token
that works for that run only. The reply is posted as a message from the
space's "Conjury chat" connection. Only the person can start it.

Settings: `CONJURY_CLAUDE_BIN` (default `claude`), `CONJURY_WORKSPACES_ROOT`
(optional: workspaces must sit inside it), `CONJURY_ACTION_TIMEOUT_S`
(default 600).

## Choices made where the spec left room

1. The 9 tools live at a new `/mcp/prims`; the old `/mcp` tools are kept
   so the map keeps working.
2. Primitive changes are kernel operations through a new
   `Store.register_op`, so they share the event log and replay.
3. Not in the event log on purpose: secret values, run output, the code
   index, the buffer text cache and viewers' own state.
4. A third undo kind, `read_only`, for runs that change nothing.
5. Secrets sit in plain text in the local SQLite file. A cloud move needs a
   key store.
6. Grant scopes are `*`, a node, or a path prefix (`path:src/`).
7. Without Claude Code installed, `explain` falls back to a structural
   outline instead of failing.
8. Callers and callees are matched by name, so they are approximate; the
   JavaScript parser is a scanner, not a full parser.
9. An agent's `apply` value with no `source` is stamped `self`.
10. Agents may run read-only actions such as `explain`, which can spend
    Claude tokens; set `run:explain` to `confirm` to stop that.
