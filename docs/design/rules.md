# Conjury composition rules

Conjury is an IDE for understanding code, built to be easier to see into than
a file tree and an editor. It has **no built-in purposes**: no packs, no modes
and no lenses. You look around, ask the agent (Claude Code, over MCP) for
what you need, and it composes widgets for it. Claude Code writes code only
in your fork. Conjury never writes to GitHub.

These rules tell you how to build any screen from the kit (`kit.png`,
`html/CjKit.dc.html`) and `theme.css`, including screens that were never
drawn. When a rule and a mockup disagree, follow the rule.

## 1. Four parts

| Part | Question it answers | Holds | Never holds |
|---|---|---|---|
| **Map** | How does this layer fit together? | The current layer only: the node you're in (a frame), the nodes inside it, the connections between them, and stubs to other layers. | Parents, siblings, the whole tree, content, actions |
| **Canvas** | What is at this layer? | Root: the bird's-eye view of the repo. Area: its code and material. File: the file itself. | Tool UI |
| **Widgets** | What can I do here? | Left rail: widgets for this layer, then `ANY`. Right rail: `ASKED`, the widgets the agent added on request. | Content that belongs on the canvas |
| **Chat** | What do I want? | A dock at the bottom centre; a thread opens above it. | — |

**Top bar** (56 px), left to right:
- the **depth trail** (`lumen › Python bindings › Rust wrapper › cursor.rs`),
  the `⌫ up` hint and "depth N"
- a one-line summary of the current layer
- the **task chip** (`#431 · step 4 of 7`), only while a task exists
- the **agent status pill**

## 2. Layers and depth

- **Every repo is a tree of layers:** repo → area → part → file → items
  inside a file (functions, structs).
- **You are always at exactly one layer.** The map, the canvas and the left
  rail all show that layer.
- **Going in:** click a node on the map or minimap, an object on the canvas,
  or press Enter on a focused map node. The map shifts so that the node
  becomes the frame and its children sit inside it.
- **Going out:** the depth trail is the only control. Click any crumb to jump
  out that many levels, or press **Backspace** to go up one (ignored while
  typing). There is no separate up button.
- The prototype skips the Rust wrapper part layer: clicking it goes to
  Python bindings. In the product it is a layer like any other.

## 3. The map

- **What it shows:** how this layer fits together. Nothing else.
  - **Frame:** the node you're in, drawn as a 2 px ink rounded rectangle,
    with its name and "N items · you are here".
  - **Children:** status cards (see 4).
  - **Connections:** a labelled arrow for each real relation between two
    children.
    - Labels say what flows: `calls (PyO3)`, `execute(sql)`, `uses`,
      `reads / writes pages`, `compiles (maturin)`, `reads arraysize`.
    - Solid gray = code paths. Dashed lighter gray = tooling (builds and
      tests).
    - A node with no connections simply has none. Don't invent one to tidy
      up the picture.
  - **Stubs:** dashed boxes outside the frame for the neighbouring layers
    this one touches. Callers go on the left (`← a program using lumen`) and
    callees on the right (`Query layer →`), each joined by a dashed line
    carrying the label (`import lumen`, `next_rows(n)`). Clicking a stub
    goes there.
  - **Empty nodes:** a node with nothing inside to map says so on its card
    ("nothing inside to map · pyproject.toml only").
- **Attention lives on the nodes.** Changed, alive, failing and needs-you
  show as glyphs and badges on map nodes (see 5). There are no lenses and no
  recolouring of the map.
- **Minimap** (bottom-left, 300 wide, 176 high inside):
  - the same map, small, with minimal cards and connections drawn
  - fitted and centred on the current frame; it follows you when you change
    layer
  - drag to pan (a Re-centre button appears); click a node to go in
  - stubs show on the right edge
  - nodes never move here
- **Full map** (⤢ on the minimap, or **M**; Escape or "Back to canvas"
  closes it):
  - the minimap expanded: opens beside it (left 356, right 66, top 16,
    bottom 86) over the canvas
  - status cards; hover or select one for its pulse
  - **nodes can be dragged here, and only here**; positions snap to 10 px and
    stay for the session
  - Enter or click on a node goes in

## 4. Node cards: three densities

