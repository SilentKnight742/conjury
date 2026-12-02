# Conjury screens: specs

**The scenario:** a first-time contributor to the fictional repo
`lumen-db/lumen`. The brief:

> "I want to make my first contribution to lumen. I know Python well and a bit
> of Rust. Find me something I can finish in a weekend, ideally in the Python
> bindings or the docs, and help me understand the code around it."

**Dates:** the build happens on Tue 1 Dec 2026. The "working on it" screen is
Sat 5 Dec.

**Files:**
- All screens are 1440 × 900 (PNGs at 2× pixels) in `screens/`.
- The source artboards are in `html/`. `CjSpace`, `CjBuild`, `CjIssue`,
  `CjNew` and `CjDev` are the real components; `CJ*` files are thin wrappers
  that set props.
- Values come from `theme.css`; rules come from `rules.md`.

**Actors in events:**
- **CC** is Claude Code, the agent.
- **Cj** is the Conjury engine, which computes attention.
- **You** is the person.

---

## 1 · New space: `01-new-space.png`, `01-new-space-connected.png`

**What it shows:** two cards on the dot canvas.

- **Your brief:**
  - The title "What do you want to do?" and a 6-line brief box.
  - Hints: what you know, what you want to finish, how much time.
  - The repository field (`github.com/lumen-db/lumen`, "public · read-only"),
    with "Conjury only reads it. Comments, pushes and PRs are yours to make."
  - "Send to Claude Code".
- **Connect an agent:**
  1. MCP address `http://localhost:4317/mcp` with Copy.
  2. `claude mcp add --transport http conjury \ http://localhost:4317/mcp`
     with Copy.
  3. Status.
  - Below, what the agent may do (read and propose; write approved nodes only)
    and may not do (delete, write outside the outline, comment, push or open a
    PR without asking).

**States:**
- **Waiting:** a pulsing blue ring, "Nothing has connected yet". Send is
  disabled, with the hint "Connect an agent first".
- **Connected:** a dark bar, "Claude Code connected · session 7f3a · 23 tools".
  The header pill mirrors it.

**Steps pill row:** Brief → Questions → Outline → Build.

**Interactions:**
- Copy shows "Copied" for 1.6 s.
- A demo control simulates the agent connecting.

## 2 · Questions: `02-questions.png`, `02-questions-answered.png`

**What it shows:**
- "Claude Code has 2 questions before it proposes a space."
- The brief, quoted.
- "Read so far: … 14 files · 0 writes."

**The questions:** each has a "Why it asks" line and radio choices.
1. Do docs-only fixes count? (Why: 9 of the 23 fitting issues are docs only.)
2. How much Rust are you happy to touch? (None / A little, in the binding
   layer / Happy to work in the core.)

**Footer:**
- "It doesn't ask what it can read for itself."
- An optional free-text input.
- The button reads "1 left to answer" (disabled) until both questions are
  answered, then "Send answers". After sending, a dark status says
  "drafting an outline… Still nothing written."

**Rule:** at most 3 questions, so 2 is fine.

## 3 · Outline approval: `03-outline.png`, `03-outline-edited.png`, `03-outline-approved.png`

**What it shows:** a proposal panel (left) and the layout as dashed cards
(right, "not built yet").

**The panel:**
- The brief and the answers.
- Five rows:
  - lumen (root, fixed).
  - Getting started.
  - Python bindings.
  - Candidate issues.
  - My issue ("created when you pick one").
- Each row has "Why: …" tied to the brief and what it will contain, with
  sources.

**"Left out, because your brief doesn't ask for them":** Storage engine, Query
planner, Releases, CI history, Community, Node and Go bindings.

**Footer:**
- A lock line: "Nothing is built until you approve. So far the agent has only
  read the repo: 14 files, 0 writes."
- An "Ask for changes" input.
- "Approve and build N nodes".

**States:**
- **Edited:** a note on Python bindings, and Candidate issues removed (struck
  through at 50%, its dashed card at 15%, the count down to 4).
- **Approved:** a dark bar, "Approved at 14:02. Claude Code may now write these
  5 nodes, and nothing else", with Undo. The cards turn solid ("Being built
  now"), the step row moves to Build and the header reads "Claude Code is
  building".

## 4 · Live build: `04-build-early.png`, `-issues`, `-pick`, `-attention`, `-done`

**What it shows:** the approved outline filling in. It plays on load, and
"Replay build" restarts it.

**Elements:**
- **Top-left pill:** "Building your approved outline · n of 5 nodes · writes
  outside it are refused".
- **Unbuilt nodes:** dashed cards with "not built yet".
- **The root card** "lumen, in three lines" writes its lines one by one.
- **Each node** arrives with a dot ripple, a ring and NEW, and counts up
  ("182 issues read · 23 fit · 5 ranked"). A "writing" mark shows on the node
  being written to.
