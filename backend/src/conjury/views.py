"""Read models for the live UI (G3): one call per canvas, a space's status
for the header pill, a record's history, and the live event stream.

All of them read through the same permission checks as the kernel's reads.
"""

import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import anyio

from .agent import Connections, Desk
from .agent import shapes as S
from .attention import node_attention, record_signals, subtree_signals
from .http import sse
from .kernel import Store
from .kernel import ops as O
from .kernel.query import run_query
from .kernel.store import NotFound

STREAM_POLL_S = 0.5
HEARTBEAT_S = 15


def _labels(store: Store, key: str) -> dict[str, str]:
    name = key.split(".", 1)[1].replace("_", " ")
    return store.shape_labels.get(key, {"one": name, "many": name + "s"})


def _counts(store: Store, node_id: int) -> list[dict]:
    rows = store._all(
        """SELECT s.mod || '.' || s.name AS k, COUNT(*) AS n FROM records r
           JOIN shapes s ON s.id = r.shape_id WHERE r.node_id = ?
           GROUP BY k ORDER BY MIN(r.id)""",
        (node_id,),
    )
    out = []
    for r in rows:
        if r["k"] in store.hidden_shapes or r["k"] == "core.brief":
            continue
        item = {"shape": r["k"], "n": r["n"], **_labels(store, r["k"])}
        done = store._one(
            """SELECT COUNT(*) AS n FROM cells c JOIN records r ON r.id = c.record_id
               JOIN shapes s ON s.id = r.shape_id
               WHERE r.node_id = ? AND s.mod || '.' || s.name = ? AND c.slot = 'done'
                 AND c.value = 'true'""",
            (node_id, r["k"]),
        )["n"]
        has_done = store._one(
            """SELECT 1 FROM cells c JOIN records r ON r.id = c.record_id
               JOIN shapes s ON s.id = r.shape_id
               WHERE r.node_id = ? AND s.mod || '.' || s.name = ? AND c.slot = 'done' LIMIT 1""",
            (node_id, r["k"]),
        )
        if has_done:
            item["done"] = done
        out.append(item)
    return out


def _who(store: Store, event_id: int, cache: dict) -> dict:
    if event_id not in cache:
        ev = store.event_by_id(event_id)
        cache[event_id] = {"actor": ev["actor"], "time": ev["time"], "event": event_id}
    return cache[event_id]


def _with_signals(store: Store, record: dict) -> dict:
    """A record with its signals, who created it, and who last set each cell
    (for provenance lines and ticks)."""
    cache: dict = {}
    return {
        **record,
        "signals": record_signals(store, record["id"]),
        "created": _who(store, record["created_event"], cache),
        "set_by": {c["slot"]: _who(store, c["event_id"], cache) for c in record["cells"]},
    }


def _widget_records(store: Store, actor: str, space_id: int, widget: dict) -> list[dict]:
    binding = widget["binding"]
    if "records" in binding:
        out = []
        for rid in binding["records"]:
            try:
                out.append(store.record(actor, rid))
            except NotFound:
                continue  # deleted since, or not visible: the widget shows what is left
        return [_with_signals(store, r) for r in out]
    try:
        result = run_query(store, actor, space_id, O.QuerySpec(**binding["query"]))
    except NotFound:
        return []
    return [_with_signals(store, r) for r in result.get("records", [])]


def _parent_of(item: dict, items: list[dict], root: int) -> int | None:
    if item["root"]:
        return None
    if item["parent_node"] is not None:
        return item["parent_node"]
    if item["parent_item"] is not None:
        up = next((i for i in items if i["position"] == item["parent_item"]), None)
        return up["node"] if up else None
    return root


