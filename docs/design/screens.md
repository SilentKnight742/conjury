# Conjury screens: specs

**The scenario:** the fictional repo `lumen-db/lumen`, an embedded SQL
database in Rust with Python, Node and Go bindings. The person knows Python
well and a bit of Rust. They start by looking around and later say "I want
to contribute", which leads to issue #431 ("fetchmany ignores size").

**Files:**
- Screens are 1440 × 900 (PNGs at 2× pixels), except 09d at 1280 × 900.
- The source is `html/CjIDE.dc.html`, one component. Its props:

| Prop | Values |
|---|---|
| `layer` | `root`, `area`, `file` |
| `map` | `closed`, `full` |
| `task` | `none`, `asked`, `taken`, `working`, `review`, `handoff` |
| `fly` | `issues`, `plan`, `tests`, `expl`, `hist`, `fileview`, `guide` |
| `pulse` | which node's pulse is open |
| `issue` | `431` opens its popover |
| `phase` | `play`, `0`, `3` |
| `agent` | `on`, `off` |
| `approval` | `yes` shows the approval card |
| `width` | `1440`, `1280` |

- The `I*.dc.html` files are wrappers that set those props.
- The kit is `html/CjKit.dc.html`.

**Actors:** **CC** is Claude Code. **You** is the person.

**Everywhere:**
- **Keys:** Backspace goes up one layer, M toggles the full map, Escape
  closes the full map, flyouts and the popover.
- **Clicks:**
  - Click Python bindings (on the map or minimap) to go in.
  - At the area layer, click Rust wrapper on the map to open cursor.rs.
  - Click any crumb to go out.

---

## 1 · Root: `01-root.png`, `01b-root-map.png`

**Depth trail:** `lumen` · depth 1. **Summary:** "An embedded SQL database in
Rust, with Python, Node and Go bindings · the whole repo from above".
**Pill:** "Claude Code connected · idle".

**Canvas, the bird's-eye view:**
- **What lumen is:** a paragraph, plus Rust, 214 files, 7 areas, v0.8.1, CI
  passing, MIT.
- **How a query travels:**
  1. a program using lumen (dashed)
  2. Bindings
  3. Query layer
  4. Storage engine
  5. one file on disk (dashed)
- **Build and run:**
  - `cargo build --release`
  - `maturin develop`
  - `make test`
  - `python examples/quickstart.py`
- **Around the code:** Docs, Tooling and CI, Contributing.

**Rails:**
- Left: `REPO`, with Overview, Search, Navigator, Activity.
- Right: `ASKED`, with only "+ Ask for a widget".

**Chat placeholder:** "Ask about lumen… e.g. “I want to contribute”".

**Minimap:**
- The lumen frame with the 7 areas as minimal pills and their connections.
- Python, Query and CI carry gray rings (changed).
- Docs has no connection.

**Full map (01b), the lumen frame:**

| Card | Badges and notes |
|---|---|
| Python bindings | changed · cursor.rs |
| Node bindings | — |
| Go bindings | — |
| Query layer | changed · 3 files since Tue |
| Storage engine | — |
| Docs | no connections |
| Tooling and CI | changed · CI config, CI passing, "nothing inside to map · config files only" |

Connections:
- Python → Query `execute(sql)`
- Node → Query `execute(sql)`
- Go → Query `calls the C API`
- Query → Storage `reads / writes pages`
- Tooling → Query `builds and tests` (dashed)

## 2 · “I want to contribute”: `02-ask-contribute.png`

The person typed "I want to contribute". The **chat thread** opens above the
dock:
- The message.
- The agent's reply: "I added three widgets to the right rail. Issues shows
  open issues next to the code they touch; Plan and Tests fill in once you
  pick one."
- A second reply: "For Python and a weekend, the best fits are in Python
  bindings: 6 good first issues. Docs has 4…"

**Right rail:**
- Issues (badge "new"), Plan and Tests appear under `ASKED`, each with a soft
  ring.
- The **Issues flyout** is open, by area:
  - Python bindings 6 (best fit)
  - Docs 4
  - Node 1 (needs TypeScript)
  - everywhere else 0
- Its footer: "Added when you said “I want to contribute”".

**Elsewhere:**
- **Pill:** "Claude Code · added 3 widgets".
- **Full map:** Python bindings gains `6 issues · best fit`, Docs `4 issues`
  and Node `1 issue`.

## 3 · Inside Python bindings: `03-area.png`, `03b-area-issues.png`

**Depth trail:** `lumen › Python bindings` · depth 2. **Summary:** "PyO3
wrapper that turns lumen’s Rust core into a Python package · 23 files, 4
parts".

**Canvas sections:**

