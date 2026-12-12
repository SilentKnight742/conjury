"""Export one space of a run database as plain files for docs/runs/<name>/.

Reads the SQLite file read-only (it never writes, so it is safe on a database
a server is still using) and writes:

    summary.md   the brief, the agent connection, event counts, the node tree
    outline.md   the questions and answers, the outline and its decision
    refused.md   every refused write: time, code, message, the operations
    gaps.md      the gap log (report_gap)
    thread.md    the chat thread
    events.jsonl every event, one per line

    uv run python scripts/export_run.py --db run.db --space 1 --out ../docs/runs/x

Values stay as stored. Tokens are never in the database (only their hashes),
and the hashes are not exported.
"""

import argparse
import collections
import datetime as dt
import json
import sqlite3
from pathlib import Path


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def stamp(ms: int | None) -> str:
    if ms is None:
        return "-"
    return dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%H:%M:%S")


def offset(ms: int | None, start: int) -> str:
    if ms is None:
        return "-"
    s = (ms - start) // 1000
    return f"+{s // 60}:{s % 60:02d}"


def records(db: sqlite3.Connection, space: int, shape: str) -> list[dict]:
    """Records of one shape (mod.name) as dicts of decoded cells, oldest first."""
    mod, name = shape.split(".", 1)
    rows = db.execute(
        """SELECT r.id, r.node_id, r.created_at FROM records r JOIN shapes s ON s.id = r.shape_id
           WHERE r.space_id = ? AND s.mod = ? AND s.name = ? ORDER BY r.id""",
        (space, mod, name),
    ).fetchall()
    out = []
    for r in rows:
        rec = {"id": r["id"], "node": r["node_id"], "created_at": r["created_at"]}
        for c in db.execute("SELECT slot, value FROM cells WHERE record_id = ?", (r["id"],)):
            rec[c["slot"]] = json.loads(c["value"])
        out.append(rec)
    return out


def op_summary(ops: list[dict]) -> str:
    return ", ".join(o.get("op", "?") for o in ops)