def canvas(store: Store, desk: Desk, actor: str, node_id: int) -> dict:
    """Everything one canvas shows: child cards (with attention, counts and
    the outline item they came from), dashed cards for approved-but-unbuilt
    and proposed items, and widgets with their records."""
    view = store.node(actor, node_id)
    space_id = view["node"]["space_id"]
    placed = {(p["target"]["type"], p["target"]["id"]): p for p in view["placements"]}
    outlines = desk._outlines(space_id)
    by_node = {}
    ghosts = []
    for o in outlines:
        for item in o["items"]:
            if item["node"] is not None:
                by_node[item["node"]] = {**item, "outline_status": o["status"]}
            if item["root"] or item["status"] == "removed" or item["node"] is not None:
                continue
            if o["status"] not in ("approved", "proposed"):
                continue
            if item["status"] == "approved" and o["status"] != "approved":
                continue
            if _parent_of(item, o["items"], space_id) != node_id:
                continue
            ghosts.append(
                {
                    "item": item["id"],
                    "outline": o["id"],
                    "kind": o["kind"],
                    "title": item["title"],
                    "contents": item["contents"],
                    "deferred": item["deferred"],
                    "state": "approved" if o["status"] == "approved" else "proposed",
                }
            )
    children = []
    for child in view["children"]:
        signals = subtree_signals(store, actor, child["id"])
        item = by_node.get(child["id"])
        children.append(
            {
                **child,
                "placement": placed.get(("node", child["id"])),
                "signals": signals[:2],
                "signal_count": len(signals),
                "counts": _counts(store, child["id"]),
                "lead": item["contents"] if item else None,
                "item": item["id"] if item else None,
            }
        )
    widgets = [
        {
            **w,
            "placement": placed.get(("widget", w["id"])),
            "records": _widget_records(store, actor, space_id, w),
        }
        for w in view["widgets"]
    ]
    placed_records = [
        {**_with_signals(store, store.record(actor, tid)), "placement": p}
        for (t, tid), p in placed.items()
        if t == "record"
    ]
    attention = node_attention(store, actor, node_id)
    own_item = by_node.get(node_id)
    return {
        "node": view["node"],
        "path": view["path"],
        "lead": own_item["contents"] if own_item else None,
        "item": own_item["id"] if own_item else None,
        "counts": _counts(store, node_id),
        "signals": subtree_signals(store, actor, node_id),
        "rollup": attention["rollup"],
        "children": children,
        "ghosts": ghosts,
        "widgets": widgets,
        "records": placed_records,
    }


def _summary(store: Store, space_id: int) -> dict | None:
    """The space in a few lines, for the top bar: the `lines` cell of the
    first record in the root node that has one (the repository record in the
    contributor mod), with its provenance."""
    row = store._one(
        """SELECT c.value, c.source, c.tainted, c.mark FROM records r
           JOIN cells c ON c.record_id = r.id AND c.slot = 'lines'
           JOIN shapes s ON s.id = r.shape_id
           WHERE r.space_id = ? AND r.node_id = ? AND s.mod <> 'core'
           ORDER BY r.id LIMIT 1""",
        (space_id, space_id),
    )
    if not row:
        return None
    text = json.loads(row["value"])
    if not isinstance(text, str) or not text.strip():
        return None
    return {
        "text": text,
        "source": row["source"],
        "tainted": bool(row["tainted"]),
        "mark": row["mark"],
    }


