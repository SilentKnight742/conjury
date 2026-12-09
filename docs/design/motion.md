# Conjury motion spec

How everything in Conjury moves: the canvas and its camera, the minimap and the
full map, nodes on the canvas, the chat (wings, the centre peek, docking, the live
line, Follow, threads) and widgets (arriving, placed, removed).

Every duration and easing is a token in `theme.css`. To see each motion, open the
Motion lab board (`html/MotionLab.dc.html`): every button replays one motion from a
clean start, **¼×** slows everything to a quarter, and **Reduced motion** shows the
fallback. This spec replaces every earlier motion spec (layers as stacked spaces,
map cards flying, the old chat thread).

## 0. Principles

- **Motion explains where something came from or went.** A wing card flies out of
  the object it refers to; a peeked card grows from its wing; a placed board appears
  where the camera is about to go. Anything else fades or doesn't move.
- **The canvas never re-renders with zoom.** Zooming scales the same picture. Only
  the minimap and the full map simplify (`--dur-far`), and they do it with a fade.
- **The camera moves only when you ask, or when Follow is on.** Footer links, Start
  here, index rows, Back to chat and Follow animate the camera (`--dur-cam`,
  `--ease-in-out`). Dragging, scrolling and the minimap move it 1:1 with no easing.
- **Signals don't animate for attention.** Red, amber, blue and gray never flash,
  pulse or bounce. The blue needs-you ring appears once and stays. The only loops are
  the agent's dot, the running step, the countdown and the minimap blip, and they
  stop when the agent stops.
- **Arriving eases out, leaving eases in, moving in place eases in-out.** Leaving is
  always shorter than arriving (about two thirds).
- **One thing at a time near the pointer.** If two motions would overlap at the
  same place, the second waits for the first (the switcher closes before the dock
  ring appears).

## 1. The canvas

### Pan and zoom
- Drag empty canvas, scroll, Shift+scroll (sideways), Space-drag or middle-drag:
  the world moves 1:1 with the input. No inertia.
- Ctrl/⌘+scroll and pinch zoom around the pointer, bounded between "the whole
  canvas fits" and 1.6×. Steps are continuous; nothing snaps.
- "Scroll zooms" (minimap footer, saved per browser) swaps scroll and Ctrl+scroll
  for mouse-wheel users.
- At the bounds the camera stops; it doesn't rubber-band.

### Animated camera moves
- Used for: Start here, a landing-card index row, "On canvas · … →" in a flyout
  footer, Show on canvas / Back to chat, Follow.
- `transform` on the world element, `--dur-cam` (380 ms), `--ease-in-out`.
- If the target is already in view, the camera doesn't move; the target only gets
  its ring.
- After a jump the target gets the ink ring (`--ring-ink`) for `--dur-ring`, which
  then fades out in 240 ms.

### Selecting, moving and sizing
- Shift+drag draws a dashed selection box; objects inside get the ink ring.
- Dragging an object or a section title moves it 1:1; on release it settles onto the
  10 px grid in 120 ms (`--ease-out`).
- Dragging a section edge or corner resizes it 1:1. It can't go smaller than its
  contents: the edge stops there.

### A section growing
- When Claude Code adds an object to a section, the section's height and the
  positions of the sections below it transition together (`--dur-grow`, 420 ms,
  cubic-bezier(.2,.7,.2,1)). The new object rises 8 px and fades in over
  `--dur-arrive`, starting with the growth, and carries the gray "changed" ring
  ("added by Claude Code · 11:20").
- **Sized by you:** the section keeps its size. What doesn't fit folds into a bar
  at the bottom edge ("+1 from Claude Code · sized by you · Grow to fit"), which fades
  in over 200 ms. Grow to fit removes your size and the section grows as above.

