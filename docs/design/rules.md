# Conjury composition rules

These rules tell you how to build any screen from the kit and the variables in
`theme.css`, including screens that were never drawn. The kit is in `kit.png`
and `html/CjKit.dc.html`. When a rule and a mockup disagree, follow the rule.

## 1. What Conjury is, in one paragraph

Conjury is a space of nodes that an agent builds around your brief:
- The agent is Claude Code, connected over MCP.
- Conjury does no thinking of its own. It stores what the agent writes, checks
  every write and computes attention.
- Nothing is built before you approve an outline, and the agent can write only
  the nodes you approved.
- Conjury never writes to GitHub. A comment, push or PR is made by you, or by
  Claude Code only after you confirm.

## 2. The look

- **Mode and palette:** light mode only, in black, white and warm grays.
- **Colour:** appears only as a signal (a small glyph, a chip or one value).
- **Canvas:** a field of very small, very light dots on a 20 px grid.
- **No lines:** nothing on the canvas is ever joined by a line.
- **Floating UI:** everything that isn't the canvas floats (windows, toasts,
  pills). There are no side panels.
- **Naming:** every container is called a **node**, and the whole canvas is a
  **space**.

## 3. Signals and colour

| Signal | Meaning | Glyph (shape carries meaning) | Variables |
|---|---|---|---|
| Act now | broken, failing, blocking | filled circle, red | `--sev-act*` |
| Watch | at risk, someone else got there, a rule to follow | filled square, amber | `--sev-watch*` |
| Needs you | waiting on this person (a reply, a pick, an approval) | ring, blue | `--sev-you*` |
| Changed | changed since you last looked (informational) | ring, gray | `--sev-changed*` |
| Quiet | nothing to say | no glyph | — |

**Where colour may and may not appear**
- Colour is allowed only in glyphs (7–10 px), roll-up chips, attention strips
  (on their tint), a refused row's tint and the "you" avatar.
- Never colour a whole card, a border, a button or body text.

**Borders and order**
- A node with a signal gets a **black** 1.5 px border.
- A quiet node gets a gray border and shows its title only.
- Order signals as red, blue, amber, gray. Show at most 2 on a card.
- Attention rolls up: a parent shows its children's most severe signals, and
  the toolbar chips count the whole space.

**Who computes signals**
- Signals are computed by the Conjury engine (actor **Cj**), never typed by
  the agent.

## 4. The flow (new space)

1. **Brief:** "What do you want to do?", the repo (read-only), and connect the
   agent (MCP address, Claude Code command, status). "Send" stays disabled
   until an agent is connected and the brief isn't empty.
2. **Questions:** the agent asks at most 3 questions.
   - Each question says why it's being asked.
   - It never asks what it can read from the repo.
   - Answers are choice buttons (radio).
3. **Outline:** one row per proposed node: title, "Why: …" tied to the brief,
   and what the node will contain, with sources.
   - Per row you can Remove/Restore it or add a note.
   - A "Left out" box lists what the brief doesn't need.
   - A lock line says nothing is built yet, with the agent's reads and writes so
     far (always 0 writes).
   - On the right, the planned layout appears as dashed cards.
   - "Approve and build N nodes". After approval, a dark bar says the agent may
     now write these N nodes and nothing else, with Undo.
4. **Build:** the dashed cards fill in, one node at a time.
   - The Activity window lists the outline items as stages.
   - When the build needs a person (pick an issue), it pauses with a needs-you
     card. It doesn't guess.
5. **Later additions:** asking for something new in chat produces an **outline
   addition** (+ rows only, "nothing removed or changed") with "Approve and
   add". The same rule applies: no write before approval.

## 5. In-place preview (replaces the old peek)

- **Opening:** clicking a node grows **that same card** into its preview.
  - It animates left, top, width and height over 420 ms (`--ease-out`).
  - It grows to 600 × 700, centred on the node and clamped 20 px inside the
    canvas.
  - The compact content fades out; the preview content fades in 180 ms later.