def status(store: Store, desk: Desk, connections: Connections, actor: str, space_id: int) -> dict:
    """What the header pill and the build pill need."""
    space = store.space(actor, space_id)
    brief = {c["slot"]: c["value"] for c in space["brief"]["cells"]} if space["brief"] else {}
    outlines = desk._outlines(space_id)
    approved = [
        i
        for o in outlines
        if o["status"] == "approved"
        for i in o["items"]
        if i["status"] == "approved" and not i["root"]
    ]
    questions = desk.questions_view(space_id)
    rounds = sum(1 for o in outlines if o["status"] == "approved")
    last_agent = store._one(
        """SELECT MAX(time) AS t FROM events
           WHERE space_id = ? AND actor LIKE 'agent:%' AND status = 'applied'""",
        (space_id,),
    )["t"]
    records = store._one(
        """SELECT COUNT(*) AS n FROM records r JOIN shapes s ON s.id = r.shape_id
           WHERE r.space_id = ? AND s.mod || '.' || s.name NOT LIKE 'core.%'""",
        (space_id,),
    )["n"]
    return {
        "space": space["space"],
        "brief": brief,
        "summary": _summary(store, space_id),
        "agent": connections.presence(space_id),
        "connections": len(connections.list(actor, space_id)),
        "now": store._clock(),
        "last_agent_write": last_agent,
        "questions": {
            "open": sum(1 for q in questions if q["answer"] is None),
            "asked": len(questions),
            "this_round_open": sum(
                1 for q in questions if q["answer"] is None and q["round"] == rounds
            ),
        },
        "outline": {
            "pending": next((o["id"] for o in outlines if o["status"] == "proposed"), None),
            "approved": any(o["status"] == "approved" for o in outlines),
            "nodes": len(approved),
            "built": sum(1 for i in approved if i["node"] is not None),
            "waiting": [i["title"] for i in approved if i["node"] is None and not i["deferred"]],
        },
        "counts": {
            "records": records,
            "events": space["counts"]["events"],
            "gaps": len(desk._records(space_id, S.GAP)),
        },
    }


def _mentions(op: dict, record_id: int) -> bool:
    if op.get("op") == "create_record" and op.get("id") == record_id:
        return True
    if op.get("op") in ("set_cell", "delete_record") and op.get("record") == record_id:
        return True
    if op.get("op") == "link":
        return any(
            e.get("type") in ("record", "cell") and e.get("id") == record_id
            for e in (op.get("from") or {}, op.get("to") or {})
        )
    return op.get("op") == "place" and op.get("target") == {"type": "record", "id": record_id}


def record_history(store: Store, actor: str, record_id: int) -> dict:
    record = store.record(actor, record_id)
    rows = store._all(
        """SELECT e.id FROM events e JOIN event_nodes n ON n.event_id = e.id
           WHERE n.node_id = ? AND e.status = 'applied' ORDER BY e.id DESC LIMIT 500""",
        (record["node_id"],),
    )
    events = []
    for r in rows:
        ev = store.event_by_id(r["id"])
        ops = [o for o in ev["operations"] if _mentions(o, record_id)]
        if ops:
            events.append({**ev, "operations": ops})
    return {"record": _with_signals(store, record), "events": events}


async def stream(
    store: Store,
    connections: Connections,
    space_id: int,
    after: int,
    timeout_s: float,
    sleep: Callable[[float], Any] = anyio.sleep,
) -> AsyncIterator[str]:
    """Server-sent events for one space: `event` frames (applied and refused,
    with the nodes each touched), `presence` frames when the agent comes or
    goes, and a heartbeat comment. Reads the database, so writes from another
    process (the stdio MCP server) arrive too."""
    cursor = after
    presence_key = None
    started = anyio.current_time()
    last_beat = started
    yield ": stream open\n\n"
    while anyio.current_time() - started < timeout_s:
        rows = store._all(
            "SELECT id FROM events WHERE space_id = ? AND id > ? ORDER BY id LIMIT 100",
            (space_id, cursor),
        )
        for r in rows:
            ev = store.event_by_id(r["id"])
            nodes = [
                n["node_id"]
                for n in store._all(
                    "SELECT node_id FROM event_nodes WHERE event_id = ? ORDER BY node_id",
                    (r["id"],),
                )
            ]
            cursor = r["id"]
            yield sse("event", {**ev, "nodes": nodes}, ident=r["id"])
        presence = connections.presence(space_id)
        key = (presence["connected"], presence.get("connection"))
        if key != presence_key:
            presence_key = key
            yield sse("presence", presence)
        now = anyio.current_time()
        if now - last_beat >= HEARTBEAT_S:
            last_beat = now
            yield ": ping\n\n"
        if rows:
            continue
        await sleep(STREAM_POLL_S)


__all__ = ["canvas", "record_history", "status", "stream"]
