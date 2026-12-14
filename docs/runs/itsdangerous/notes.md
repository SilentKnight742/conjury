# itsdangerous run: notes

The first real run of G4 (2026-12-12). Apoorv ran it by hand from
`docs/run.md` on `feat/g4-real-agent`. The repo was `pallets/itsdangerous`,
mapped by Claude Code 2.1.238 over Conjury's MCP server, with the GitHub
MCP server running read-only. Only the mapping session was run; no task
session.

## What is in this folder

| file | what |
|---|---|
| `summary.md` | the brief, the agent connection's counters, events by actor and operation, the node tree, the event timeline |
| `outline.md` | the two questions and answers, the outline with each item's decision and note |
| `refused.md` | the 11 refused writes, with the operations sent |
| `gaps.md` | the gap log (empty: `report_gap` was never called) |
| `thread.md` | the chat thread |
| `events.jsonl` | every event (129) as stored |
| `server-log.md` | the API server output that was kept |
| `mapping-session.jsonl` | the mapping session's Claude Code transcript |
| `mapping-tool-calls.md` | every tool call in that transcript, with timings, errors and refusals |
| `screenshots/` | the built space: root, each area, a mapped part, a widget, the chat |

`summary.md`, `outline.md`, `refused.md`, `gaps.md`, `thread.md` and
`events.jsonl` come from `backend/scripts/export_run.py`, run against the
run database:

    uv run python scripts/export_run.py --db <run db> --space 1 --out ../docs/runs/itsdangerous

The screenshots were taken from a copy of the run database, with the app at
1440×900 and 2× pixel density. That copy changed only the visitor token
of the space's owner, so the screenshot browser could open the space.

## The run in numbers

- About 48 minutes from the space's creation to the last event; 37 minutes
  of agent time, from the first tool call to the last pause.
- 155 tool calls in Claude Code; 127 reached Conjury.
- 104 applied agent events and 11 refused; the person made 14 events.
- Built: the root (code.repo), 4 areas and 8 parts (1 part fully mapped);
  12 sections; 13 profiles, 11 steps, 10 code references, 3 guides, a
  snippet, a list and an explanation.
- The agent replied in the chat 6 times. It reported no gaps.

## Findings