- **Activity window:**
  - Stages named after the outline: lumen, Getting started, Python bindings,
    Candidate issues, Your pick, My issue, Attention.
  - Counts: records, n of 5 nodes, events, gaps.
  - Events newest first, with avatars CC, Cj and You, and the clock time.

**The pick:**
1. The build stops for one decision.
2. The header reads "Waiting for you · pick an issue", and the stage chip turns
   blue-tinted.
3. A card under Candidate issues lists the top 3 with why each fits.
4. You pick #431, and the agent creates My issue.

**After the pick:**
1. A gap is logged (diff view of PR #402).
2. The engine computes attention, and signals slide into the cards:
   - needs you: @tkade replied on #431
   - watch: #377 got a PR
   - watch: commits must be signed off
   - changed: cursor.rs changed on main yesterday
3. Done: "Built by Claude Code in 3 min 37 s". The roll-up chips appear.

**Interactions:** drag nodes at any time; move or minimise Activity.

## 5 · Root space: `05-root.png`

**What it shows:**
- The roll-up chips: 1 needs you, 2 watch, 1 changed.
- "Click a node to preview it in place."
- The root card with three lines and its provenance ("from README.md and
  GitHub · ↗ outside data").

**The four nodes:**
- Getting started: watch, sign-off.
- Python bindings: changed, cursor.rs.
- Candidate issues: watch, #377 taken.
- My issue: needs you, @tkade replied.

There are no quiet nodes in this space; any quiet node would show its title
only.

## 6 · In-place preview: `06-preview.png`, `06-preview-getting-started.png`, `06-preview-no-agent.png`

**What it shows:** clicking My issue grows that card in place to 600 × 700,
clamped to the canvas, so it grows leftwards here.

**The rest of the space:** fades to 22% and the dots to 35%.

**Inside the preview:**
- The title and "#431 · Python: Cursor.fetchmany() ignores the size argument",
  with Open and ×.
- A needs-you strip quoting @tkade ("@tkade on issue #431 · from GitHub ↗
  outside data").
- Fact chips: 0 of 7 plan steps, 3 files mapped, 2 related, 1 note.
- **Chat**, "the agent here sees this node only":
  - an agent message
  - your question
  - action lines (Read cursor.rs 120–170; Read PR #402)
  - the agent's answer
  - an input

**No agent connected:** a dashed panel reading "No agent connected. Connect
Claude Code to chat. The plan, the code map and your notes in this node still
work without it." It has a Connect button, and the input is greyed out with
`aria-disabled`.

**Interactions:**
- Click any node to preview it.
- Click outside, or ×, to shrink it back.
- Open enters the node (screen 7).
- A demo control toggles the agent.

## 7 · Inside My issue: `07-inside-my-issue.png`, `07-record-cursor-rs.png`

**Breadcrumb:** lumen / My issue.

**Five widgets:**
- **The issue (CARD):**
  - #431 by @jlin, with labels python, good first issue, no assignee.
  - A two-line discussion summary.
  - The @tkade reply as a needs-you strip.
  - Footer: "summary by Claude Code from 4 comments ↗ outside data".
- **Code map (MAP):**
  - `bindings/python/src/cursor.rs`: fetchmany, ~line 140. Gray signal:
    changed on main yesterday.
  - `bindings/python/lumen/cursor.pyi`: the stub.
  - `tests/python/test_cursor.py`: 14 tests, none for size.
  - A one-line call path from Python to the core.
  - Each row opens a record window.
- **Related (LIST):** PR #402, merged, same file, a pattern to copy; #388,
  closed, same class.
- **Plan (CHECKLIST):** 7 steps, 0 done:
  1. claim with a comment
  2. reproduce
  3. failing test
  4. fix
  5. make test-python
  6. update the stub
  7. sign off and open the PR
- **Notes (NOTES):** your note, with an input.

**Chat:** minimised to a pill.

**Record window for cursor.rs:**
- FILE tag, path, "main @ 9f2c1d · 312 lines".
- A gray strip: changed on main yesterday, lines 108–112.
- An excerpt of lines 136–150, with line 142 `let n = self.arraysize;`
  highlighted.
- The agent's reading of line 142, marked derived.
- Cells, each with its mark:
  - Last change: ↗ outside.
  - Wraps: ↗ derived.
  - Tests for it: ƒ computed.
  - Owner: "missing: no CODEOWNERS entry for bindings/", —.
- Footer: Open on GitHub ↗, Copy path, "You edit in your editor. Conjury never
  changes the file."

## 8 · Working on it: `08-working.png`

**Timing:** Sat 5 Dec. It plays on load.

**Plan ticks:**
1. "Claim it" by **You** at 14:31 ("comment posted by you on GitHub").
2. "Reproduce" by **Claude Code** ("got 100 rows").
3. "Write a failing test" by **Claude Code** (test_fetchmany_respects_size
   fails, as expected).
4. "Fix fetchmany" by **Claude Code** (1 line changed; your new test passes).
5. "Run make test-python" is running ("212 tests so far").

**Header pill:** dark, "Claude Code is running tests".

**A note arrives:** "size=0 returns [] in sqlite3, and @tkade agreed… Added a
case to the test", by Claude Code, from the sqlite3 docs, ↗ outside data.

**Activity "in My issue":** each tick and the note as events, with CC and You
avatars. The progress bar reads 4 of 7.

## 9 · Asking for more later: `09-ask-for-more.png`, `09-ask-for-more-approved.png`

**The root chat** docks into free canvas space and never covers a node that
needs you. Its header reads "the agent here sees the whole space".

**The exchange:**
1. You: "Also map the Node bindings. I might do a second fix there after
   #431."
2. Action lines: read bindings/node/ (9 files); checked the outline: no Node
   bindings.
3. The agent: it's a new node, so it needs your approval first.
4. An **outline addition** card: "+1 node · nothing removed or changed".
   - The row "+ Node bindings" with Why and contents.
   - "The 4 nodes you have stay as they are."
   - "Approve and add 1 node" / "Not now" / "0 writes so far".
5. On the canvas, a dashed proposed card "Node bindings · proposed · not built
   until you approve".

**Approved:**
- A dark bar: "Added at 16:12. Claude Code may write Node bindings, nothing
  else new", with Undo.
- The card turns solid with a ring and "writing".
- Action lines: created node; mapping 9 files…

## 10 · Developer screens and states

**Gap log:** `10a-gaps.png`, `10a-gaps-open.png`.
- Columns: when, what the agent asked for, the missing block (VIEW, TOOL,
  WRITE, EXPR or CONNECTOR), node, times, status.
- The five gaps:
  - diff view of a PR
  - CODEOWNERS parsing
  - post the claim comment (WRITE, **Won't do**: Conjury never writes to
    GitHub)
  - streaming test output
  - maintainer reply speed
- A row expands to the agent's words and what it did instead.

**Event inspector:** `10b-events.png`, `10b-events-open.png`.
- Filters: node, actor, source, only refused.
- "Showing 20 of 41 events".
- The refused row `node.create Query planner` is red-tinted, with the
  operation struck through.
- It expands to JSON with `"status": "refused"`,
  `"validator": "outline.approved_only"` and
  `"outline": "approved 14:02 · 5 nodes"`.

**No agent connected:** `10c-no-agent.png`. The root, with the hollow-ring pill
"No agent connected". Previews still open and show the dashed chat panel
(screen 6).

**Agent disconnected mid-build:** `10d-disconnected.png`.
- The build is frozen while ranking issues.
- An outline pill with the watch glyph: "Claude Code disconnected · build
  paused".
- Activity shows "Paused · connection lost", and the current stage chip is
  outlined.
- My issue stays dashed.
- A toast: "Lost the connection to Claude Code at 14:03:29 … Nothing is
  half-written … lumen, Getting started and Python bindings are done", with
  "Copy the reconnect command" and "Keep what is here".

**Write refused, outside the approved outline:** `10e-write-refused.png`.
- A red-tinted Activity row: "Refused: create node 'Query planner' · not in
  the outline you approved · nothing changed".
- A toast offering "Ask for Query planner", which starts an outline addition,
  or Dismiss.

**Empty node:** `10f-empty-node.png`.
- My issue before a pick: a dashed region, "Nothing in My issue yet", and how
  it fills.
- "Pick from Candidate issues" / "Ask Claude Code to suggest one".
- "Approved in the outline at 14:02 · created empty, by design".

## Kit: `kit.png`

**Node cards:**
- quiet
- needs you, watch, changed, act now
- just arrived (NEW)
- being written
- approved but not built (dashed)
- dragging, with the landing spot and darker dots
- behind a preview (22%)
- keyboard focus

**In-place preview:**
- compact → grown, with the attention strip, facts and chat
- the chat with no agent
- action lines

**Outline rows:** normal, with a note, removed, addition; the lock line and the
approved bar.

**Plan checklist:** done by you, done by the agent (fresh), running, to do.

**Windows and records:**
- the floating Activity window with every event-row type (CC, You, Cj
  attention, refused, gap)
- minimised pills
- a record window with a code excerpt and cells (↗ outside, ↗ derived,
  ƒ computed, — missing)

**Controls:**
- roll-up chips and agent pills
- buttons, including disabled
- inputs
- radio answer choices

**Other:**
- toasts (refused, disconnected)
- the empty node
- the widget frame
