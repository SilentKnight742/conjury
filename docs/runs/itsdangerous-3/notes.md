# itsdangerous run 3: notes

The run in the README's GIF (2026-12-13/14), after playbook v3 (always ask
about scope). Same brief and repo as runs 1 and 2, typed the same way
(`pallets/itsdangerous`), on a new, empty database. Apoorv ran Claude Code
(mapping session); Claude drove the app in a recorded browser and gave the
person's answers and approvals as Apoorv directed.

## What is in this folder

| file | what |
|---|---|
| `summary.md`, `outline.md`, `refused.md`, `gaps.md`, `thread.md`, `events.jsonl` | from `export_run.py` (147 events) |
| `mapping-session.jsonl` | the mapping session's Claude Code transcript (checked for tokens: none) |
| `mapping-tool-calls.md` | every tool call (176; 155 to Conjury), errors: none |
| `screenshots/` | each step as it happened |
| `gif-cut.log` | the times (seconds into the recording) the GIF was cut from |
| `video/` | the full recording (git-ignored; kept locally) |

The GIF is `docs/media/conjury-run.gif`: ten segments of the recording, the
brief, questions and outline at 2–2.5×, the build at 4×, going in, the
question and the answer at 1×.

## The run

- **Questions.** Two, before anything was proposed: "Which parts of the repo
  should I map?" (answered *Library plus tests*) and "What do you want from
  it?" (answered *Contribute or fix an issue*, the closest choice to
  "understand the internals / contribute").
- **Outline.** Five areas (Signing, Timed signing, Serializers, Encoding and
  errors, Tests). The scope answer left Docs and Build and CI out, and the
  outline says so in its left-out list. Five areas, so none was removed; the
  note "Show how max_age is checked and what SignatureExpired tells you." went
  on Timed signing, and was answered on that canvas.
- **Build.** 5 of 5 areas, Follow on: the camera followed the agent from layer
  to layer, and no node was entered but the one the person entered.
- **Into Signing, and the question.** Going into Signing mapped its next layer
  (3 parts). "How does key rotation work here?" was answered in 9 s, citing
  two objects (an explanation of key rotation and salts, and the
  `verify_signature` step); only those two flew out as cards.
- **Refused writes: 0** of 147 events.

## Findings

1. **The session stopped mid-run, not because of Conjury.** After the build,
   Claude Code hit its usage limit (16:37 UTC) and ended its turn; it came
   back when the limit reset (18:11), took the waiting `entered` item, mapped
   Signing and answered. Conjury showed "No agent connected" meanwhile and
   kept the visit; nothing was lost. The GIF cuts this gap out.
2. **Citation markers.** The answer wrote "(1, 2)" instead of "[1] [2]", so
   the reply's text shows no numbered markers (the cards still fly out). The
   playbook said to name refs by number; it now gives the exact `[1]` form.
3. While waiting, Claude Code ran `wait_for_user` as a background MCP task
   with 50 s timeouts instead of 240 s; the session still paused on time.