- **Contents, top to bottom:**
  - The title with a lead line, and **Open** and ×.
  - What needs attention, as strips on their tint with a source line.
  - Fact chips, for example "0 of 7 plan steps".
  - The node's **chat**.
- **The rest of the space** stays visible at 22% (`--opacity-preview-others`),
  with dots at 35%.
  - A click anywhere outside closes the preview, and so does Escape.
  - There's no separate window, no ghost of the inside and no ripple.
- **Open** enters the node (its inside fills the screen; breadcrumb
  "lumen / My issue").

## 6. Chat inside a node

- **Scope:** the header says what the agent can see, for example "the agent
  here sees this node only" (or "the whole space" at the root).
- **Bubbles:** you are black on the right; the agent is tint on the left.
- **Tool calls:** mono **action lines** with ✓ for done and a pulsing dot for
  running.
- **When the agent wants something new:** it never just writes. It answers
  with an outline addition (§4.5) or a confirmation card.
- **No agent connected:** the message area becomes a dashed panel.
  - The text reads "No agent connected. Connect Claude Code to chat," and says
    what still works without it.
  - It has one Connect button.
  - The input stays visible but greyed out ("Connect an agent to chat",
    `aria-disabled`).
- **Minimised:** a chat minimises to a pill: "Chat · My issue · 4 messages".

## 7. Inside a node: widgets

Every widget uses the same frame:
- **Header (42 px):** a title (13.5/600) and a mono kind tag (CARD, LIST, MAP,
  CHECKLIST, NOTES).