def write_summary(db, space, events, out: Path) -> None:
    start = events[0]["time"]
    end = events[-1]["time"]
    brief = records(db, space, "core.brief")
    lines = ["# Summary", ""]
    if brief:
        b = brief[0]
        lines += [
            f"- Brief: {b.get('text')}",
            f"- Repo field as stored: `{b.get('repo')}`",
        ]
    lines += [
        f"- Events: {len(events)} from {stamp(start)} to {stamp(end)} UTC "
        f"({(end - start) // 60000} min)",
        "",
        "## Agent connections",
        "",
        "| id | label | task | created | last seen | paused | calls | writes | outlines | messages | gaps |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for c in db.execute("SELECT * FROM agent_connections WHERE space_id = ? ORDER BY id", (space,)):
        lines.append(
            f"| {c['id']} | {c['label']} | {c['task_id'] or '-'} | {offset(c['created_at'], start)} "
            f"| {offset(c['last_seen'], start)} | {offset(c['paused_at'], start)} | {c['calls']} "
            f"| {c['writes']} | {c['outlines']} | {c['messages']} | {c['gaps']} |"
        )
    by_actor = collections.Counter((e["actor"], e["status"]) for e in events)
    lines += ["", "## Events by actor", "", "| actor | applied | refused |", "|---|---|---|"]
    for actor in sorted({a for a, _ in by_actor}):
        lines.append(
            f"| {actor} | {by_actor[(actor, 'applied')]} | {by_actor[(actor, 'refused')]} |"
        )
    ops = collections.Counter(
        o.get("op") for e in events if e["status"] == "applied" for o in e["ops"]
    )
    lines += ["", "## Applied operations", "", "| op | count |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in ops.most_common()]
    shapes = db.execute(
        """SELECT s.mod || '.' || s.name AS shape, COUNT(*) AS n FROM records r
           JOIN shapes s ON s.id = r.shape_id WHERE r.space_id = ? GROUP BY shape ORDER BY n DESC""",
        (space,),
    ).fetchall()
    lines += ["", "## Records by shape", "", "| shape | count |", "|---|---|"]
    lines += [f"| {s['shape']} | {s['n']} |" for s in shapes]
    nodes = db.execute(
        "SELECT id, parent_id, title, kind, explored FROM nodes WHERE space_id = ? ORDER BY id",
        (space,),
    ).fetchall()
    kids = collections.defaultdict(list)
    for n in nodes:
        kids[n["parent_id"]].append(n)
    lines += ["", "## Node tree", "", "```"]

    def walk(parent, depth):
        for n in kids[parent]:
            lines.append(f"{'  ' * depth}{n['title']}  ({n['kind']}, {n['explored']}, #{n['id']})")
            walk(n["id"], depth + 1)

    walk(None, 0)
    lines += [
        "```",
        "",
        "## Timeline",
        "",
        "| # | at | actor | status | operations |",
        "|---|---|---|---|---|",
    ]
    for e in events:
        lines.append(
            f"| {e['id']} | {offset(e['time'], start)} | {e['actor']} | {e['status']} "
            f"| {op_summary(e['ops'])} |"
        )
    (out / "summary.md").write_text("\n".join(lines) + "\n")


def write_outline(db, space, events, out: Path) -> None:
    start = events[0]["time"]
    lines = ["# Questions, outline and decision", "", "## Questions", ""]
    for q in records(db, space, "core.question"):
        lines += [
            f"### {q.get('text')}",
            "",
            f"- Why: {q.get('why')}",
            f"- Choices: {'; '.join((q.get('choices') or '').splitlines())}",
            f"- Answer: **{q.get('answer')}**",
            "",
        ]
    items = records(db, space, "core.outline_item")
    for o in records(db, space, "core.outline"):
        lines += [
            f"## Outline #{o['id']} ({o.get('kind')}): {o.get('status')}",
            "",
            f"Proposed at {offset(o['created_at'], start)}.",
            "",
        ]
        if o.get("note"):
            lines += [f"Note on the whole outline: {o['note']}", ""]
        lines += ["| # | item | status | note | reason |", "|---|---|---|---|---|"]
        for it in sorted(items, key=lambda i: i.get("position") or 0):
            lines.append(
                f"| {it.get('position')} | {it.get('title')} | {it.get('status')} "
                f"| {it.get('note') or ''} | {it.get('reason')} |"
            )
        left = o.get("left_out")
        if left:
            left = json.loads(left) if isinstance(left, str) else left
            lines += ["", "Left out:", ""]
            lines += [f"- {x.get('title')}: {x.get('reason')}" for x in left]
        lines.append("")
    (out / "outline.md").write_text("\n".join(lines))


def write_refused(events, out: Path) -> None:
    start = events[0]["time"]
    refused = [e for e in events if e["status"] == "refused"]
    lines = ["# Refused writes", "", f"{len(refused)} refused events.", ""]
    counts = collections.Counter(e["refusal"].get("code") for e in refused)
    lines += ["| code | count |", "|---|---|"] + [f"| {k} | {v} |" for k, v in counts.most_common()]
    lines.append("")
    for e in refused:
        r = e["refusal"]
        lines += [
            f"## Event {e['id']} at {offset(e['time'], start)} ({e['actor']})",
            "",
            f"- Code: `{r.get('code')}` (operation {r.get('index')})",
            f"- Message: {r.get('message')}",
            "",
            "```json",
            json.dumps(e["ops"], indent=1, ensure_ascii=False),
            "```",
            "",
        ]
    (out / "refused.md").write_text("\n".join(lines))


def write_gaps(db, space, events, out: Path) -> None:
    start = events[0]["time"]
    gaps = records(db, space, "core.gap")
    lines = ["# Gap log", ""]
    if not gaps:
        lines.append("No gaps were reported (report_gap was never called).")
    for g in gaps:
        lines += [f"## Gap #{g['id']} at {offset(g['created_at'], start)}", ""]
        lines += [f"- {k}: {v}" for k, v in g.items() if k not in {"id", "created_at"}]
        lines.append("")
    (out / "gaps.md").write_text("\n".join(lines) + "\n")


def write_thread(db, space, events, out: Path) -> None:
    start = events[0]["time"]
    lines = ["# Chat thread", ""]
    for m in records(db, space, "core.message"):
        reply = f" (reply to #{m['reply_to']})" if m.get("reply_to") else ""
        lines += [f"**#{m['id']} {m.get('kind')}** at {offset(m['created_at'], start)}{reply}", ""]
        lines += [f"> {line}" for line in (m.get("text") or "").splitlines()] + [""]
    (out / "thread.md").write_text("\n".join(lines))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--space", type=int, default=1)
    p.add_argument("--out", required=True)
    args = p.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    db = connect(args.db)
    events = []
    for e in db.execute("SELECT * FROM events WHERE space_id = ? ORDER BY id", (args.space,)):
        events.append(
            {
                "id": e["id"],
                "time": e["time"],
                "actor": e["actor"],
                "on_behalf_of": e["on_behalf_of"],
                "cause_id": e["cause_id"],
                "status": e["status"],
                "tainted": bool(e["tainted"]),
                "ops": json.loads(e["operations"]),
                "refusal": json.loads(e["refusal"]) if e["refusal"] else None,
            }
        )
    if not events:
        raise SystemExit(f"space {args.space} has no events")
    with (out / "events.jsonl").open("w") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    write_summary(db, args.space, events, out)
    write_outline(db, args.space, events, out)
    write_refused(events, out)
    write_gaps(db, args.space, events, out)
    write_thread(db, args.space, events, out)
    print(f"{len(events)} events -> {out}")


if __name__ == "__main__":
    main()
