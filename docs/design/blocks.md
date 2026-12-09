# Conjury blocks

Every block the agent can compose a space with: objects, sections, node cards and
widgets. A space (the canvas of one layer) is made only of these; nothing else
goes on a canvas. The rules for putting them together are the checklist in
`rules.md` §10. Values are in `theme.css`; each block is drawn on the kit
(`screens/48-kit-CjKit.png`) and live in `html/CjNav.dc.html`.

**How to read an entry**
- **Fields:** **bold** = required, *italic* = optional. Every field is plain data;
  the block decides how it looks.
- **Sizes** are at zoom 1. An object's width is its section's column width:
  `(section width − 32 − (columns − 1) × 12) ÷ columns`, so a 1100-wide section with
  3 columns gives 345 px cards; 820 with 2 gives 382; 860 with 1 gives 828. Heights
  follow content; never set one.
- **Layers:** **Root** (the repo, `lumen`), **Area** (`Python bindings`, `Storage
  engine`), **Part** (`Rust wrapper`), **Any**.
- **Example** is from the lumen screens.

## 0. What every object shares

| Part | Fields | Notes |
|---|---|---|
| Card | — | White, 1 px `--color-card-edge`, radius 10, 12 px padding. Notes are the exception (mist, folded corner). |
| Head | **kind badge** (`rs`, `py`, `#431`, `CI`, `DR`, `?`, step number), **title**, *meta* (right-aligned: time, count, `+4 −1`) | Badge 18 px high, mono 10/600. File names and code titles are mono 12.5/500. |
| Signal line | *severity* (`red` failing, `amber` watch, `gray` changed), *signal text* | One line under the head, glyph first: "● crash in pager.rs · 2 h ago". Never more than one. |
| Body | *text* | Inter 13/1.45. Two to four lines; longer belongs in a temporary section. |
| Footer | **madeBy** for anything that isn't code, *where* | "Issues widget · Python · 5 d", "Explainer · parser.rs", "decision record · from #431 →", "note · you". Faint, 10.5 px. |
| Overlays | *tags* from widgets | Ink-bordered pills in the head: `◎ #412`, `1 failing`, `✓ 14 passing`, `■ 2 open PRs`. |
| States | *fresh* (gray ring + "added by Claude Code · time"), *failing* (2 px red ring), *attached / jumped to* (ink ring), *live* ("Claude Code is editing · +4 −1 · line 141") | Never more than one ring at a time; red wins. |

---

## 1. Objects

