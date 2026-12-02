# Test case: lumen, a first open-source contribution (fictional)

The reference case for the first slice: design mockups, fixtures, tests. The
repo and people are made up. The real run uses a real repo that Apoorv and
Claude pick after the build.

## The repo
`lumen-db/lumen`: a mid-size embedded database written in Rust, with Python,
Node and Go bindings. About 180 open issues, 40 open PRs, 60 contributors.
Top-level folders: `engine/` (storage: pages, WAL, compaction), `query/`
(parser, planner, executor), `bindings/python`, `bindings/node`,
`bindings/go`, `tools/`, `docs/`. Has a CONTRIBUTING.md (sign commits with
`-s`, run `make test-python` for binding changes, one issue per PR, comment on
an issue before starting work on it).

## The user and the brief (the first thing they type)
> I want to make my first contribution to lumen. I know Python well and a bit
> of Rust. Find me something I can finish in a weekend, ideally in the Python
> bindings or the docs, and help me understand the code around it.

The agent may ask up to three short questions first, for example: "Docs-only
fixes count?" (yes), "OK with touching Rust in the binding layer?" (a little).

## The outline the agent proposes (approved before anything is built)
Only what the brief needs. Nothing about compaction, releases, CI history or
the community, because the brief does not ask for it.
- **lumen** (root): what the repo is, in three lines.
  - **Getting started**: how to build and test the Python bindings; the
    contribution rules that apply (sign-off, test command, comment first).
  - **Python bindings**: the area the brief points at, its main files and how
    they map to the Rust core.
  - **Candidate issues**: five issues ranked for this person, each with why it
    fits (label, size, no assignee, no open PR, recent maintainer activity).
  - **My issue** (created once the user picks one): #431.

## The chosen issue
**#431 "Python: `Cursor.fetchmany()` ignores the `size` argument"**, labels
`bindings/python`, `good first issue`. Opened 9 days ago; a maintainer (@tkade)
replied: "Probably in the PyO3 wrapper; a test in `tests/python/test_cursor.py`
would be great."
Inside the **My issue** node:
- The issue and a short summary of the discussion.
- Code map: `bindings/python/src/cursor.rs` (`fetchmany`, line ~140),
  `bindings/python/lumen/cursor.pyi` (type stub), `tests/python/test_cursor.py`.
- Related: PR #402 (merged, added `fetchall`, same file, a good pattern to
  copy); issue #388 (`arraysize` default, closed).
- Plan (checklist): comment on the issue to claim it; reproduce; write a
  failing test; fix; run `make test-python`; update the type stub; sign off
  and open the PR.
- Notes (the user's own).

## Attention, from the contributor's point of view
- **needs you (blue)**: the maintainer replied on #431 two hours ago.
- **watch (amber)**: on Candidate issues, someone opened a PR for #377 an hour
  ago (no longer a good pick).
- **watch (amber)**: Getting started: commits must be signed off.
- **changed (gray)**: PR #402's file was edited on main yesterday.
- Everything else quiet.

## Working on the issue
The user works in their own fork on their machine with Claude Code, which is
connected to Conjury. Claude Code reads the My issue node for context, ticks
plan steps and adds notes through Conjury's tools as work progresses. Anything
that leaves the user's machine (commenting on the issue, pushing, opening the
PR) is done by the user, or by Claude Code only after the user confirms.
Conjury itself never writes to GitHub.
