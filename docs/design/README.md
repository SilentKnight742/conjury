# docs/design

Design for the Conjury demo. A first-time contributor writes a brief, connects
Claude Code over MCP, answers the agent's questions and approves an outline.
They then watch the space build and work on one issue (`lumen-db/lumen` #431)
inside it.

| File | What it is |
|---|---|
| `theme.css` | Every value as a CSS variable: colours, severity, type, spacing, sizes, radii, shadows, opacity, motion and z-index. Import it first. |
| `rules.md` | Composition rules: how to build any screen, including ones not drawn, from the kit. |
| `screens.md` | One short spec per screen: what it shows, its states, interactions and motion. |
| `screens/*.png` | Every screen and state at 1440 × 900 (2× pixels), in flow order 01–10. `kit.png` is the component kit. |
| `html/*.dc.html` | The source of each artboard, in Design-canvas format: markup plus a small `Component` class. `CjSpace` (root and in-place preview), `CjBuild` (live build and its states), `CjIssue` (inside a node, plan, record window), `CjNew` (brief and questions), `CjOutline` and `CjDev` hold the logic. The `CJ*` files only set props. |

Implementation notes for Claude Code:
- **Stack:** React + Vite, React Flow for the canvas, plain CSS using only the
  variables in `theme.css` (no Tailwind, no component kit). Fonts come from
  `@fontsource/inter` and `@fontsource/jetbrains-mono`.
- **In-place preview:** render the node as one absolutely positioned element
  and animate `left`, `top`, `width` and `height` to the clamped preview rect
  (see `renderVals()` in `html/CjSpace.dc.html`).
  - Swap the compact and expanded content with a 180 ms delayed fade.
  - Dim the siblings with opacity, and put a transparent full-canvas button
    under the preview to catch outside clicks.
- **Dot canvas:** the dot field and the small "something new landed" ripple are
  one `<canvas>` at 2× resolution under the nodes (see `draw()` in
  `html/CjBuild.dc.html`).
- **Outline gate:** every agent write is checked against the approved outline
  (`outline.approved_only`). A refused write is still recorded as an event, and
  nothing changes. Conjury never writes to GitHub.