### File
- **Purpose:** a file in the repo, as a card you can open. The most common object.
- **Fields:** **name**, **extension badge** (`rs`, `py`, `pyi`, `toml`, `md`), **role**
  (one line: what it's for); *signal*; *live*; *overlays*.
- **Footer:** none (repo files don't need a maker).
- **Size:** column width; 64–92 px high.
- **Layers:** Root ("Files at the top"), Area, Part.
- **Example:** `rs cursor.rs` · "Cursor · fetchone, fetchmany" · ○ changed yesterday.

### Code card
- **Purpose:** a short piece of code worth seeing on the canvas: a usage example, a
  signature, the lines a question is about. Read-only.
- **Fields:** **title** (what the code shows), **code** (≤ 12 lines); *line numbers*
  and *marks* (numbered circles from the Explainer); *file and lines* in the meta.
- **Variants:** **command** (`make test`, `pip install -e .`) with a Copy button in the
  meta; **code file** (a temporary section's single object: `bindings/python/src/
  cursor.rs`, lines 134–146, with Explainer marks).
- **Size:** column width; 17.8 px per line + 46. Code file: 20 px per line.
- **Layers:** Any. Commands: Root and Area ("Build and run").
- **Example:** "a program using lumen": `rows = cur.fetchmany(2)`.

### Diff
- **Purpose:** a change the agent made, on the canvas while a task runs.
- **Fields:** **file path**, **lines** (`number`, `+` / `−` / context, text), **counts**
  (`+4 −1`); *fresh*. Footer: "Claude Code · 11:20 · step 4".
- **Look:** added lines on mist with a bold `+`; removed lines faint and struck
  through. No green, no red.
- **Size:** column width; 18 px per line + 46. Show at most 12 lines; the rest opens.
- **Layers:** the task section of the layer that owns the file.
- **Example:** `src/cursor.rs +4 −1`: `let n = size.unwrap_or(self.arraysize);`.

### Test card (test run)
- **Purpose:** the result of a test run, placed by the Tests widget.
- **Fields:** **title** ("Test run · 11:21"), **rows** (test name, result, *severity*),
  **footer** ("Tests widget · step 5 · 14 passed"); *signal* when something fails.
- **Look:** failing rows red with ✗ and the reason; passing rows an ink ✓; "12 others
  ✓" collapses the rest. A test **file** that fails gets the red ring and a "1 failing"
  tag; once it passes, a quiet "✓ 14 passing" tag and no ring.
- **Size:** column width; 26 px per row + head and footer.
- **Layers:** the task section; Area (CI and tests).
- **Example:** `test_fetchmany_size ✗ expected 2 rows, got 100`.

### Note
- **Purpose:** something you wrote. The only object the agent never writes, except
  when you approve a task record that files one.
- **Fields:** **text**; footer **"note · you"** or "note · from #431 →".
- **Look:** mist card with a folded top-right corner; 13/1.55 text.
- **Size:** column width (two columns in Notes).
- **Layers:** Any (a "Notes" section, last on the canvas).
- **Example:** "fetchmany: check what happens with size=0."

### Landing card ("Start here")
- **Purpose:** the first thing on every canvas: what this layer is and how to move
  around it. You arrive here.
- **Fields:** **title**, **path** (`lumen › Python bindings`), **purpose** (2–3 lines),
  **core idea**, **how it's used**, **index** (the sections, with counts; click to go),
  *parts inside* (the node cards), *call to action* (fogged: "Read Go bindings · 14
  files · about 20 s"; empty: "Ask about Examples").
- **Size:** 560 wide; height from content.
- **Layers:** every canvas, exactly one, near the top-left of the content.
- **Example:** Python bindings: "Lets Python programs use lumen: import lumen, open
  a file, run SQL, read rows. It follows PEP 249, Python’s standard database API."

### Explanation
- **Purpose:** an answer worth keeping: what something is, why it's built so.
- **Fields:** **question** as the title, **answer** (2–4 lines), footer
  **"Explainer · asked …"** or "Explainer · from README.md".
- **Size:** column width.
- **Layers:** Any ("Explanations" section, or beside what it explains).
- **Example:** "What is PEP 249?" · "Python's standard database API."

### Step
- **Purpose:** one stage of a path through the code ("How a query travels").
- **Fields:** **number**, **title**, **one-line description**, **where** (file path).
  Footer: "Explainer · parser.rs".
- **Size:** a 4–5 column section, one step per column, left to right.
- **Layers:** Root (how the areas fit), Area (how a call travels).
- **Example:** "2 · Parse the SQL · Tokens become a tree · Explainer · parser.rs".

### Issue
- **Purpose:** one GitHub issue.
- **Fields:** **number**, **title**, **one-line summary**, **footer** (`Issues widget ·
  area · age`); *yours* (filled badge); *signal* ("blocks the release").
- **Size:** column width.
- **Layers:** Root and Area (where the files it touches live).
- **Example:** `#431 fetchmany ignores size` · "cursor.fetchmany(2) returns 100 rows."

### Issue board
- **Purpose:** a set of issues you placed from the Issues flyout. A section of issue
  objects, not one big card.
- **Fields:** **section title** (the filter: "Good first issues"), **sub** ("placed from
  Issues · 6"), **issues** (Issue objects).
- **Size:** 820 wide, 2 columns.
- **Layers:** where you placed it (Root for all areas; an Area for its own).
- **Example:** Good first issues: #431, #440, #436, #418, #412, #409.

### CI object (live runs)
- **Purpose:** the latest runs on a branch, live, with the failing one first.
- **Fields:** **branch title** ("main · latest runs"), **live meta** ("live · 20 s ago"),
  **runs** (commit, message, one square per job, status), **job labels** (`rs py js go
  fz bn wh`); *failing bar* (job, reason, issue link); footer "CI widget · placed by you
  · updates live".
- **Look:** job squares: done gray, failing red, watch amber, running an ink outline
  that pulses, not started dashed.
- **Size:** a 1-column section, 828 wide; 27 px per run.
- **Layers:** Root (main), Area (its jobs: "CI · Python jobs").
- **Example:** "fuzz · nightly failed · crash in pager.rs · 2 h ago · #445 →".

### Decision record
- **Purpose:** a decision made in a task, filed where the code lives.
- **Fields:** **title** (the decision: "fetchmany(0) returns []"), **date**, **why**,
  **chosen**, **not chosen**; footer **"decision record · from #431 →"**.
- **Size:** 460-wide, 1-column "Decisions" section.
- **Layers:** the layer of the task's files.
- **Example:** "Why: 0 means 0. PEP 249 doesn't say; you chose it in #431."

### Task record
- **Purpose:** what a task did, proposed by the agent when the task closes; you approve
  it. It lives in the task's thread and History; approving files the note and the
  decision records on the canvas.
- **Fields:** **asked**, **decided and why**, **changed** (files and counts), **learned**,
  **still open**, **links** (issue, commit, thread); **Approve / Edit**.
- **Size:** thread width (up to 520).
- **Layers:** the chat; its filed objects go on the layer of the task's files.
- **Example:** "#431 fetchmany · Asked: fetchmany(2) returned 100 rows · Decided:
  fetchmany(0) returns [] · Changed: cursor.rs +4 −1, test_cursor.py +7".

### Message
- **Purpose:** a message from the project's chat (Discord, the mailing list,
  Discussions).
- **Fields:** **author**, **where and when** ("#dev · 2 h"), **text**; *signal*
  ("affects Storage engine"); footer **"Messages widget"**.
- **Layers:** Root, Area.
- **Example:** "@tkade · #dev · 2 h · Cutting v0.9 next Friday. Anything not merged by
  Wednesday moves to v0.10."

### List, tracker, person, doc excerpt, commit
| Block | Fields | Layers | Example |
|---|---|---|---|
| List | **title**, **rows** (label, value, *severity*), **madeBy** | Any | "At a glance · Overview · README.md, Cargo.toml" |
| Tracker | **title**, **progress** (0–1), **rows** (item, state), *meta* ("7 of 10"), **madeBy** | Root, Area | "v0.9 milestone · Release tracker" |
| Person | **handle**, **role**, **madeBy** | Root, Area | "@tkade · Lead. Storage, Python, releases. · Overview · CODEOWNERS" |
| Doc excerpt | **path**, **excerpt**; footer "excerpt · from the repo" | Area | "docs/python/cursor.md" |
| Commit | **sha**, **message**, **footer** (author, when) | Area ("Recent changes") | "9f2c1d · cursor.rs: fetchone returns None at the end" |

### Not read yet (fog)
- **Purpose:** the outline of an object on a layer Conjury hasn't read.
- **Fields:** **height** only.
- **Look:** a `--color-fog` block, no border, no text.
- **Layers:** a fogged layer, until you read it.

---

## 2. Sections

| Kind | Fields | Look | When |
|---|---|---|---|
| **Section** | **title**, **sub** (what made it: "Files widget · 9 files"), **width**, **columns**, **objects**, *signal* (most severe of its objects) | White, dashed `--color-section-edge`, radius 18; title chip on the top edge | Every group of objects |
| **In focus** | as above | 2 px ink edge, fades after a moment | Just placed, or jumped to from a flyout footer |
| **Temporary** | **title**, "temporary", **Keep on canvas**, **×**, objects | Dashed ink edge, floating shadow; everything else dims to 32% | A look you may not keep: a code file with Explainer marks |
| **Sized by you** | as Section, *your width and height* | Same; a fold bar when content doesn't fit: "+1 from Claude Code · Grow to fit" | You resized it |
| **Task section** | **"#431 · changes"**, sub ("Claude Code adds here as it works"), diffs and test runs | Same as Section; grows as the agent adds | While a task runs, on the layer of its files |
| **Not read yet** | title, "names only" | Fog objects | A fogged layer |

- **Inside:** 16 px side padding, 30 px top (the title chip), 12 px between objects,
  masonry columns. Common widths: 1100/3, 1200/4 (steps), 860/1 (CI), 820/2, 760/2
  (notes), 560/1, 460/1 (decisions).
- **Between sections:** the layer's gap: 200 at the root, 220–240 in an area.
- **Placement:** each section is placed `after` the sections above it, so growth pushes
  the ones below down. Your own moves and sizes override this.

---

## 3. Node cards (three densities)

A node is a child layer. It appears in three densities, one per place.

| Density | Where | Fields | Size |
|---|---|---|---|
| **Canvas node card** | On the parent's canvas, next to what it touches, with dashed connectors to those sections | **name**, **file count**, **one-line contents** ("cursor.rs, connection.rs, lib.rs"), **Go in ›**; *badges* (live: "editing cursor.rs"; changed: "changed · cursor.rs"; overlay counts: "#431 · 1 more", "3 good first") | 248 × 112 |
| **Map card** | The root's MAP object, and the full map's Map tab | **name**, **file count**, **"N parts inside"**, *badges*, *signal*, connections with labels ("calls (PyO3)", "execute(sql)") | 200–220 wide, 1.5 px edge when it carries a signal |
| **Silhouette diamond** | Minimap, and the full map's Canvas tab | position only; *signal dot*; tooltip with the name | 5 px (minimap), 7 px (Canvas tab), ink |

- **Layers:** Root (areas: Python bindings, Node bindings, Go bindings, Query layer, Storage
  engine, Docs, Tooling and CI), Area (parts of Python bindings: Rust wrapper,
  Python API, Tests, Build).
- **Example:** Rust wrapper · 3 files · cursor.rs, connection.rs, lib.rs · ● editing
  cursor.rs · Go in ›.

---

## 4. Widgets

A widget is a tool: a rail icon and a flyout. Its output goes to the flyout, the
canvas (temporary or placed) and overlays.

### Rail icon
| State | Look | Means |
|---|---|---|
| Plain | 34 px button, 16 px glyph | nothing counted, nothing placed |
| Count | ink-outlined badge ("38") | how many things it watches |
| Signal | red badge ("1") | something it watches is failing |
| Placed | 7 px ink square in the corner | it has an output on the canvas; the link is in the flyout footer |
| Open | ink fill | its flyout is open |
| New | pops in once; "New widget" bubble | just built in the chat |
| Task widget | under the task's name ("#431") | added by a task; leaves with it |

- **Fields:** **title**, **glyph**, **asked at** (layer), *count*, *signal*, *placed
  output id*, *task*.
- **Rails:** right rail, "ASKED" (in the order asked), then the active task's widgets.

### Flyout (376 wide, beside the right rail)
| Part | Fields | Required |
|---|---|---|
| Header | **title**, **where it was asked** ("asked at lumen · lumen-db/lumen on GitHub"), ⋯ (Rename, Change it in the chat, Remove widget), × | yes |
| Made from | **tested blocks** ("GitHub pull requests · files touched · list · tag on a file") | only for widgets built in the chat |
| Controls | filter chips with counts ("Open · 38", "Good first · 6") | yes, at least one |
| List label | what the list is ("6 good first issues · newest first") | yes |
| List | rows: **badge**, **title**, **sub**; *signal*; *expanded body and actions* ("Take #431", "Ask about it") | yes |
| Overlay switch | what its overlays are ("Tags on files, counts on the map") | when it has overlays |
| Footer | **Place on canvas** + what it places, or **On canvas · … →** + "stays in sync" | when it can place |

### Overlays
| Overlay | Fields | Where |
|---|---|---|
| Tag on an object | **text**, glyph of the widget | head of a file, issue or object: `◎ #412`, `■ 2 open PRs` |
| Count on a node | **count and what** ("3 good first", "5 issues") | canvas node cards and map cards |
| Status on an object | **state** (failing: red dot + ring; passing: ink ✓, no ring) | test files, CI jobs |
- Overlays follow the flyout's filter, and one switch turns them off.

### Outputs on the canvas
| Output | What it is | Fields | Footer / sub |
|---|---|---|---|
| **Temporary section** | A look in focus, not saved | title, objects | "temporary"; Keep on canvas makes it placed |
| **Placed output** | A lasting section or object | section title from the flyout's filter, objects | sub "placed from Issues · 6"; each object "Issues widget · …" |

- Placing marks the icon (corner square) and turns the footer into "On canvas · … →".
- Removing the widget removes every placed output and overlay it made.

### Built in the chat: the tested blocks
A widget built on request is assembled only from tested blocks. The ones in the
prototype: **sources** (GitHub issues, GitHub pull requests, CI runs, test runs,
repo files, project chat), **filters** (files touched, labels, author, state,
branch), **views** (list, board, live runs, tracker), **outputs** (tag on a file,
count on a node, status on an object, placed section). If a request needs a block
that doesn't exist ("benchmark results per function"), the reply is "Not possible
yet", names the missing block, and offers what the existing blocks can do.