| Section | Contents |
|---|---|
| Python API | `__init__.py`, `cursor.pyi` |
| Rust wrapper | `cursor.rs` (changed yesterday), `connection.rs` |
| Tests | `test_cursor.py` |
| Build | `pyproject.toml` |
| Material | README excerpt (PEP 249), CONTRIBUTING excerpt |

**Call path:**
- a program using lumen → `__init__.py` → `cursor.pyi` → `cursor.rs`
  (`PyO3`).
- A dashed path `next_rows(n)` leads to the hatched Query layer stub.

**Rails:**
- Left: `AREA` (Area guide, Call path), then `ANY` (Search, Navigator,
  Activity).

**Minimap:**
- The Python bindings frame with Python API, Rust wrapper, Tests and Build.
- Connections `calls (PyO3)`, `uses` and `compiles (maturin)`.
- A `Query →` stub on the right.

**03b, with the Issues widget:**
- **Issue tags** sit on the files:

| Issue | File |
|---|---|
| #431 | `cursor.rs` |
| #440 | `cursor.pyi` |
| #436 | `connection.rs` |
| #444 | `test_cursor.py` |

- **The #431 popover** is open:
  - "good first issue · opened 5 d ago by @mira" and the title "fetchmany
    ignores size".
  - The problem: `fetchmany(2)` returns 100 rows.
  - @tkade's reply: "size should win over arraysize, per PEP 249".
  - "Why it fits you: Python, one Rust file, about a weekend".
  - **Take #431** and Open on GitHub ↗.
  - Take moves you to screen 4.

## 4 · #431 taken: `04-take-plan.png`, `04b-plan-approved.png`

**What changes:**
- **Task chip:** "#431 · plan".
- **Pill (blue ring):** "Claude Code · plan ready · waiting for you".
- **Tag on `cursor.rs`:** "#431 · yours", filled ink.
- **Plan:** its rail badge shows 7 with a blue ring, and the flyout is open.

**The 7 steps:**

| # | Step | Detail | Who |
|---|---|---|---|
| 1 | Claim it on GitHub | — | You |
| 2 | Reproduce | `fetchmany(2)` on 100 rows | CC |
| 3 | Write a failing test | — | CC |
| 4 | Fix fetchmany in cursor.rs | — | CC |
| 5 | Run make test-python | — | CC |
| 6 | Update the stub if needed | — | CC |
| 7 | Commit, push, open the PR | "Conjury never writes to GitHub" | You |

**Plan note:** "Claude Code works in your fork. Conjury only shows its work.
Nothing starts until you approve." Buttons: **Approve plan** / Ask for
changes.

**04b:** after approving, a dark bar reads "Approved · Claude Code starts with
step 2". The pill becomes "Claude Code · starting step 2".

## 5 · Minimap and full map, side by side: `05-map.png`

**The moment:** during #431, at the Python bindings layer, with Claude Code
editing cursor.rs (step 4 of 7).
- **Minimap:** Rust wrapper has the pulsing ink dot and Tests the red dot.
- **Full map:** the frame "Python bindings · 4 parts · you are here" with
  four status cards:

| Card | Badges and notes |
|---|---|
| Python API | 2 files |
| Rust wrapper | `Claude Code editing`, `cursor.rs +2 −1`; its pulse is open |
| Tests | red, `new test failing, as planned` |
| Build | "nothing inside to map · pyproject.toml only" |

- **Rust wrapper's pulse:**
  - now: Claude Code editing cursor.rs, line 142
  - yesterday: @tkade changed cursor.rs (9f2c1d)
  - 3 d: PR #402 merged
  - people: CC, tk, jl
- **Connections:** `calls (PyO3)`, `uses` and `compiles (maturin)`.
- **Stubs:** ← a program using lumen (`import lumen`) and Query layer →
  (`next_rows(n)`).
- **Right rail:** Issues 4, Plan 3/7, Tests ✕.

## 6 · File layer, cursor.rs: `06-file.png`, `06b-file-map.png`

**Depth trail:** `lumen › Python bindings › Rust wrapper › cursor.rs` · depth
4. **Summary:** "The Python Cursor, written in Rust with PyO3 · 212 lines ·
fetchone, fetchmany, fetchall".

**Canvas:**
- **The code card:** lines 128–153 of `cursor.rs`. Line 138 (`fn fetchmany`)
  carries "◎ #431" from the Issues widget.
- **Left, Called from:** the `cursor.pyi` signature (line 41) and "a program
  using lumen" (`rows = cur.fetchmany(2)`).
- **Right:**
  - Checked by: `test_cursor.py`, "checks only the default size · 14 tests
    pass".
  - Calls: a hatched `Executor::next_rows` (Query layer, not opened yet).

**Rails:**
- Left: `FILE` (File view, Explainer, History), then `ANY`.
- The **History** flyout is open: 4 commits, each with its hash, author and
  age.

