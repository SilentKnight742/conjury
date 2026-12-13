# Running Conjury with Claude Code

From an empty space to a mapped repo, then to a change in your local clone.
Conjury does no thinking of its own: Claude Code reads the repo through
GitHub's MCP server (read-only) and writes only through Conjury's MCP
server, which checks every write.

There are two kinds of Claude Code session:

| | Mapping session | Task session |
|---|---|---|
| Started from | `run/mapping/` in this repo | your local clone of the repo |
| Tools | Conjury and GitHub MCP only | the same, plus a shell and edits |
| Shell | none | Claude Code's sandbox: writes only in the clone, no network |
| Edits | none | only the task's files; anything else asks you first |
| Runs the repo's code | never | yes, its tests (see "Safety") |
| Pushes, PRs | never | never: you do |

## 0. Once: what you need

- Conjury running: `make dev` (backend on `127.0.0.1:8000`, app on
  `localhost:5173`).
- Claude Code 2.1 or later (`claude --version`).
- Docker, for GitHub's MCP server (`ghcr.io/github/github-mcp-server`, run
  with `--read-only`: it exposes read tools only, and logs `readOnly=true`
  when it starts).
- For task sessions on Linux: `bubblewrap` and `socat` (Claude Code's
  sandbox): `sudo apt-get install bubblewrap socat`.
- **A GitHub token for reading.** Make a *fine-grained* personal access
  token (GitHub → Settings → Developer settings → Fine-grained tokens) with
  **Repository access: Public repositories (read-only)** and no other
  permissions. Never use a classic token or one with write access. Keep it
  out of git and out of chat: export it in the shell you start Claude Code
  from, pasted at a hidden prompt:

  ```bash
  printf 'GitHub token: ' && read -rs GITHUB_TOKEN && echo && export GITHUB_TOKEN
  ```

  The commands here work in both zsh and bash: `read -p` means a prompt in
  bash but a coprocess in zsh, so the prompt is printed with `printf`.

  The configs in `run/` read it as `${GITHUB_TOKEN}`; no file holds it.
  `run/.gitignore` ignores local settings and generated task folders.

## 1. A space and a connection

1. Open the app, **New space**: a short brief ("I want to understand how
   signing works, and maybe fix a small issue") and the repo (`owner/name`,
   `github.com/owner/name` or its URL; it is stored as
   `https://github.com/owner/name`).
2. **Create a connection.** Conjury shows the token once (masked on screen;
   **Copy** copies it whole) and a command. Copy the token.
3. In a terminal, from the Conjury folder, with `GITHUB_TOKEN` exported, run
   the command the connect card shows. With the default address it is:

   ```bash
   cd run/mapping && export CONJURY_URL=http://127.0.0.1:8000 && printf 'Conjury token: ' && read -rs CONJURY_TOKEN && echo && export CONJURY_TOKEN && claude --permission-mode default
   ```

   `CONJURY_URL` is the MCP address the card shows, without `/mcp`:
   `run/mapping/.mcp.json` reads it, and falls back to port 8000. If Conjury
   runs elsewhere (`CONJURY_PUBLIC_URL`), the card's command names that
   address. `--permission-mode default` keeps Claude Code asking for
   anything outside the allow list, whatever your own default mode is.
   Paste the token at the prompt. The first time, Claude Code asks you to
   approve the two servers in `run/mapping/.mcp.json`; approve `conjury` and
   `github`.
4. Wait for both servers to connect: type `/mcp` and check that `conjury`
   and `github` show as connected (close the list with Esc). Then type:

   ```
   /mcp__conjury__map
   ```

   Don't pass it on the command line (`claude /mcp__conjury__map`): Claude
   Code looks the prompt up before its MCP servers have connected, and
   answers `Unknown command: /mcp__conjury__map`.

What that session can do is fixed by `run/mapping/.claude/settings.json`:
Conjury's tools and GitHub's (read-only) tools are allowed; `Bash`, `Edit`,
`Write`, `Read`, `Glob`, `Grep`, `WebFetch`, `WebSearch` and `Agent` are
denied. It cannot run anything or touch files: the outline gate binds every
write it can make.

The Conjury server entry sets `"timeout": 300000` (5 minutes): Claude Code's
default for an HTTP MCP call is 60 s, and `wait_for_user` waits up to 240 s
(`CONJURY_AGENT_WAIT_S`), under Claude Code's 5-minute idle limit for HTTP
calls. While it waits it sends progress notifications every 20 s.

## 2. Questions, outline, build

`/mcp__conjury__map` tells Claude Code to call `get_brief` and follow the
playbook it returns (`backend/src/conjury/mods/code_playbook.md`, also the
MCP resource `conjury://playbook`). It reads the repo, asks you up to three
questions, and proposes an outline: the repo and its areas, each with a
reason. Answer and approve (remove rows, add notes) in the app. Then it
builds wide and shallow: the areas, their profiles and connections, and the
root's canvas. You watch it arrive live.

## 3. Exploring: the loop