- **Body.**
- **Footer (28 px):** provenance ("mapped by Claude Code from main @ 9f2c1d ·
  14:04") and its mark.

Choose the widget by what it answers:

| Question | Widget |
|---|---|
| What is this one thing? | card (the issue) |
| Which ones, with a reason? | list (related work; candidate issues with "why it fits") |
| Where is the code? | map (file rows: kind badge, path, its role here, any signal); each row opens a record window |
| What do I do next? | checklist (the plan) |
| What did we decide? | notes (author and time on each) |

- Widgets sit on a 20 px grid and keep 20 px apart.
- A widget with a signal gets the black border.

## 8. Plan checklist

- **Header:** "Plan", "n of 7", a 4 px progress bar and the CHECKLIST tag.
- **Rows:**
  - A 16 px box and the step, with a reason or how-to underneath.
  - When a step is done, the sub-line becomes "✓ actor · time · what
    happened".
- **Ticks:** ticked by **Claude Code** or **You**, and each tick is an event.
  - A fresh tick highlights its row for 1.4 s.
  - A running step shows a pulsing dot in its box.
- **Steps that leave your machine** (comment, push, PR) say who does them:
  "you post this · Conjury never writes to GitHub" or "you open it, or Claude
  Code after you confirm".

## 9. Records, provenance and taint

- **Record windows** (an issue, a PR, a file) float over the node.
  - Contents: a type tag, a mono path or number, where the record lives, and an
    attention strip.
  - For files, a code excerpt with line numbers: the line in question is on
    `--color-code-hot`, and ligatures are off.
  - Cells: label, value, provenance line, mark.
  - A footer with the actions and the limits that apply ("You edit in your
    editor. Conjury never changes the file.").
- **Marks:**
  - `↗ outside` came from a connector (tainted).
  - `↗ derived` was worked out from outside data (still tainted).
  - `ƒ computed` was computed by Conjury.
  - `—` means missing. A missing value is said plainly ("missing: no CODEOWNERS
    entry") and never guessed.
- **Agent readings** (like "size is never read") are quoted, marked derived,
  and say which lines they are based on.

## 10. Type, spacing, size

- **Fonts:** Inter for everything. JetBrains Mono for paths, code, ids (#431),
  times in logs, kind tags and action lines.
- **Type scale:**
  - 10 (mono tags), 11, 11.5, 12, 12.5, 13 (body), 13.5, 14, 15 (node title),
    16–17 (window and preview title), 22–26 (page title).
  - Weights 400, 500 and 600. Sentence case everywhere.
- **Grid:** canvas items snap to the 20 px grid and keep ≥ 20 px apart.
  Dropping on top of something moves the item to the nearest free spot.
- **Card size:** node 300 × 96 with one signal. Height with n signals is
  28 + 22 + 10 + 36n + 8(n − 1).
- **Controls:** 28 small, 32–34 default, 40 for inputs and primary actions in
  footers.

## 11. Windows

- **Behaviour:** floating, draggable by the header, minimisable to a pill,
  closable. The last one touched is on top.
- **Placement:**
  - Activity sits bottom right and is 460 wide.
  - Record windows are 560–660 wide.
  - A root chat docks into free canvas space and never covers a node that
    needs you.
- **Event rows:**
  - Each row has an actor avatar (**CC** Claude Code in black, **Cj** Conjury
    engine outlined, **You** on blue tint), the action, a bold target, a
    source line and the clock time (mono).
  - A refused write has a red-tinted row and a ✕ glyph.
  - A logged gap has a dashed-square glyph.

## 12. Motion

| Moment | Motion |
|---|---|
| Click a node | It grows in place (420 ms, `--ease-out`). Others fade to 22% and the dots to 35% (240–300 ms). Content fades in after 180 ms. |
| Close the preview | The reverse. Content goes first, then the card shrinks back to its slot. |
| Something new lands (build, addition) | A small dot ripple from its centre, a ring and NEW for 1.6 s. A new signal line gets a gray highlight that fades over 900 ms. |
| Counts while building | Tick per frame, tabular figures. |
| Plan tick | The box fills, the check pops (320 ms) and the row is highlighted for 1.4 s. |
| Drag | Lift (120 ms). A dashed landing spot, darker dots under it, a snap with `--ease-snap` (190 ms) and a dot flash. The card stays opaque. |

Respect `prefers-reduced-motion`: no growth animation, no ripple, fades only.

## 13. States every screen needs

- **No agent connected:**
  - The header pill reads "No agent connected" (hollow gray ring).
  - The chat shows the dashed panel.
  - Everything already written still works.
- **Agent disconnected mid-build:**
  - The outline pill reads "Claude Code disconnected · build paused".
  - Activity shows "Paused · connection lost".
  - A toast says what stopped and that nothing is half-written (every write is
    all-or-nothing), with "Copy the reconnect command".
  - Unbuilt nodes stay dashed.
- **Write refused (outside the approved outline):**
  - A red-tinted Activity row: "Refused: create node 'Query planner'".
  - A toast: nothing changed, and the agent was told why. "Ask for it" starts
    an outline addition.
- **Empty node:**
  - A dashed region saying what's empty and how it fills ("fills in when you
    pick an issue").
  - That it is empty by design.
  - One primary action and one secondary.
- **Waiting for you during a build:**
  - The header pill reads "Waiting for you · pick an issue".
  - The stage chip turns blue-tinted.
  - A needs-you card lists the choices.
- **Gaps:** when the agent can't do something with the blocks Conjury has, it
  logs a gap (VIEW, TOOL, WRITE, EXPR or CONNECTOR) and says what it did
  instead. Write gaps to outside systems are "Won't do" by design.

## 14. Accessibility

- **Contrast:** text contrast is ≥ 4.5:1. Disabled grey is for disabled
  controls only.
- **Signals:** always shape plus text, never colour alone.
- **Keyboard and screen readers:**
  - Every node is a button. Enter previews, Escape closes, and arrow keys move
    a node one dot.
  - Checklist boxes use `role="checkbox"` with `aria-checked`.
  - Answer choices use `role="radio"`.
  - Disabled inputs use `aria-disabled`, so they still read out.
  - Live status uses `role="status"`; toasts use `role="alert"`.

## 15. Building a screen that was not drawn

1. Decide what is on the canvas (nodes, widgets) and what floats (windows,
   chat, toasts).
2. For each widget, pick the kind from §7 and fill the frame, footer included.
3. Apply attention: a black border and a glyph only where a signal exists.
4. Mark every outside value, and say "missing" instead of guessing.
5. Anything new the agent would write must go through an outline or an outline
   addition first.
6. Add the states from §13 that can happen here, then check motion (§12) and
   accessibility (§14).
