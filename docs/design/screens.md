# Conjury screens

Every screen and state, in the order of the design canvas. Each entry names its
PNG in `screens/` (2× pixels; the kit and the anatomy board are 1× because they are
2960 px wide) and its source in `html/`. All frames are one component,
`html/CjNav.dc.html`; each `*.dc.html` board only sets its props.

## The component and its props

`CjNav` is the whole app at one moment. Props (all optional):

| Prop | Values | What it sets |
|---|---|---|
| `canvas` | `root`, `python`, `storage`, `go` (not read yet), `empty` | the layer you are at |
| `cam` | `arrive`, `mid`, `far`, `work`, `ci`, `follow`, `task`, `tmp`, `wiss`, `wplaced`, `wci`, `rec`, `hist`, `goland`, `emptyland` … | where the camera starts |
| `chat` | `idle`, `writing`, `thread`, `working`, `follow`, `followTo`, `followPaused`, `needs` | the chat’s mode |
| `needsk` | `decide` (default), `review`, `outside` | which question the needs-you card asks |
| `agent` | `on` (default), `none`, `lost`, `refused` | the agent’s connection |
| `wdg` | `issues`, `issuesPlaced`, `ci`, `build`, `built`, `nope`, `testsRed`, `testsPass`, `expl`, `remove`, `takeIssues`, `diffRed`, `diffPass`, `diffSized`, `handoff` | which widget moment is shown |
| `flow` | `1`–`14` | a step of the thread flow (with its Back / Next bar) |
| `peek` | `cursor`, `test` | a card peeked in the centre |
| `map` | `canvas`, `map` | the full map, open on a tab |
| `write` | `at` | writing with chips and the @ list open |
| `width`, `height` | px | frame size (default 1440 × 900) |
| `lab` | `1` | shows the Motion lab panel |

Everything is live: buttons work, Esc goes back, and the state you reach is the
same state a prop would set.

## Widgets at work · tool, flyout, canvas, overlays

### W1Issues

`screens/01-widgets-W1Issues.png` · `html/W1Issues.dc.html` · props: `canvas="root" cam="wiss" wdg="issues"`

1 · Issues, asked at the root: its flyout list, tags on files, counts on map nodes. Not placed yet

### W1Placed

`screens/02-widgets-W1Placed.png` · `html/W1Placed.dc.html` · props: `canvas="root" cam="wplaced" wdg="issuesPlaced"`

1b · “Place on canvas”: the 6 issues become a lasting board in a section; the rail icon gets its placed mark

### W2CI

`screens/03-widgets-W2CI.png` · `html/W2CI.dc.html` · props: `canvas="root" cam="wci" wdg="ci"`

2 · CI, asked at the root: one lasting object with the latest runs and the failing one, live. The icon opens the flyout; its footer jumps to the object

### W5Reply

`screens/04-widgets-W5Reply.png` · `html/W5Reply.dc.html` · props: `canvas="python" cam="work" chat="thread" wdg="build"`

5 · Asked in chat: “track open PRs that touch cursor.rs”. The reply, built from tested blocks; the icon pops onto the rail

### W5Output

`screens/05-widgets-W5Output.png` · `html/W5Output.dc.html` · props: `canvas="python" cam="work" wdg="built"`

5b · Its first output: the flyout with 2 open PRs, and a tag on cursor.rs

### W5Nope

`screens/06-widgets-W5Nope.png` · `html/W5Nope.dc.html` · props: `canvas="python" cam="work" chat="thread" wdg="nope"`

5c · No tested block for it: “Not possible yet”, with what it can do instead

### W3Red

`screens/07-widgets-W3Red.png` · `html/W3Red.dc.html` · props: `canvas="python" cam="work" chat="working" wdg="testsRed"`

3 · Plan and Tests during #431: the task adds two widgets (they show wherever the task is active). The new test fails: test_cursor.py gets a red ring

### W3Pass

`screens/08-widgets-W3Pass.png` · `html/W3Pass.dc.html` · props: `canvas="python" cam="work" chat="working" wdg="testsPass"`

3b · Step 4 ticks in the Plan flyout; the tests pass and test_cursor.py goes quiet: an ink ✓, no ring, no badge

### W4Explain