### A temporary section in focus
- Opens where you are (its top-left at the viewport's top-left plus 72 × 96 px).
- In: the section rises 8 px and fades in over 240 ms; at the same time every other
  section fades to `--dim-temp-focus` (32%) and desaturates over 320 ms.
- Out (Esc or ×): it fades over 160 ms and the canvas comes back over 240 ms.
- Keep on canvas: the dashed ink edge becomes the normal dashed edge (160 ms) and the
  rest of the canvas comes back; the object stays where it is.

## 2. The minimap

- **Drag** inside it pans the canvas 1:1 (the viewport outline follows the pointer
  exactly). **Scroll** over it zooms the minimap only. **Click** jumps the camera with
  `--dur-cam`.
- The viewport outline is hidden when the whole canvas is in view; it fades in
  (120 ms) as soon as part of the canvas is off-screen.
- **The agent's dot** (ink, 6 px) pulses with `--dur-pulse` where the agent works.
- **The blip** is a ring that grows from 35% to 160% and fades, every
  `--dur-blip`, at the place the agent acts, whether or not it is on screen. It
  stops when the agent stops or waits for you.
- Signal dots never animate. Hover tooltips fade in after 300 ms, out at once.
- Under 1360 px wide the minimap is 280 × 176; nothing else about it changes.

## 3. The full map (map mode)

- **Open** (⤢ on the minimap, or M): the panel scales from 98.5% and fades in over
  `--dur-map-open` (260 ms); behind it the canvas desaturates and a scrim fades in;
  rails, dock and minimap fade out over `--dur-chrome`.
- **Close** (Esc, a click outside, or Go to canvas): content fades first, then the
  panel scales to 98.5% and fades over `--dur-map-close` (180 ms). Leaving is shorter.
- **Tabs** (Canvas / Map) crossfade in 160 ms; the panel doesn't move.
- **Changing level** (click a node, or a crumb): the map content crossfades
  (`--dur-swap`); the breadcrumb updates without sliding.
- **Go to canvas** closes the map and swaps the canvas (§4) in one move.
- Hovering a node inks its connections and fades the others (`--dur-edge`).

## 4. Nodes on the canvas, and changing layer

- A layer's children sit on its canvas as node cards next to what they touch, with
  dashed connectors. Hover lifts the card 1 px and darkens its edge (`--dur-hover`).
- **Going in** (Go in ›, a node in the full map, a "Rust wrapper ›" link): the new
  layer's canvas arrives at 97% scale and fades to 100% over `--dur-swap` (300 ms,
  `--ease-out`). The camera starts at the landing card. The breadcrumb and summary
  change at once; the minimap redraws with a 160 ms fade.
- **Going up** (↰ or Backspace): the same swap. At the root, ↰ is disabled and
  Backspace does nothing.
- The landing card doesn't animate on its own; it is simply where you arrive.

## 5. The chat: thread, wings, peek, docking

### Opening a thread
- The canvas, minimap and rails dim to `--dim-defocus` and desaturate over
  `--dur-defocus` (320 ms). The thread column rises above the dock (240 ms).
- **Wings fly out.** Each card the thread refers to starts at its object's place on
  the canvas, at 55% scale, and flies to its slot in the left or right wing over
  `--dur-fly` (420 ms left, 460 ms right), reaching full opacity at 60% of the way.
  Cards whose objects are off-screen start from the nearest screen edge.
- Hovering a wing card inks its marker in the thread, and the reverse (120 ms).
- "+N earlier" expands its stack in place (200 ms).

### Peek in the centre and docking
- Clicking a wing card: the card grows from 92% and rises 10 px into the centre
  (`--dur-peek`, 380 ms). At the same moment the thread and the dock slide together,
  as one unit, to the side opposite the card's wing and narrow from 620 to 460 px
  (`--dur-dock`, 380 ms, `--ease-in-out`).
- Related cards fade in around it to 50% over `--dur-rel` (360 ms).
- Clicking a related card makes it the centre card: the old one shrinks back into
  the related ring while the new one grows (same timings); the docked unit moves only
  if the new card's wing is on the other side.
- **Show on canvas:** the peek and the thread fade (180 ms), the canvas comes back
  to full (240 ms), and the camera moves to the object (`--dur-cam`) and rings it.
  "Back to chat" reverses it.
