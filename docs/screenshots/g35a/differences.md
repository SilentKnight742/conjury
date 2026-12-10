# G3.5a-2: screenshots and differences

Every shot comes from `backend/scripts/demo_lumen.py` composing each space
from the blocks in `docs/design/blocks.md` through the real MCP tools, shown
by the app (`frontend/scripts/screenshots.mjs`, 1440 × 900 at 2×). Each file
is named after the design screen it reproduces (`docs/design/screens/`).

## Across every screen

- **Layout is computed, not drawn.** The design places sections around the
  landing card by hand. The app lays them out from stored intent: the
  landing card first, then one column per section without an `after`,
  each followed by the sections after it; node cards in a gutter beside the
  first section they touch. Same data, same layout. So sections sit in
  different places than in the mockups, and the canvas is wider.
- **Arrival** puts the landing card just right of the left rail, near the
  top, and never under the minimap: it is scaled to fit above the minimap
  (about 90 % at 1440 × 900), or placed beside it when that would make it
  much smaller. Tested at 1440 and 1280 px.
- **Object widths** follow blocks.md's formula: (width − 32 − (columns −
  1) × 12) ÷ columns. Its worked examples (345, 382) don't follow it; the
  app uses the formula (348, 388).
- **Composed per stage.** Each design screen is one moment of one story;
  the demo plays stages into separate spaces, so a shot shows only what that
  stage composed (for example the navigation shots have no Issues or CI
  sections; those are in the widget shots). Messages are later (they need
  connectors). The scripted signals are "windows wheels failing", "3.13 · 1
  flaky", "changed" and the fuzz crash on CI.
- **Fresh marks:** what the agent added carries "added by Claude Code ·
  time" until you have looked at that layer once (S1NoAgent shows it: no
  one had opened that space). The design screens show seen layers.