`screens/09-widgets-W4Explain.png` · `html/W4Explain.dc.html` · props: `canvas="python" cam="tmp" wdg="expl"`

4 · Explainer on cursor.rs: entries in the flyout, numbered marks on the lines. cursor.rs opens as a temporary section in focus

### W6Remove

`screens/10-widgets-W6Remove.png` · `html/W6Remove.dc.html` · props: `canvas="root" cam="wplaced" wdg="remove"`

6b · Removing a widget: the ⋯ menu asks first and lists what goes with it

### W6Anatomy

`screens/11-widgets-W6Anatomy.png` · `html/W6Anatomy.dc.html`

6 · Anatomy of a widget: icon states, flyout, the three places output goes, removal

## Chat · dock, thread, live line

### C1Idle

`screens/12-chat-C1Idle.png` · `html/C1Idle.dc.html` · props: `canvas="python" cam="arrive" chat="idle"`

1 · Idle: dock with thread chip, scope chip, / to type

### C2Thread

`screens/13-chat-C2Thread.png` · `html/C2Thread.dc.html` · props: `canvas="python" cam="mid" chat="thread" hov="cursor"`

2 · Thread open: full defocus; what the thread refers to flies out into numbered wings (hover pairs a marker with its card)

### C2PeekLeft

`screens/14-chat-C2PeekLeft.png` · `html/C2PeekLeft.dc.html` · props: `canvas="python" cam="mid" chat="thread" peek="test"`

2b · Peek a left-wing card (7 · test_cursor.py): the thread docks right; related cards around it in low focus

### C2PeekRight

`screens/15-chat-C2PeekRight.png` · `html/C2PeekRight.dc.html` · props: `canvas="python" cam="mid" chat="thread" peek="cursor"`

2c · Peek a right-wing card (2 · cursor.rs): the thread docks left

### C3Working

`screens/16-chat-C3Working.png` · `html/C3Working.dc.html` · props: `canvas="python" cam="ci" chat="working"`

3 · Agent working, not following: the live line names where the agent is (in Rust wrapper ›); the minimap blips where it acts, though cursor.rs is off-screen

### C3Follow

`screens/17-chat-C3Follow.png` · `html/C3Follow.dc.html` · props: `canvas="python" cam="follow" chat="follow"`

3b · Following: the camera holds on the change; the live line says Following

### C3FollowTo

`screens/18-chat-C3FollowTo.png` · `html/C3FollowTo.dc.html` · props: `canvas="python" cam="follow" chat="followTo"`

3c · “Following to Query layer…”: a countdown with Cancel, and an edge cue naming where it goes

### C3FollowPaused

`screens/19-chat-C3FollowPaused.png` · `html/C3FollowPaused.dc.html` · props: `canvas="python" cam="ci" chat="followPaused"`

3d · Any input pauses Follow: “Follow paused · Resume”; the live line names where the agent is, and the minimap blips it

### TFlow

`screens/20-chat-TFlow.png` · `html/TFlow.dc.html` · props: `flow="1"`