- **Ask about it** drops a chip into the docked box (160 ms rise).
- **Close or Esc:** the peek shrinks to 96% and fades (240 ms); the unit slides
  back to the centre (380 ms). A second Esc closes the thread: wings return to their
  objects in reverse (320 ms) and the canvas comes back.

## 6. The live line, Follow, needs you

- **Live line** (when the agent works and the thread is closed): rises 8 px and
  fades in over `--dur-rise` (240 ms). The agent's dot pulses (`--dur-pulse`); the
  running step tick pulses; finished ticks fill at once.
- **Text changes** in the live line crossfade in 160 ms. Nothing slides.
- **Follow, holding:** when the agent makes a lasting change off-screen, the camera
  moves to it (`--dur-cam`) and stays while the change happens.
- **Following to another canvas:** the line reads "Following to Query layer…", a
  ring counts down `--dur-countdown` (3 s, linear) and an edge cue rises at the right
  edge (240 ms). At zero the canvas swaps (§4). **Cancel** stops it and pauses Follow.
- **Any input pauses Follow:** a drag, a scroll, a key, focusing the box. The line
  becomes "Follow paused · Claude Code is in Rust wrapper ›" with Resume (160 ms
  crossfade). Resume moves the camera back to the agent.
- **Needs you:** the live line is replaced by the question card, which rises over
  240 ms with its blue ring already drawn; the cards it concerns rise beside it, 40 ms
  apart. The ring never pulses. Answering: the card fades (160 ms) and the live line
  rises again.
- **Info cards** (no agent, disconnected, refused) rise like the live line. A
  refused write sits above the live line and stays until OK.

## 7. Threads

- **Switcher:** the list rises 8 px from the dock's thread chip and fades in over
  200 ms; it closes over 140 ms.
- **Changing thread:** the thread content crossfades (200 ms); wings fly back to
  their objects and the new thread's wings fly out (§5).
- **Needs you in another thread:** the dock gets the blue ring and the chip names the
  thread. The ring is drawn over 160 ms once and never flashes.
- **A new reply in another thread:** the switcher row gets a count; no toast.
- **Queued question:** the message settles with a quiet "queued" label; "Answer
  now" swaps it for an "interrupts the work" warning (160 ms crossfade).
- **Closing a thread:** the record card rises in the thread; once approved, the
  thread moves to Closed in the switcher (no motion on the canvas until you look).

## 8. Widgets

- **Flyout:** clicking a rail icon always opens its flyout: it rises 8 px and fades
  in over `--dur-flyout` (200 ms) beside the right rail; the icon fills with ink at
  once. Close (×, Esc, the icon again) fades it over 140 ms. Switching widgets
  crossfades the flyout in place.
- **Menus and the @ list** rise 8 px over `--dur-popover` (160 ms).
- **A widget arriving** (built in the chat): the rail opens a slot (160 ms), the
  icon pops in with one overshoot (`--dur-pop`, `--ease-pop`), and a "New widget"
  bubble rises 420 ms later and stays until you open it or 6 s pass. Its first
  overlays fade in on their objects (200 ms) after the icon lands.
- **Task widgets** (Plan, Tests) arrive the same way under the task's name and leave
  with the task: icons fade (160 ms), then the rail closes up (200 ms).
- **Plan ticking:** a finished step's circle fills with ink and pops once (700 ms,
  `--ease-pop`); its row gets the mist background for 2 s. The next step's circle
  starts pulsing.
- **Tests:** a failing test file's red ring is drawn over 400 ms. When it passes,
  the ring fades out over 400 ms and the tag crossfades to "✓ 14 passing". No colour
  arrives for passing.
- **Placing an output:** the new section appears where it belongs with the
  section-in motion (rise 8 px, 240 ms) and the in-focus ink edge; the camera moves
  to it (`--dur-cam`) and rings it; the icon's corner mark fades in (160 ms); the
  flyout footer crossfades to "On canvas · … →".
