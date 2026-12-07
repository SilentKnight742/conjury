# Test case: lumen (fictional)

The reference case for the code mod: design mockups, fixtures, the scripted
run and tests. The repo and people are made up. The real run uses a real repo
that Apoorv and Claude pick after the build.

## The repo
`lumen-db/lumen`: a mid-size embedded database written in Rust, with Python,
Node and Go bindings. About 180 open issues, 40 open PRs, 60 contributors.
CONTRIBUTING.md: sign commits with `-s`, run `make test-python` for binding
changes, one issue per PR, comment on an issue before starting work on it.

## The brief (the first thing the person types)
> I'm new to lumen. Map it so I can understand how it works. I know Python
> well and a bit of Rust.

The agent may ask up to three short questions (for example "Go deep into the
bindings first, since you know Python?").

## The layers the agent maps (wide and shallow first)
- **lumen** (repo). Canvas: what lumen is, how the areas fit together, how
  to build and run it.
  - **Storage engine** (area: pages, WAL, compaction; Rust, large, busy)
  - **Query layer** (area: parser → planner → executor; Rust, busy)
  - **Python bindings** (area; Rust via PyO3 + Python, small)
    - **Python API** (part): `lumen/__init__.py`, `lumen/cursor.pyi`
    - **Rust wrapper** (part): `src/connection.rs`, `src/cursor.rs`,
      `src/types.rs`
    - **Tests** (part): `tests/python/test_cursor.py`
    - **Build** (part): `pyproject.toml`
  - **Node bindings**, **Go bindings** (areas; small, quiet)
  - **Docs** (area)
  - **Tooling and CI** (area; internal)
- Connections at the root: a program using lumen → each binding → Query
  layer (calls) → Storage engine (reads, writes). In Python bindings:
  Python API → Rust wrapper (PyO3) → Query layer (outside); Tests → Python
  API (checks). In Rust wrapper: connection.rs → cursor.rs (creates),
  cursor.rs → types.rs (uses).
- Fog: everything is lightly mapped except where the person has gone.

## Widgets by layer (defaults; more on request)
- Repo: Overview, Search, Navigator, Activity.
- Area: Area guide, Call path, Search here.
- File: File view, Explainer, History.
- Universal: Gather, Packages and docs (concept).

## Then: "I want to contribute"
The person asks the agent in chat. The agent adds an **Issues** widget
(issues matched to the brief, each shown with the code it touches) and,
once one is chosen, task widgets (**Plan**, **Tests**, **Explainer**).
- The chosen issue: **#431 "Python: `Cursor.fetchmany()` ignores the `size`
  argument"** (`bindings/python`, `good first issue`, 9 days old). Maintainer
  @tkade: "Probably in the PyO3 wrapper; a test in
  `tests/python/test_cursor.py` would be great."
- Gather for #431: `cursor.pyi` (signature) → `cursor.rs` ~line 140 (the
  bug) → the query layer's `executor.rs` (fetch; lightly mapped) →
  `test_cursor.py` (checks only the default), in call order.
- Related: PR #402 (merged, added `fetchall`, same file, a pattern to copy).
- Plan: claim the issue with a comment (you); reproduce; failing test; fix;
  `make test-python`; update the stub if needed; sign off, push and open the
  PR (you).

## Working on it
Claude Code works in the person's fork. Conjury shows each change as a live
read-only diff (line 142 `let n = self.arraysize;` becomes
`let n = size.unwrap_or(self.arraysize);` plus `if n == 0 { return Ok(rows); }`),
the new test failing (got 100 rows, expected 2) and then passing, and one
explanation per change. An edit outside the task's files needs approval.
The person reviews the full diff before the commit, and pushes and opens the
PR themselves. Conjury never writes to GitHub.

## Attention (what nodes show)
- needs you: @tkade replied on #431 (once the person has taken it).
- changed: `cursor.rs` changed on main yesterday; PR #402's file edited.
- busy: Storage engine and Query layer (recent commits).
- agent: "editing cursor.rs" while the agent works.
- Everything else quiet.
