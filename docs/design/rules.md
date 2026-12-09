# Conjury composition rules

How to compose any Conjury screen. Values are in `theme.css`; motion is in
`motion.md`; every block the agent can use is catalogued in `blocks.md`; every part
is drawn on the kit (`screens/48-kit-CjKit.png`). The agent's checklist is §10. The example is the
fictional repo `lumen-db/lumen` and its issue #431, "fetchmany ignores size".

## 1. The frame

One frame, always the same:
- **Header** (56 px): the breadcrumb (`lumen › Python bindings`), the ↰ button (up
  one layer; disabled at the root), a one-line summary ("10 sections, 51 objects,
  4 parts to go into") and the agent's status pill on the right.
- **Canvas:** the layer you are at, on a mist ground with a light dot grid.
- **Left rail, HERE:** tools for this layer (overview, search, files, history).
- **Right rail, ASKED:** the widgets you asked for here, then, under the task's name
  (`#431`), the active task's widgets (Plan, Tests).
- **Minimap:** bottom-left, 380 × 236 (280 × 176 under 1360 px wide).
- **Dock:** bottom centre, 620 wide. The live line, needs-you card and info cards sit
  on it, 620 wide.

## 2. Layers and the canvas

- A repo is a tree of layers: repo → areas → parts. You are at exactly one layer.
  Files open in place (§4); they aren't layers.
- **Every canvas starts with a landing card** ("Start here"): what this layer is,
  its core idea, how it's used, an index of its sections (click to go there), and
  the parts inside. You arrive at it.
- **The layer's children sit on its canvas** as node cards next to what they touch,
  with dashed connectors. The root also has a **MAP object**: the areas and how they
  connect. "Go in ›" opens a node's canvas.
- **The canvas never changes with zoom.** Zoom is bounded (whole canvas fits … 1.6×)
  and scales the same picture.
- **Input:** drag empty canvas or scroll to pan, Shift+scroll sideways, Ctrl/⌘+scroll
  or pinch to zoom, Space- or middle-drag to pan over objects, Shift+drag to select.
  "Scroll zooms" swaps scroll and Ctrl+scroll.

## 3. Sections and objects

- **Sections** are white with a dashed edge and a title chip: the title, then what
  made it ("Files widget · 9 files", "placed from Issues · 6"). Drag the title to
  move one; drag an edge or corner to size it. A section can't be sized smaller than
  its contents.
- **A section grows when Claude Code adds to it**, and the sections below move down.
  A section you sized keeps its size; what doesn't fit folds into "+N from Claude
  Code · Grow to fit".
- **In focus:** a section you just placed or jumped to gets a 2 px ink edge for a
  moment.
- **Temporary section:** opens where you are with a dashed ink edge; the rest of the
  canvas dims to 32%. Esc or × closes it; "Keep on canvas" makes it a lasting object.
- **Objects:** file, issue, step, note (mist, folded corner: yours), explanation,
  decision record, diff, live runs, list, code. **Every object that isn't code says
  in its footer which widget made it** ("Issues widget · Python · 5 d", "Explainer ·
  parser.rs", "decision record · from #431 →"). Code, commands and repo files don't
  need one; notes say "note · you".
- **Not read yet (fog):** a layer Conjury hasn't read shows outlines only, and the
  landing card offers "Read Go bindings".
- **Empty layer:** only the landing card, saying why it's empty and what to do.

## 4. Signals

Colour is only for four signals. Everything else is ink on white and mist.

| Signal | Mark | Use |
|---|---|---|
| Failing | red dot; a 2 px red ring on the object | a test, a CI job, a crash |
| Watch | amber square | flaky, slower, disconnected |
| Needs you | blue 2 px ring, never filled | a decision that waits on you: the needs-you card, the dock, the status pill |
| Changed | gray 1.5 px ring | new or edited since you last looked, or added by Claude Code |

- **No green.** Passing and healthy stay quiet: an ink ✓, no ring, no badge.
- Signals never flash or pulse. Counts and tags are ink.
- A section shows the most severe signal of its objects as one dot beside its title.

## 5. The minimap and the full map

- **Minimap:** a silhouette on the same ground as the canvas, with no text (tooltips
  on hover): light shapes for sections, grey shapes for objects, ink diamonds for
  nodes, signal dots at a minimum size, and the agent's pulsing dot. A thin outline
  marks the viewport, hidden when the whole canvas is in view. Drag pans, scroll
  zooms it, click jumps. **During agent work a blip marks where the agent acts, on
  screen or not.**
- **Full map** (⤢ or M): an inset panel 56 px in from every edge, over the dimmed,
  desaturated canvas. **Canvas tab:** the silhouette, large, with section headings and
  alerts only. **Map tab:** the layer above, this layer and the layers below; click a
  node or a crumb to change level. Esc or a click outside goes back to where you
  were; "Go to canvas" opens the canvas of the level shown.

## 6. Widgets

A widget is a **tool**: a rail icon and a flyout with its controls.
- **Clicking the icon always opens its flyout.** Again, × or Esc closes it.
- **Icon states:** plain; count badge (ink outline); signal badge (red, only for
  failing); corner square (it has a placed output); open (ink); new (pops in once,
  with a bubble); task widget (under the task's name, gone when the task closes).
- **Flyout** (376 wide, beside the right rail): header (name, where it was asked, ⋯
  for rename / change it in the chat / remove, ×); "Made from tested blocks" (only on
  widgets built in the chat); filter chips; the list; the overlay switch; the footer:
  "Place on canvas" or, once placed, "On canvas · … →", which moves the camera to it.
- **Output goes to three places:**
  1. the flyout (lists and controls, gone when it closes);
  2. the canvas: a temporary section in focus, or a lasting object in a section;
  3. overlays on the map and on objects: tags, counts, red status.
- **Overlays follow the flyout's filter** ("3 good first" on a map node when the
  filter is Good first).
- **Removing a widget** (⋯ → Remove widget) asks first and lists what goes: its
  placed outputs, its overlays, its icon. Threads and notes that mention it stay.
- **Building a widget in the chat:** the reply shows the widget card (tested blocks,
  where its output goes, Open it / Change it) and the icon pops onto the rail. If no
  tested block exists, the reply says "Not possible yet", names the missing block, and
  offers what it can do instead. No icon is added.

## 7. The agent

- **Claude Code works in your fork.** Conjury shows its work and never runs code or
  writes to GitHub. A write to GitHub is refused, and the refusal is shown.
- **Nothing starts until you approve.** Taking an issue opens a task thread with a
  plan to approve. An edit outside the plan's files asks first ("Allow this edit /
  Add it to the plan / No, stay in the plan").
- **Status pill:** idle (gray ring), working (ink dot), needs you (blue ring),
  disconnected (amber), no agent (dashed).
- **Live work on the canvas:** what the agent adds goes into a task section
  ("#431 · changes": diffs, test runs), which grows as it works. The object being
  edited says so ("Claude Code is editing · +4 −1 · line 141"), and the node it lives
  in carries "editing cursor.rs".
- **Review before commit:** a needs-you card ("Ready to commit") with both diffs
  beside it and "Approve and commit / Ask for changes / Open the diff".
- **Handoff:** after the commit, the thread gives the commands to push and open the
  PR, and the PR text to copy. Pushing is yours.
- **No agent / disconnected:** everything still reads. A card in the live line's
  place says what happened and what to do; edits so far are kept in your fork.

## 8. The chat

- **Dock:** the thread chip (which thread you're writing in; opens the switcher),
  the box, the scope chip (this layer), send. When writing, clicked objects get the
  ink ring and become chips in a row above the box; @ finds objects by name.
- **Threads:** General for everything that isn't a task; one thread per task. Every
  message carries a small layer tag. Each reply goes to the thread its question came
  from. A question to the agent mid-task is queued unless you choose "Answer now".
- **Thread open = full defocus:** the canvas, minimap and rails dim and desaturate;
  numbered wing cards fly out from what the thread refers to, numbered like the
  markers in the messages. Each wing shows the latest few; older ones stack as
  "+N earlier"; cards can be pinned. Cards from another canvas carry their location.
- **Peek:** clicking a wing card opens it large in the centre; the thread and the
  box dock together (460 wide) on the other side. Related cards sit around it at half
  opacity. Show on canvas, Ask about it, Copy, Close/Esc.
- **Live line** (thread closed, agent working): what the agent does and where.
  Not following: it names where the agent is ("in Rust wrapper ›"). **Follow** holds
  the camera on each lasting change; going to another canvas counts down 3 s with
  Cancel; any input pauses Follow ("Follow paused · Resume").
- **Needs you:** the live line becomes the question card, ringed blue, with the
  cards it concerns beside it. If you're in another thread, the dock gets the blue
  ring and names the thread.
- **Closing a task:** the agent proposes the record (asked, decided and why,
  changed, learned, still open). Once approved it's filed as real objects: a note on
  Notes and a decision record in Decisions, both "from #431 →", plus History.

## 9. Widths

- Designed at 1440 × 900. At 1280 × 800 the frame is the same; the minimap shrinks to
  280 × 176 so the 620 px dock and live line clear it. Rails, flyouts and cards keep
  their size.
- Light only.

## 10. Composing a space: the agent's checklist

The agent composes a layer's canvas only from the blocks in `blocks.md`. Before a
space is shown, every box below must be true. A reviewer can tick them off a
screenshot.

**What goes on which layer**
- [ ] The canvas shows only this layer: its own files, sections and the node cards of
      its children. Nothing from a parent or a sibling, except a node card that links
      there.
- [ ] Exactly one landing card, top-left of the content, with the index of every
      section and the parts inside.
- [ ] Root holds the repo's overview: what it is, how the areas fit (steps), the files at
      the top, build commands, CI on main, releases, messages, people, the MAP object.
- [ ] An area holds its own work: its files, its issues, its CI jobs, how a call
      travels through it, explanations, material, notes, and its parts as node cards.
- [ ] A widget's output goes on the layer where it was asked, unless you placed it
      elsewhere.
- [ ] A task's diffs and test runs go in one task section ("#431 · changes") on the
      layer that owns its files; filed records go there too (Notes, Decisions).
- [ ] A one-off look (a file with Explainer marks, a long answer) is a temporary
      section, never a lasting one, until you press Keep.

**Spacing**
- [ ] Objects sit in sections, never loose on the canvas (except the landing card and
      node cards).
- [ ] Inside a section: 16 px sides, 30 px top, 12 px between objects, masonry columns;
      object widths come from the section's columns, heights from content.
- [ ] Between sections: the layer's gap (200 at the root, 220–240 in an area), placed
      `after` the sections above, so growth pushes them down.
- [ ] Node cards (248 × 112) sit beside the section they touch, at least 40 px clear,
      with dashed connectors to it; never on top of a section.
- [ ] Nothing overlaps. Positions land on the 10 px grid.
- [ ] Your moves and sizes are kept: the agent never moves or resizes a section you
      placed or sized. What it adds to a section you sized folds into "+N from Claude
      Code · Grow to fit".

**When to split a section**
- [ ] One section, one purpose and one maker. Split when objects come from two
      widgets, or answer two questions (files vs. issues about them).
- [ ] Split when a section would hold more than 12 objects or grow taller than
      1200 px; split by the natural key (area, label, kind), not alphabetically.
- [ ] Don't split below 2 objects: a single object joins the closest section with the
      same maker, or becomes part of the landing card's index.
- [ ] A path (steps) is its own section, one row, read left to right.

**Labelling outputs**
- [ ] Every section's sub says what made it ("Files widget · 9 files", "placed from
      Issues · 6", "Explainer · how the areas fit").
- [ ] Every object that isn't code says in its footer which widget made it ("Issues
      widget · Python · 5 d", "CI widget · placed by you · updates live"). Code,
      commands and repo files don't; notes say "note · you"; records say "from #431 →".
- [ ] What the agent just added carries the gray "added by Claude Code · time" ring
      until you've seen it.
- [ ] Overlays are tags on existing objects, never new objects; they follow the
      flyout's filter.

**Colour and signals**
- [ ] Colour only for the four signals; no green. Passing and healthy stay quiet.
- [ ] At most one ring per object; red wins.
- [ ] A section shows its most severe signal once, beside its title.

**Before showing it**
- [ ] The landing card's index matches the sections on the canvas.
- [ ] The minimap shows the same sections, with the agent's dot where it works.
- [ ] Every block used is in `blocks.md`; anything else is "not possible yet".