1. **Approve failed with "Input should be a valid integer".** The outline
   had one item removed (Timed) and a note on another item. Notes are sent
   keyed by item id; JSON object keys are always strings, and the route
   typed them as a strict int, so every approval with a note got a 422
   (five in `server-log.md`). The removal alone was fine. No test approved
   over HTTP with a note. **Fixed** in 9bc6494, with
   `backend/tests/test_outline_http.py`.
   - Check: the stored note ("Show the HMAC sign-and-verify flow step by
     step.") is on **Signer**, not Serializer. The agent built Signer's
     "Sign → verify flow" section from it. Either the note was typed on
     Signer, or the outline screen attached it to the wrong item. Worth
     checking that the note field belongs to the row it sits in.

2. **The repo field was stored as `https://pallets/itsdangerous`.** The
   brief's repo was entered as `pallets/itsdangerous` and saved with
   `https://` in front and no host. It shows as a link in the depth trail
   (screenshot `01-root.png`). `owner/name` should become
   `https://github.com/owner/name`, or be stored as `owner/name`.

3. **The idle clock counts time spent waiting for the person.** The session
   paused at +12:38 while the outline was waiting for approval (the
   approval was failing, finding 1). It paused again at +36:48 while
   Apoorv was exploring the built space. The idle rule should not run while
   something is waiting on the person (an open outline, unanswered
   questions, a task or scope decision), or it should run on a longer
   clock then.

4. **The startup prompt fails before the MCP servers connect.**
   `claude /mcp__conjury__map` printed `Unknown command:
   /mcp__conjury__map`, because the prompt is looked up before the MCP
   servers have connected. Typing it again a minute later worked. run.md
   should start `claude` with no prompt, wait for the servers (`/mcp`), and
   then type `/mcp__conjury__map`. An alternative is a plain-text first
   prompt that tells it to call `get_brief`.

5. **zsh needs a different `read`.** run.md uses `read -rsp 'Prompt: ' VAR`,
   which is bash syntax; in zsh `-p` reads from a coprocess. zsh needs
   `read -rs "?Prompt: " VAR`. run.md should give both forms, or run the
   lines through `bash -c`.

6. **Claude Code's own error around `wait_for_user`.** Claude Code runs a
   long MCP call as a background task. The `wait_for_user` calls asked for
   240 s, but each came back after 120 s as a background task, and the
   agent picked up the result with `TaskOutput`. At +4:39 the agent called
   `ScheduleWakeup` without a `prompt` and got Claude Code's error
   `` `prompt` is required when `stop` is not true ``. No items were lost:
   the loop went on and the decisions arrived after resuming. The playbook
   should say what to do with a backgrounded wait: wait for that task with
   `TaskOutput`, and never schedule a wakeup. Setting `"timeout"` in
   `.mcp.json` did not stop calls from being backgrounded after 120 s.

7. **Auto mode is now the default permission mode.** The transcript shows
   `permissionMode: "auto"` in every turn. The mapping session's
   allow and deny lists still applied, and no shell, edit or file tool was
   used. But run.md (and `run/mapping/.claude/settings.json`) should set
   the mode explicitly (`"defaultMode"` in settings, or
   `--permission-mode` on the command line), so the run does not depend on
   the user's default. The task session's `task_session.py` should set it
   as well.

8. **The session paused and needed resuming, twice.** Both times
   `/mcp__conjury__map` in the same Claude Code session resumed it.
   `get_brief`'s resume block brought back the open work, including the
   approval made while it was paused, and nothing was lost. The chat
   showed "Claude Code paused … run /mcp__conjury__map" as designed. In
   practice it paused during the person's own work (finding 3), which
   makes it feel broken.

## Smaller things the logs show

- **The root node's kind.** The space's root is created as `core.node`.
  The agent first tried to create a `code.repo` node inside it and four
  areas under that, and all five were refused (`node.kind_nesting`). It then
  `set_node`'d the root to `code.repo` and tried once more to create a repo
  inside it (refused again) before building the areas. The playbook, or
  `get_brief`, should say the root already exists and only needs its kind
  set. Better still, a code-mod space's root could start as `code.repo`.
- **`as_of` format.** All five first profiles were refused (`cell.kind`:
  `as_of` must be an ISO date-time with a time zone). The agent fixed this
  on its own with `2026-12-12T00:00:00Z`. Since that is not a real "as of"
  time, the server could fill `as_of` itself, or the playbook could show
  the format.
- **`propose_outline` input.** The first call was sent with no arguments
  (the server logged `Tool 'propose_outline' rejected arguments: ['items',
  'kind']`), and the second as JSON Claude Code could not parse. The third
  worked. The outline payload is large, so a smaller example in the
  playbook may help.
- **Mapping ahead.** After building the four areas, the agent mapped every
  area's parts at once, before the person entered them. The playbook says
  to map a node's next layer when the person enters it. This was a small
  repo, and the parts were left `light` except the one the person opened,
  but it is a departure from the playbook.
- **The chat.** "Keep it compact; I want to see how you lay out a small
  repo." was answered at +20:17, right after the first resume. It was not
  unanswered, only late: the session was paused when it was sent.
  "Read Encoding & exceptions" was answered with the area's split.
- **The server log is partial.** The preview runner keeps only a tail of a
  server's output. The second server's start, the successful approval and
  the build are not in `server-log.md`; `events.jsonl` and the transcript
  cover them. Future runs should send the server output to a file.
- **No secrets.** All files here were scanned for `cj_`, `github_pat_`,
  `ghp_` and `Bearer` before committing. The tokens never reached the
  transcript, because they were read into the environment with `read -s`
  and expanded by Claude Code at launch.