- **Summary line:** "lumen-db/lumen · 8 sections, 36 objects, and the MAP"
  (the design adds "your fork"; Conjury doesn't know the fork yet).

## Per screen

| Shot | Design | Differences |
|---|---|---|
| `36-nav-N1Root.png` | N1Root | Landing card left, What lumen is to its right; the MAP is the next column but one (the design shows the MAP left of the landing card). No CI · main, Messages or Good first issues sections (see above). |
| `37-nav-N1RootFar.png` | N1RootFar | Same canvas at "whole canvas" zoom (30 %); the rendering is the same as at 100 %. Four columns instead of the design's arrangement around the landing card. |
| `38-nav-N2Py.png` | N2Py | Landing card, the four parts as node cards beside Files with dashed connectors, Files and Recent changes. The design has Issues and CI sections (checkpoint 2) and puts the parts between Files and the landing card; here they sit left of Files. No hover state in the shot. |
| `39-nav-N2PyMid.png` | N2PyMid | 50 %, centred on the landing card. 7 sections, 33 objects (design: 10 and 51, with Issues, CI and Messages). |
| `40-nav-N2PyFar.png` | N2PyFar | Minimum zoom (28 %); same rendering. One row of columns. |
| `41-nav-N3MmWhole.png` | N3MmWhole | Minimap at its own zoom 1: silhouette, ink diamonds for the parts, signal dots, viewport outline. |
| `42-nav-N3MmHalf.png` | N3MmHalf | Minimap zoomed in by scrolling over it (about 2×). |
| `43-nav-N3MmNear.png` | N3MmNear | About 3.5×. |
| `44-nav-N4MapCanvas.png` | N4MapCanvas | Full map, Canvas tab: the silhouette large with section headings and alerts; the Navigator. No "Lost? Ask where something is" box (needs the agent: checkpoint 2). |
| `45-nav-N5MapMap.png` | N5MapMap | Map tab: Above (the areas, this one in ink), Here (the parts, laid out automatically, with labelled connections), the stub beside (Query layer), Below (files in each part), the Navigator. No "Calls in" stub: the demo has no outside caller record now. No answer card from the agent (checkpoint 2). |
| `46-nav-N5RootMap.png` | N5RootMap | Map tab at the root. The automatic layout ranks callers left of what they call, so the bindings stack in one column and Docs (no connections) goes in a last row. |
| `30-task-S1NoAgent.png` | S1NoAgent | Status pill "No agent connected" (dashed); the box says "Connect Claude Code to ask" and is off. Fresh marks show (see above). |
| `33-task-S4Empty.png` | S4Empty | Only the landing card with "Ask about Examples · or Backspace to go up". The breadcrumb shows the real path (lumen › Python bindings › Examples); the design's header skips Python bindings. |
| `34-task-S5Fog.png` | S5Fog | Outlines only: How a call travels (not read yet) and Files (14 files · names only, 9 outlines). "Read Go bindings · 14 files"; no time estimate ("about 20 s") because nothing measures it yet. No Issues · Go section (widgets: checkpoint 2). |

## Widgets, the chat and the live line (checkpoint 2)

| Shot | Design | Differences |
|---|---|---|
| `01-widgets-W1Issues.png` | W1Issues | Flyout with filter chips from the issues' labels (All, good first issue, python, docs), the list, the overlay switch, Place on canvas. Tags land on files ("◎ #431") and counts on map cards; the design's chips are "Open · Good first · Blocks v0.9" (the scripted issues carry no milestone). Each row's second line is its labels, not "area · age". |
| `02-widgets-W1Placed.png` | W1Placed | "Good first issues · placed from Issues · 6" as a lasting board; the rail icon gets its placed mark; the footer reads "On canvas · Issues →" and moved the camera there. |
| `03-widgets-W2CI.png` | W2CI | The CI object: runs with one square per job, the failing bar first, placed in its own one-column section; the rail shows the red signal badge. The flyout lists the one record (the design's flyout shows jobs). |
| `04-widgets-W5Reply.png` | W5Reply | The thread with the reply and its widget card (made from tested blocks, Open it, Change it). The thread holds the whole space's General thread, so the earlier Explainer card shows too; wings come from earlier messages. |
| `05-widgets-W5Output.png` | W5Output | The built widget's flyout ("Made from tested blocks"), 2 open PRs, and "◎ PR #452 · PR #460" tags on cursor.rs. |
| `06-widgets-W5Nope.png` | W5Nope | The reply says "Not possible yet" with a gap card (what's missing, what it can do instead); no icon is added. |
| `09-widgets-W4Explain.png` | W4Explain | cursor.rs opens as a temporary section in focus (lines 134–146, numbered marks), the rest dimmed; the Explainer flyout lists the marks. No hover pairing between a mark and its entry yet. |
| `10-widgets-W6Remove.png` | W6Remove | ⋯ → Remove widget: the confirm block lists what goes (its board, its tags and counts, its icon). |
| `12-chat-C1Idle.png` | C1Idle | Dock: thread chip, box, scope chip, "/", send. |
| `13-chat-C2Thread.png` | C2Thread | Full defocus; five numbered wing cards from the objects the reply refers to, alternating left and right; hovering a marker inks its card. Cards fly from their objects (motion; not visible in a still). |
| `14-chat-C2PeekLeft.png`, `15-chat-C2PeekRight.png` | C2Peek* | Reworked after review on #18. A 520-wide card in the centre with the real content (cursor.rs: its code, lines 139–141 highlighted as the thread means them), Show on canvas, Ask about it, Copy lines, ×; the canvas behind at very low focus; the thread and its box docked as a 460 px column on the other side. **Instead of the design's related cards around the peek**, one strip of chips under the card, each labelled by relation with an arrow (← called from cursor.pyi, ← used by lib.rs, ↓ checked by test_cursor.py, ↑ issue #431, ↑ PR #452). Shot in the explain stage, where the issues and PRs exist. |
| `15b-chat-C2PeekChip.png` | (new) | Hovering a chip previews it. |
| `15c-chat-C2PeekRelated.png` | (new) | Clicking a chip makes it the centre card (cursor.pyi, its signature line highlighted), with ← back. A card opened from a chip shows no chips of its own yet. |
| `15d-chat-C2Peek-1280.png` | (new) | The peek at 1280 × 800: the card and the docked column still fit side by side. |
| `16-chat-C3Working.png` | C3Working | The live line while the agent adds explanations here ("Claude Code is adding to the canvas · in Python bindings ›", Follow). The ink dot marks its object; the minimap blips there. |
| `17-chat-C3Follow.png` | C3Follow | Following: the camera moved to the explanation the agent just placed and rings it. |
| `18-chat-C3FollowTo.png` | C3FollowTo | "Following to Rust wrapper…" with the 3 s countdown ring and Cancel. No edge cue at the screen's right edge yet. |
| `19-chat-C3FollowPaused.png` | C3FollowPaused | Scrolling paused Follow: "Follow paused · Claude Code is in Rust wrapper ›" with Resume. |
| `20-chat-TFlow-step01.png`, `…step02.png` | Thread flow 1–2 | The General thread at the root and in Python bindings: the same thread, each message with its layer tag. Steps 3–14 need tasks (G3.5b). |
| `21-chat-C4Writing.png` | C4Writing | A clicked object becomes a chip above the box (ink ring on the object); "@cur" lists the objects on this canvas. |
| `35-task-S6Narrow.png` | S6Narrow | 1280 × 800 during the working run: the minimap is 280 × 176, the dock and the live line stay 620 wide. |

## Not reproduced

Issue summaries in the demo are one-line problem descriptions (never the
title repeated), as the agent's G4 instructions now say.

K1–K7, S2 and S3, C5 (needs you) and the thread flow's steps 3–14 need
tasks (G3.5b). MotionLab, CjKit and W6Anatomy are design boards, not app
screens. **Replaced (review on #18):** related cards around the peek became the chip strip. Pinch,
Space-drag and middle-drag panning and the W5 screens were kept.
