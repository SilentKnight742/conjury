# G3.5a-2 checkpoint 1: screenshots and differences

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
  top, at 100 % (lower only if the card would not fit). The design centres
  it at 80–85 % on some screens.
- **Object widths** follow blocks.md's formula: (width − 32 − (columns −
  1) × 12) ÷ columns. Its worked examples (345, 382) don't follow it; the
  app uses the formula (348, 388).
- **Not in this checkpoint:** the CI object, Messages (later: needs
  connectors), Good first issues / Issues · Python (widgets, checkpoint 2),
  the right rail's widget icons and their flyouts, threads, the live line.
  The demo data differs where the design shows those (for example
  "5 issues" badges on map cards; the scripted signals are "windows wheels
  failing", "3.13 · 1 flaky" and "changed").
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

## Not reproduced at this checkpoint

W1–W6, C1–C5, the thread flow, K1–K7, S2, S3, S6 (checkpoint 2 or
G3.5b), and the MotionLab, CjKit and W6Anatomy boards (design boards, not
app screens).