Thread flow · 10 steps (14 screens): Back / Next, or ← →. Buttons inside work too (Approve plan, “#431 needs you”, Approve and close).

Its 14 steps, one PNG each:

- `20-chat-TFlow-step01.png` · step 1 · General thread, at the root. “I want to contribute” → the agent adds the Issues widget and says so in a result line. Every message carries a small layer tag.
- `20-chat-TFlow-step02.png` · step 2 · Same General thread, now in Python bindings: moving layers didn’t change the thread, only the tags. “Take #431” starts a task thread of its own.
- `20-chat-TFlow-step03.png` · step 3 · The dock switches to #431 fetchmany, opened automatically. The plan is proposed here: approve it.
- `20-chat-TFlow-step04.png` · step 4 · The agent works: the thread folds into the live line, and the work shows on the canvas.
- `20-chat-TFlow-step05.png` · step 5a · You go to Storage engine and open the dock’s switcher: open threads first, closed after, + New thread. Pick General.
- `20-chat-TFlow-step06.png` · step 5b · In General you ask about the WAL. #431 is mid-task, so the question is queued; “Answer now” would interrupt the work.
- `20-chat-TFlow-step07.png` · step 6 · The agent needs you in #431 while you’re in General: the dock gets a blue ring naming the thread. It never flashes. One click takes you there.
- `20-chat-TFlow-step08.png` · step 7a · You answer in #431. Meanwhile the agent answered the WAL question in General, where it was asked (“General · 1 new reply”).
- `20-chat-TFlow-step09.png` · step 7b · Back in General: the WAL answer sits under its question. Each reply goes to the thread its question came from.
- `20-chat-TFlow-step10.png` · step 8 · Task done. The agent proposes the task record: asked, decided and why, changed, learned, still open. Nothing is kept until you approve or edit it.
- `20-chat-TFlow-step11.png` · step 9a · #431 is closed. Its record appears in cursor.rs’s History (“Changed in #431 →”), as a note on Notes and as a decision; Rust wrapper shows a thread badge.
- `20-chat-TFlow-step12.png` · step 9b · The record is filed as real objects: a note on Notes and a decision record in a new Decisions section. Both say “from #431 →” and open the record.
- `20-chat-TFlow-step13.png` · step 9c · In the dock’s switcher, #431 is listed under Closed with its record, still searchable. Open threads come first.
- `20-chat-TFlow-step14.png` · step 10 · Weeks later, a follow-up starts a new thread linked to #431 and its record. Closed threads are never reopened.
### C4Writing

`screens/21-chat-C4Writing.png` · `html/C4Writing.dc.html` · props: `canvas="python" cam="work" chat="writing" write="at"`

4 · Writing with attachments: click objects (they get an ink ring) or type @ to find one; each becomes a chip above the text box

### C5Needs

`screens/22-chat-C5Needs.png` · `html/C5Needs.dc.html` · props: `canvas="python" cam="work" chat="needs"`

5 · Needs you: the live line becomes the question, ringed blue (never flashing), with the cards it concerns beside it

## Task #431 and states · on the current frame

### K1Take

`screens/23-task-K1Take.png` · `html/K1Take.dc.html` · props: `canvas="python" cam="work" wdg="takeIssues"`

1 · Taking #431: the Issues flyout shows it with “Take #431”. Taking it opens the task thread with a plan to approve (Thread flow · step 3)

### K2DiffRed

`screens/24-task-K2DiffRed.png` · `html/K2DiffRed.dc.html` · props: `canvas="python" cam="task" chat="working" wdg="diffRed"`

2 · Live diff, tests failing: Claude Code adds the new test and its first run to “#431 · changes”; test_cursor.py turns red

### K3DiffPass

`screens/25-task-K3DiffPass.png` · `html/K3DiffPass.dc.html` · props: `canvas="python" cam="task" chat="working" wdg="diffPass"`

2b · Tests passing: the cursor.rs diff arrives, the section grows to fit it, the run goes quiet (ink ✓)

### K4Sized

`screens/26-task-K4Sized.png` · `html/K4Sized.dc.html` · props: `canvas="python" cam="task" chat="working" wdg="diffSized"`

2c · Same moment, but you sized the section: it keeps its size; what was added folds into “+1 from Claude Code · Grow to fit”

### K5Review

`screens/27-task-K5Review.png` · `html/K5Review.dc.html` · props: `canvas="python" cam="task" chat="needs" needsk="review"`

3 · Review before commit: the question card, ringed blue, with both diffs beside it. Nothing is committed until you approve

### K6Handoff

`screens/28-task-K6Handoff.png` · `html/K6Handoff.dc.html` · props: `canvas="python" cam="task" chat="thread" wdg="handoff"`

4 · Handoff: committed in your fork; pushing and the PR are yours (commands and PR text to copy)

### K7Outside

`screens/29-task-K7Outside.png` · `html/K7Outside.dc.html` · props: `canvas="python" cam="task" chat="needs" needsk="outside"`

5 · An edit outside the task: Claude Code asks before touching connection.rs, with the proposed change and the plan beside it

### S1NoAgent

`screens/30-task-S1NoAgent.png` · `html/S1NoAgent.dc.html` · props: `canvas="python" cam="arrive" agent="none"`

6a · No agent connected: everything reads; asking and taking are off until Claude Code is connected

### S2Lost

`screens/31-task-S2Lost.png` · `html/S2Lost.dc.html` · props: `canvas="python" cam="work" chat="working" agent="lost"`

6b · Disconnected mid-build: the live line becomes a card; the edits so far are in your fork; Reconnect goes on from step 4

### S3Refused

`screens/32-task-S3Refused.png` · `html/S3Refused.dc.html` · props: `canvas="python" cam="work" chat="working" agent="refused"`

6c · A refused write: Claude Code tried to push to GitHub; Conjury refused, nothing was sent, the task goes on

### S4Empty

`screens/33-task-S4Empty.png` · `html/S4Empty.dc.html` · props: `canvas="empty" cam="emptyland"`

6d · An empty node: only the landing card, saying why, and what to do

### S5Fog

`screens/34-task-S5Fog.png` · `html/S5Fog.dc.html` · props: `canvas="go" cam="goland"`

6e · A fogged layer: Go bindings isn’t read yet; sections are outlines until you read it

### S6Narrow

`screens/35-task-S6Narrow.png` · `html/S6Narrow.dc.html` · props: `canvas="python" cam="work" chat="working" width="1280" height="800"`

6f · Laptop width, 1280 × 800: same frame, the dock and live line stay 620 wide

## Navigation · canvas, minimap, map

### N1Root

`screens/36-nav-N1Root.png` · `html/N1Root.dc.html` · props: `canvas="root" cam="arrive"`

1 · Root: you arrive at the landing card beside the MAP. Drag empty canvas or scroll to pan, Ctrl/⌘-scroll or pinch to zoom, Shift-drag to select

### N1RootFar

`screens/37-nav-N1RootFar.png` · `html/N1RootFar.dc.html` · props: `canvas="root" cam="far"`

1b · Root zoomed all the way out: same rendering as at 100%

### N2Py

`screens/38-nav-N2Py.png` · `html/N2Py.dc.html` · props: `canvas="python" cam="arrive"`

2 · Python bindings: landing card, and its 4 parts on the canvas next to what they touch (hover one)

### N2PyMid

`screens/39-nav-N2PyMid.png` · `html/N2PyMid.dc.html` · props: `canvas="python" cam="mid"`

2b · Python bindings at 50%: 51 objects, crowded

### N2PyFar

`screens/40-nav-N2PyFar.png` · `html/N2PyFar.dc.html` · props: `canvas="python" cam="far"`

2c · Python bindings at minimum zoom: the canvas looks the same, only smaller

### N3MmWhole

`screens/41-nav-N3MmWhole.png` · `html/N3MmWhole.dc.html` · props: `canvas="python" cam="wrap" mmz="out"`

3a · Minimap zoomed all the way out: a silhouette, no text (hover for names)

### N3MmHalf

`screens/42-nav-N3MmHalf.png` · `html/N3MmHalf.dc.html` · props: `canvas="python" cam="wrap" mmz="small"`

3b · Minimap, small zoom: same silhouette

### N3MmNear

`screens/43-nav-N3MmNear.png` · `html/N3MmNear.dc.html` · props: `canvas="python" cam="wrap" mmz="medium"`

3c · Minimap, medium zoom: same silhouette

### N4MapCanvas

`screens/44-nav-N4MapCanvas.png` · `html/N4MapCanvas.dc.html` · props: `canvas="python" cam="arrive" map="canvas"`

4 · Full map · Canvas tab: the minimap’s silhouette, large; only headings and alerts. Click a ◆ to open its level

### N5MapMap

`screens/45-nav-N5MapMap.png` · `html/N5MapMap.dc.html` · props: `canvas="python" cam="arrive" map="map" ask="yes"`

5 · Full map · Map tab: click a node or the breadcrumb to change level; Esc or click outside returns; Go to canvas opens that level

### N5RootMap

`screens/46-nav-N5RootMap.png` · `html/N5RootMap.dc.html` · props: `canvas="root" cam="arrive" map="map"`

5b · Full map · Map tab at the root (click Python bindings to open its level)

## Motion

### MotionLab

`screens/47-motion-MotionLab.png` · `html/MotionLab.dc.html` · props: `canvas="root" cam="arrive" lab="1"`

Motion lab on the current frame: each button replays one motion from a clean start. 1× / ¼×, reduced motion

## Kit

### CjKit

`screens/48-kit-CjKit.png` · `html/CjKit.dc.html`

Kit: colour and signals, type, objects, sections, chat and the agent, widgets