**Full map (06b), "cursor.rs · 5 items":**
- **Cards:** struct Cursor, fn fetchone, fn fetchmany (with
  `#431 · size ignored`; its pulse is open), fn next_batch, fn fetchall
  (changed yesterday).
- **Connections:**
  - fetchone, fetchmany and fetchall each `calls` next_batch
  - fetchmany `reads arraysize` from Cursor
- **Stubs:** ← cursor.pyi (`fetchmany()`) and Executor → (`next_rows(n)`).
- **Empty nodes:** every function card says "nothing inside to map".

## 7 · Agent working in cursor.rs: `07-working-start.png` → `07d-explainer-hover.png`

The screen plays on load; "Demo · replay" in the file header restarts it.
The Explainer flyout is open on the left.

| Phase | File card | Checked by | Pill, chip, rails |
|---|---|---|---|
| 0 (start) | Line 141 `let n = self.arraysize;` is lit with "◂ Claude Code" | ✕ failed · 14:46 · got 100 rows, expected 2 | step 4 of 7 · fixing fetchmany; Plan 3/7; Tests ✕ |
| 1 | Line 141 struck; added `let n = size.unwrap_or(self.arraysize);` ① and `if n == 0 { return Ok(rows); }` ② | unchanged | Explainer gets ① and ② (badge 2) |
| 2 (mid) | unchanged | … running again (pulsing ink dot) | step 5 of 7 · running the suite; Plan 4/7 |
| 3 (done) | unchanged | ✓ passed · 14:52 | step 5 of 7 · tests passed; Plan 5/7; Tests ✓; Explainer gets ③ (badge 3) |

**Throughout:**
- The file header shows "branch fix-fetchmany-size" and a "live · your fork"
  pill.
- The minimap shows the fetchmany pill with the pulsing ink dot.

**07d:** hovering Explainer ① darkens its line in the file.

## 8 · Review and handoff: `08-review.png`, `08b-handoff.png`

**Review (at the Python bindings layer):**
- **Task chip:** "#431 · review".
- **Pill (blue ring):** "Claude Code · done · waiting for your review".
- **Plan badge:** 6/7, with a blue ring. Step 6 reads "skipped: the stub
  already says int | None".
- **Temporary section:** "#431 · Review before you commit" with "2 files
  changed · +19 −1 · cursor.pyi unchanged". The layer behind fades to 14%.
  - **cursor.rs diff** (+2 −1), with notes ① and ②.
  - **test_cursor.py diff** (+17): a parametrised test for 2, 0 and None,
    with note ③.
  - **Checks:** "make test-python · 418 passed · new test passes · lint
    clean".
  - **Buttons:** Ask for changes in chat / **Approve and commit** (which goes
    to 08b).

**Handoff:** a temporary section, "#431 · Committed. Push and open the PR
yourself."
- Commit `4e1a9c0`, "Make fetchmany respect size (#431)", signed off.
- The commands, each with Copy:
  - `git push -u origin fix-fetchmany-size`
  - `gh pr create --repo lumen-db/lumen …`
- "Conjury never writes to GitHub. Plan step 7 is yours; it ticks when the PR
  shows up on lumen-db/lumen."

## 9 · States

**09a · No agent connected:** `09a-no-agent.png`
- The root, with the pill "No agent connected" (dashed, gray ring).
- The dock is dashed: "No agent connected · the map, canvas and widgets still
  work", with **Connect Claude Code**.
- "Ask for a widget" is dimmed.

**09b · The agent asks to go outside the task:** `09b-outside-task.png`
- The file layer after the fix.
- **The approval card** (blue ring) above the chat:
  - "Claude Code wants to edit a file outside #431"
  - `query/src/executor.rs · Query layer · not in the plan`
  - the agent's reason in quotes
  - "It changes nothing until you answer."
  - Keep to the plan / Allow this edit / Ask why in chat
- **Executor::next_rows** gets a blue ring and "Claude Code asks to edit
  this".
- **Pill:** "Claude Code · waiting for you".

**09c · A flyout over a busy canvas:** `09c-flyout-busy.png`
- The Tests flyout is open on the right over the file layer.
- The right column under it fades to 28%. The code stays readable.

**09d · Laptop width:** `09d-1280.png`
- The working file layer at 1280 px.
- The rails, minimap, chat and pills keep their size. The canvas content
  re-centres.

## Kit: `kit.png`

The kit covers:
- the four parts (map, canvas, widgets, chat)
- the depth trail at depths 1, 2 and 4
- map anatomy: frame, children, labelled connections, stubs, empty nodes
- the three card densities
- signals and badges
- canvas objects per layer
- rails per layer and `ASKED` states, with badges
- flyout anatomy and the widget table
- the chat dock, with and without an agent
- status pills and the task chip
- the approval card, the minimap and the temporary section
