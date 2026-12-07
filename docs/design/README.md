# docs/design

Design for Conjury, an IDE for understanding code. The example is the
fictional repo `lumen-db/lumen`: first looking around, then contributing a
fix for issue #431 by asking the agent. This bundle replaces every earlier
direction (packs, lenses, built-in issue pins, the node/preview spaces).

| File | What it is |
|---|---|
| `theme.css` | Every value as a CSS variable: colour, signals, type, spacing, sizes (rails, flyouts, minimap, full map, node cards, chat), radii, shadows, opacity, motion and z-index. Import it first. |
| `rules.md` | How to compose any screen: layers and depth, the map (one layer, its connections), the three card densities, signals, the canvas per layer, widgets per layer and asked, the agent, chat. |
| `screens.md` | One spec per screen and state (01–09). |
| `screens/*.png` | Every screen at 2× pixels, and `kit.png`. |
| `html/*.dc.html` | Sources in Design-canvas format. `CjIDE.dc.html` is the whole app as one component (props listed in `screens.md`). The `I*.dc.html` files set props. `CjKit.dc.html` is the kit. |

Implementation notes:
- **Stack:** React + Vite, plain CSS using only `theme.css` variables. The map
  is SVG edges under absolutely positioned cards. The canvas is a plain
  transformed div on the dot grid.
- **One tree, one current node:**
  - Each node: `{ id, kind (repo|area|part|file|item), parent, title,
    short, count, signals[], badges[], activity[30], children[] }`.
  - Each layer also stores
    `edges: [{ from, to, label, kind: code|tooling }]` and
    `stubs: [{ side: in|out, target, label }]`.
  - The map renders `current.children`, `current.edges` and `current.stubs`,
    nothing else.
  - The minimap and the full map read the same data; drag positions live
    with the full map only.
- **Depth:** `path = [root … current]` drives the depth trail. Backspace pops
  one; a crumb click truncates the path.
- **Canvas per layer:**
  - a renderer per kind: `RepoOverview`, `AreaCanvas`, `FileCanvas`
  - each takes the node and returns sections and objects on the 20 px grid
- **Widgets register with a layer kind** (`repo | area | file | any`).
  - The left rail shows the current kind's widgets, then `any`.
  - Asked widgets are created by the agent (`{ id, title, icon, flyout,
    overlays[] }`) and live in the right rail until removed.
  - Their overlays (issue tags, node badges) are removed with them.
- **The agent works in the user's fork.** Conjury never runs code and never
  writes to GitHub.
  - Plans need approval before anything starts.
  - An edit outside the plan's files raises the approval card first.