| Density | Where | Shows |
|---|---|---|
| **Minimal** | minimap | Signal dot (or pulsing ink dot when the agent is editing), short title, short count (`23f`, `8l`). 1 px border; ink when it carries a signal. |
| **Status** | full map | Signal dot, title, count, badges, activity bars (6 bars, 30 days) with "N commits / 30 d", and what's inside ("4 parts inside" / "nothing inside to map"). 220 px wide, 1.5 px border, ink when it carries a signal. |
| **Pulse** | full map, on hover or selection | The status card plus "Pulse · latest": 3 events (when, what), then the people (avatars as initials; the agent's in ink). Lifts with a focus ring and shadow. |

## 5. Signals and badges

Colour is only for signals:

| Signal | Glyph | Means |
|---|---|---|
| Act now / failing | filled red circle | a failing test or broken build |
| Watch | filled amber square | flaky, slow, drifting |
| Needs you | blue ring | the agent is waiting on you (plan, review, outside-task edit) |
| Changed | gray ring | changed since you last looked |

Badges on map nodes:
- `changed · …` (gray ring)
- `Claude Code editing` (ink, with a pulsing white dot). This is "alive" in
  its strongest form; the activity bars show how alive a node is over time.
- `CI passing` / `14 tests passing` (outlined, no colour)
- `new test failing, as planned` (red chip)
- `6 issues · best fit` and `#431 yours · 1 more`. These come from the Issues
  widget you asked for and have an ink ring. They disappear when the widget
  is removed.

## 6. The canvas

The canvas always shows what is at the current layer. Objects sit on the
20 px dot grid in dotted sections and never overlap (20 px minimum gap).

- **Root: the bird's-eye view.**
  - "What lumen is": a card with a paragraph and 6 facts.
  - "How a query travels": 5 steps with arrows. The first and last are
    dashed because they are outside the repo ("a program using lumen", "one
    file on disk").
  - "Build and run": commands from the README and the Makefile, each with
    Copy.
  - "Around the code": Docs, Tooling and CI, Contributing.
- **Area: its code and material.**
  - Sections by role (Python API, Rust wrapper, Tests, Build), with the files
    in them.
  - "a program using lumen" (dashed): the caller outside the repo.
  - Call paths between files, labelled. A dashed path leads to a hatched
    stub for the next layer (Query layer, "not opened yet").
  - Material: excerpts of the README and CONTRIBUTING.md, marked "excerpt ·
    from the repo".
- **File: the file.**
  - A read-only code card in the centre, with a header (name, the lines
    shown or the branch, a `live · your fork` pill while the agent edits).
  - Left: "Called from" (the signature callers see and the program using
    it).
  - Right: "Checked by" (the test and its last run) and "Calls" (a hatched
    stub of the callee in the next layer).
  - Arrows join each neighbour to the exact line.
- **Diffs:**
  - Removed lines are struck through in #8A8A85 on #F7F7F5, with a `−` in
    the gutter.
  - Added lines sit on #F1F1EE with a 3 px ink bar on the left and a `+` in
    the gutter.
  - A numbered marker (① ② ③) links each change to its Explainer entry.
    Hovering the entry darkens its lines.
- **Temporary sections** (Review before you commit, Handoff):
  - 2 px ink dashes and a "temporary" tag.
  - The layer behind fades to 14% and stops taking clicks.
  - They go when their step is done.

## 7. Widgets

- **Every widget is a rail icon** (34 px, 16 px glyph) that opens a 340 px
  flyout, 10 px from its rail.
  - Left-rail flyouts open left (left 66); right-rail flyouts open right
    (right 66).
  - Canvas objects under a flyout fade to 28%. Everything else stays
    readable.
  - Only one flyout is open at a time. Escape closes it.
- **Left rail: widgets that match the layer**, then `ANY`:

| Layer | Widgets |
|---|---|
| Root (`REPO`) | Overview, Search, Navigator, Activity |
| Area (`AREA`) | Area guide, Call path · then ANY: Search, Navigator, Activity |
| File (`FILE`) | File view, Explainer, History · then ANY: Search, Navigator, Activity |

- **Right rail: `ASKED`.** These are widgets the agent composed because you
  asked, plus "+ Ask for a widget" at the bottom. Nothing is here until you
  ask.
  - "I want to contribute" adds **Issues**, **Plan** and **Tests**. They
    arrive with a soft ring and Issues says "new" until you open them.
  - Asked widgets stay until you remove them, and anything they drew on the
    canvas or map goes with them.
- **Rail badges:**
  - a count (ink)
  - a step count like `3/7` (ink)
  - needs you (blue ring, e.g. Plan `7` waiting for approval)
  - failing (red `✕`)
  - passed (ink `✓`)
- **Flyout anatomy:**
  - a 44 px head: title, sub, ✕
  - rows: an optional key (number, ✓, ◎), title, meta, and an optional owner
    pill (`You` filled gray, `Claude Code` outlined)
  - an optional note on #F7F7F5
  - optional actions (primary ink, secondary outlined)
  - a footer saying where the widget came from ("Added on request.")

## 8. The agent

- **The agent works in your fork.** Conjury shows its work and never runs
  code or writes to GitHub itself.
- **Nothing starts until you approve.** A Plan arrives with Approve plan /
  Ask for changes. Approving shows a dark "Approved" bar.
- **Status pill** (top right):

| State | Pill | Example |
|---|---|---|
| Idle | outlined, ink dot | "Claude Code connected · idle" |
| Working | ink with a pulsing white dot | "Claude Code · step 4 of 7 · fixing fetchmany" |
| Waiting on you | blue ring | "Claude Code · plan ready · waiting for you" |
| No agent | dashed, gray ring | "No agent connected" |

- **Leaving the task:** an edit outside the plan's files raises an approval
  card above the chat (blue ring), and nothing changes until you answer:
  - It shows the file, the layer, "not in the plan" and the agent's reason
    in quotes.
  - The buttons are Keep to the plan (primary), Allow this edit, and Ask why
    in chat.
  - The affected stub on the canvas gets a blue ring and "Claude Code asks
    to edit this".
- **Handoff:** after you approve and commit, a temporary section gives the
  commit and the two commands to push and open the PR, each with Copy. The
  last plan step is yours and ticks when the PR appears on GitHub.
- **No agent:** the dock becomes dashed with Connect Claude Code. The map,
  canvas and layer widgets keep working; Ask for a widget is dimmed.

## 9. Chat

- **The dock:** 540 × 50 at the bottom centre. A chip names the layer the
  question is about. The placeholder at the root suggests "I want to
  contribute".
- **The thread:** opens above the dock and can be closed. Your messages are
  ink bubbles on the right; the agent's are #F5F5F2 bubbles on the left.
- **When the agent adds a widget, it says so in the thread** and names the
  rail.

## 10. Sizes, motion, widths

- **Sizes:** all values are in `theme.css`. Rails sit 12 px from the edges;
  the minimap is 20 px from the bottom.
- **Motion:**
  - flyouts slide 8 px in over 220 ms
  - the full map and new objects fade and rise 4 px over 240 ms
  - pulses fade in over 200 ms
  - with reduced motion, all of these are instant
- **At 1280 px:** the rails, minimap, chat and flyouts keep their size. The
  canvas content re-centres, keeping at least 92 px from the left edge.
- **Light theme only.**
