# Undesigned screens and differences from the design

Screens built without a design (from the kit, following `rules.md`) are
listed here with a screenshot and where they appear. Places where the build
departs from the designed screens are listed too, with the reason.

Screenshots are in `docs/screenshots/g3/`. They come from a scripted run
through Conjury's real MCP tools (`backend/scripts/demo_lumen.py`), not from a
real agent.

## Undesigned screens

### Home: your spaces (`u-home.png`)
Route `/`. The list of your spaces, newest first, and "New space". Built
from the panel, list rows and primary button.

### Connections on the connect card (`01-connect-token.png`)
Screen 01, right card. Under Status, every live connection of this space,
with "Remove". Removing one revokes its grant (an event) and its token
stops working at once. The card also says that the token is shown once and
that Claude Code keeps it in plain text in its config. Token text is masked
in the screenshots.

### Delete requests (`u-delete-request.png`)
On the space canvas, top right. An agent cannot delete; it asks with
`request_delete`. The card lists each request: what would go, why (with the
reason's mark and source), "Keep it" and "Delete". Delete is the only red
button in the app (`--sev-act-text`), because it is the one irreversible
action.

### Table view (`u-table-view.png`)
Inside a node, a widget with view `table`. Columns are the field map's parts
in use (meta, main, sub, badge), or the first five slots with values. Rows
open the record window.

### Metric view (`09-ask-for-more-approved.png`, "Plan steps done")
A widget with view `metric`: one number. "n of m done" when the records have
a done slot, else a count.

### Error states (no screenshot)
A space or node that cannot be opened shows a panel with the error and "All
spaces". A failed write shows a red error line under the control that made
it (never a colour on the control itself).

## Differences from the design

### Connect an agent (screen 01)
Decided in G2; built in G3.
- **Port and host.** The design shows `http://localhost:4317/mcp`. Conjury
  serves MCP on the API's own port, `http://127.0.0.1:8000/mcp`: 4317 is the
  OpenTelemetry collector's (OTLP gRPC) port, and the server binds to
  `127.0.0.1` only.
- **The command carries a token.** Each connection belongs to one space and
  has its own token, shown once:

  ```
  claude mcp add --transport http conjury http://127.0.0.1:8000/mcp \
    --header "Authorization: Bearer cj_…"
  ```
- **Order.** A connection needs a space, so the brief is written first and
  "Create the space" makes the space and its first connection; the connect
  card then shows the command. "Send to Claude Code" is gone: the agent reads
  the brief with `get_brief` as soon as it connects.

### Questions (screen 02)
No "Read so far: … 14 files" line. Conjury does not see the agent's reads of
GitHub (they go to GitHub's MCP server), so it says only that nothing is
written yet.

### Outline (screen 03)
After "Approve", the space goes straight to the canvas with the approved
nodes as dashed cards; there is no dark "Approved at 14:02" bar with Undo on
the outline panel. Undo was deferred.

### Live build (screen 04)
No "Replay build", no counts ticking up and no "Built by Claude Code in 3 min
37 s" line (cut for time). A quiet card shows its counts while the build runs
("5 issues") and its title only once it is done.

### The space's summary is the top bar's subtitle (screens 04-06)
There is no root card "lumen, in three lines" on the canvas. The space's
summary (the `lines` of the repository record in the root node) is the top
bar's subtitle instead, on one line under the breadcrumb, with its source
and mark; the full text is in its tooltip. The canvas is left to the nodes.

### Activity: Conjury's rows are made in the browser
Attention is computed when it is read, not stored as events. The Cj rows in
Activity ("Raised watch on Candidate issues") are made in the browser when a
node's attention changes while you watch. They are not events, are not in
the event inspector, and do not survive a reload.

### Inside My issue (screen 07)
The issue card has no "Discussion, in short · 4 comments" label: the card
shows the record's summary lines as they are.

### Working on it (screen 08)
A plan step has no "running" state (the pulsing dot in its box): the agent's
"Running make test-python" is an action line in the chat and Activity.

### Agent disconnected mid-build (screen 10d)
The toast has no "Copy the reconnect command": the token is shown once, so
there is no command to copy. It says to restart Claude Code (its connection
is still configured) and offers "New connection" and "Keep what is here".

### Write refused (screen 10e)
"Ask for it" sends a message in the root chat asking the agent to propose
the node as an outline addition; the addition then comes back for approval
as in screen 09.