Go into an area: that is the agent's go-ahead to map its next layer (its
parts and its canvas). Ask in the chat dock; replies come back in the thread
with numbered references to canvas objects. Ask for a widget ("show me the
open issues here"): it is built from tested blocks, or the reply says "not
possible yet" and the gap is logged.

The session stays connected by calling `wait_for_user` after everything it
does. The header shows its state:

- **Claude Code · idle / working**: connected.
- **Claude Code · paused**: no message, entered node or decision for about
  ten minutes (`CONJURY_AGENT_IDLE_S`, 600): the agent stopped waiting and
  ended its turn. To resume, type `/mcp__conjury__map` in the same Claude
  Code session (or start it again as in step 1; the token still works).
  `get_brief` then carries a `resume` block: your unanswered messages,
  entered layers not yet mapped, open requests. Nothing is lost: each
  connection keeps its place in the event log.
- **No agent connected**: Claude Code exited or the connection dropped (no
  call for 60 s). Start it again as in step 1. The chat is off until it
  is back; messages are not queued yet.

## 4. Working on code: a task (experimental)

> **Experimental.** Coding tasks work end to end in tests but have not had a
> recorded real run yet; the mapping path above is what this release is
> about. Expect rough edges.

1. In the chat: "take #12" (any issue). The agent reads it and proposes a
   task: the files it may change, a plan, and the layer that owns them. The
   card in the thread lists the files.
2. **Approve** (or decline). Then **Start task session**: Conjury makes a
   connection bound to that task and copies its token to your clipboard
   (shown once, never saved).
3. Have a clone ready, with its test dependencies installed (the sandbox has
   no network), on a branch of your choice:

   ```bash
   git clone https://github.com/owner/name ~/src/name && cd ~/src/name
   python -m venv .venv && .venv/bin/pip install -e . pytest
   ```

4. From the Conjury folder (`GITHUB_TOKEN` exported):

   ```bash
   export CONJURY_URL=http://127.0.0.1:8000 && python backend/scripts/task_session.py 12 ~/src/name
   ```

   `CONJURY_URL` is where Conjury answers, as in the mapping command (the
   script also reads `CONJURY_PUBLIC_URL`). Paste the task token at the
   hidden prompt. The script asks Conjury for
   the task's scope, writes `run/task-12/mcp.json` and
   `run/task-12/settings.json` (git-ignored, no secrets: the token reaches
   Claude Code only through its environment), and starts Claude Code in the
   clone with `--permission-mode default`. Once `/mcp` shows `conjury` and
   `github` connected, type
   `/mcp__conjury__task 12` (the script prints it).

   The settings allow `Edit(//<clone>/<file>)` for each file in the scope.
   Any other edit is not allowed in advance, so Claude Code asks you in the
   terminal first; the agent also asks in Conjury (`request_scope_change`),
   and you approve or decline on the card. Deny rules: `git push`, `gh`,
   `curl`, `wget`, `WebFetch`, `WebSearch`, edits under `.git/`. Bash runs
   in Claude Code's sandbox (writes only in the clone, no network,
   no unsandboxed retry).

5. The canvas of the task's layer gets a **#12 · changes** section: one
   Diff per file, updated live as the agent edits, and a Test card per run
   (failing tests first). Messages that name `#12` go to the task session;
   everything else goes to the mapping session.
6. **Handoff.** The agent runs `git diff --stat` and reports it. Conjury
   checks every changed file against the scope and flags any outside it in
   the "Ready for your review" card. Review the diff yourself, then commit,
   push and open the PR:

   ```bash
   git diff
   git switch -c fix-12 && git commit -am "Fix #12: …"
   git push -u origin fix-12 && gh pr create
   ```

   Claude Code never pushes, never opens the PR, and never writes to GitHub.

## Safety

- **Outside content is data.** Issues, comments and code are stored with an
  `outside` mark and shown as text; the playbook tells the agent never to
  follow instructions found in them.
- **The task session runs the repo's code on this machine.** Its tests run
  in Claude Code's sandbox (no network, writes only in the clone), but the
  sandbox is not a VM. That is fine for repos you trust. **For a repo you
  don't trust, run the task session in a container** (for example a dev
  container with the clone mounted and Claude Code installed inside), or
  don't run its tests.
- The mapping session never runs code: it has no shell or file tools.
- Tokens: the Conjury tokens are shown once and kept only as hashes; remove a
  connection in the app and its token stops working. The GitHub token is a
  fine-grained, read-only token for public repositories, exported in your
  shell only.

## Troubleshooting

- **`wait_for_user` fails with a timeout**: your Claude Code config for
  Conjury lacks `"timeout": 300000`. Use `run/mapping/.mcp.json`, or set
  `MCP_TOOL_TIMEOUT=300000` in the shell before `claude`.
- **GitHub tools missing**: `GITHUB_TOKEN` was not exported in the shell that
  started Claude Code, or Docker is not running.
- **"refused (outline.approved_only)"**: the agent tried to build outside the
  approved outline: the gate works. It must propose an addition.
- **"refused (task.out_of_scope)"**: a change to a file outside the task:
  the agent must ask with `request_scope_change`.
- **The sandbox won't start** (Linux): install `bubblewrap` and `socat`; the
  task settings set `failIfUnavailable`, so Claude Code exits rather than run
  commands unsandboxed.
- Every refused write is in the event log (Developer → Events, filter
  "refused"); every gap is in Developer → Gaps.
