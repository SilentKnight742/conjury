# docs/design

Design for Conjury, an IDE for understanding code. The example is the fictional
repo `lumen-db/lumen`: looking around, asking for widgets, then fixing issue #431
("fetchmany ignores size") with Claude Code. This bundle replaces every earlier
design bundle and motion spec (the old IDE screens, packs, lenses, stacked layer
spaces, the old chat).

| File | What it is |
|---|---|
| `theme.css` | Every value as a CSS variable: colour and the four signals (no green), type, frame sizes, radii, shadows, dimming, motion and layers. Import it first. |
| `rules.md` | How to compose any screen: the frame, layers and the canvas, sections and objects, signals, the minimap and full map, widgets, the agent, the chat, widths, and (§10) the checklist the agent follows when composing a space. |
| `blocks.md` | The catalogue of blocks the agent composes spaces with: every object type, section, node card density and widget part, with purpose, fields (required or optional), sizes, the layers it fits and a lumen example. |
| `motion.md` | Every motion, with its tokens: canvas, minimap, full map, nodes, wings and the centre peek, the live line, Follow, threads, widgets arriving, placed and removed. |
| `screens.md` | One entry per screen and state, with its PNG, its source and its props. |
| `screens/*.png` | Every screen at 2× (62 files, including the 14 thread-flow steps), the kit and the widget anatomy. |
| `html/*.dc.html` | Sources in Design-canvas format. `CjNav.dc.html` is the whole app as one component; every other frame sets its props. `CjKit.dc.html` is the kit, `W6Anatomy.dc.html` the widget anatomy, `MotionLab.dc.html` the motion lab. Open them through a static server with `support.js` beside them. |

There are no video clips: motion is reviewed in the Motion lab (1×, ¼×, reduced
motion), which replays every motion on the real frame.

## Building it

- **Stack:** React + Vite, plain CSS using only `theme.css` variables.
- **One frame:** header, canvas (with the minimap and the full map), left rail
  (HERE), right rail (ASKED, then the active task's widgets), dock. Everything else
  is state on top of it.
- **The canvas** is one transformed element (`translate + scale`) over the dot grid.
  Sections are laid out masonry-style from their objects' heights and placed with
  `after` references, so a section that grows pushes the ones below it down. Your
  moves and sizes are stored per canvas and override the layout.
- **Data per layer:** `{ id, name, landing, sections[{ id, title, sub, objects[] }],
  nodes[], map? }`; objects carry `kind`, their fields and `madeBy` (the footer).
- **Widgets:** `{ id, title, icon, askedAt, builtFrom?, flyout, placed?: objectId,
  overlays[] }`. Clicking the icon opens the flyout. Placed outputs are ordinary
  objects with `madeBy`; overlays are tags on objects and counts on nodes. Removing a
  widget removes its placed outputs and overlays.
- **Chat:** threads (`General`, one per task) with messages that reference objects by
  number; wings are those references laid out left and right. The chat mode is one
  of `idle | writing | thread | working | follow | needs`; Follow adds `to` and
  `paused`.
- **The agent works in your fork.** Conjury never runs code and never writes to
  GitHub; a write there is refused and shown. Plans need approval; edits outside the
  plan ask first; commits need "Approve and commit"; pushing is yours.