- **Footer jump:** the camera moves to the placed output with the flyout still open,
  framing it in the space left of the flyout; the output gets the ink ring.
- **Overlays** appear and disappear with a 160 ms fade when the overlay switch is
  flipped or the filter changes.
- **Removing:** the confirm block rises inside the flyout (160 ms). On Remove: the
  flyout fades (140 ms); the placed outputs and overlays fade together (200 ms); the
  sections below close the gap (`--dur-grow`); the icon fades and the rail closes up
  (200 ms). A toast names what went.

## 9. Reduced motion

With `prefers-reduced-motion: reduce` (and the lab's switch):
- Every movement becomes a 1 ms change: positions, scales, camera moves, the dock
  sliding, wings flying, sections growing.
- Opacity changes stay but are capped at 120 ms, so things still don't pop in hard.
- Loops stop: the agent's dot, the running step, the minimap blip. The agent's dot
  is shown solid; the blip becomes a static ring.
- The countdown shows its number without the ring sweeping; Cancel still works.
- Nothing is removed: every state is the same, it just arrives without travel.

## 10. Building it

- **Camera:** one `transform: translate(x, y) scale(z)` on the world element; animate
  it with a CSS transition only for the moves in §1, and remove the transition the
  moment the pointer or wheel takes over.
- **State, not timelines:** each motion is a CSS transition or keyframe triggered by
  a state change (thread open, peek id, chat mode, flyout id, placed, removed). The
  prototype's `CjNav.dc.html` does exactly this; read its keyframes `nvFlyIn`,
  `nvPeekIn`, `nvRelIn`, `nvRise`, `nvPop`, `nvBlip`, `nvAgent`, `nvCd`, `nvMapIn/Out`,
  `nvWorldA/B`.
- **Wings:** give each card `--fx/--fy`, the offset from its slot back to its object
  on screen, and animate from there to 0 with `nvFlyIn`.
- **Docking:** the thread column and the dock share one position style, so they
  can never come apart mid-move.
- **Sections growing:** lay out, then transition `height` and `top`; new objects get
  `nvRise`. Keep the section element mounted so the transition runs.
- **Slow motion for review:** the lab sets `playbackRate = 0.25` on every running
  animation each frame; in the product, multiply durations by `--slow`.
- **Test:** every motion has a lab button; check each at 1×, ¼× and reduced.

| Motion | Token | Value | Easing |
|---|---|---|---|
| Camera move | `--dur-cam` | 380 ms | in-out |
| Layer swap | `--dur-swap` | 300 ms | out |
| Full map open / close | `--dur-map-open` / `--dur-map-close` | 260 / 180 ms | out / in |
| Thread defocus | `--dur-defocus` | 320 ms | out |
| Wing fly-out | `--dur-fly` | 420 ms (460 right) | out |
| Peek in / docking | `--dur-peek` / `--dur-dock` | 380 ms | out / in-out |
| Related cards | `--dur-rel` | 360 ms | out |
| Live line, cards over the canvas | `--dur-rise` | 240 ms | out |
| Flyout / popover | `--dur-flyout` / `--dur-popover` | 200 / 160 ms | out |
| New rail icon | `--dur-pop` | 760 ms | pop |
| Section grows | `--dur-grow` | 420 ms | (.2,.7,.2,1) |
| Object the agent adds | `--dur-arrive` | 420 ms | out |
| Ring after a jump | `--dur-ring` | 1800 ms, fades 240 ms | — |
| Agent dot, running step | `--dur-pulse` | 1600 ms loop | out |
| Minimap blip | `--dur-blip` | 1200 ms loop | out |
| Following to… | `--dur-countdown` | 3000 ms | linear |

### Where the prototype is simpler than this spec
The Motion lab shows the prototype, which skips a few details the product should
have: the ink ring after a jump disappears at once instead of fading; the rail
doesn't open a slot before a new icon pops; the "New widget" bubble doesn't time
out; reduced motion makes opacity changes 1 ms too, instead of capping them at
120 ms; wings return to their objects with a fade, not a flight.
