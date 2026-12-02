"""The query layer: records by shape, node (with or without descendants) or
link, with equality filters, an order, a limit, or counts. Always filtered
to what the asker may view. Widgets bind to the same specs."""

import json
from typing import Any

from . import ops as O
from .store import NotFound, Store

SCAN_MAX = 5000


def _shape_ids(store: Store, key: str) -> list[int]:
    base, _, version = key.partition("@")
    mod, _, name = base.partition(".")
    if version:
        rows = store._all(
            "SELECT id FROM shapes WHERE mod = ? AND name = ? AND version = ?",
            (mod, name, int(version)),
        )
    else:
        rows = store._all("SELECT id FROM shapes WHERE mod = ? AND name = ?", (mod, name))
    return [r["id"] for r in rows]


def _visible_nodes(store: Store, actor: str, space_id: int, spec: O.QuerySpec) -> list[int]:
    if not isinstance(spec.node, int):
        raise NotFound("node")
    row = store._one("SELECT * FROM nodes WHERE id = ? AND space_id = ?", (spec.node, space_id))
    if row is None or not store.can(actor, "view", spec.node):
        raise NotFound("node")
    ids = store._subtree(spec.node) if spec.descendants else [spec.node]
    return [i for i in ids if store.can(actor, "view", i)]


def _linked_records(store: Store, space_id: int, ep: O.Endpoint, kind: str | None) -> set[int]:
    """Records (or records owning a cell) at the other end of a link to `ep`."""
    if not isinstance(ep.id, int) or ep.type == "widget":
        return set()
    slot = ep.slot or ""
    kind_sql, kind_args = ("AND kind = ?", (kind,)) if kind else ("", ())
    out: set[int] = set()
    for near, far in (("from", "to"), ("to", "from")):
        rows = store._all(
            f"""SELECT {far}_id AS rid FROM links
                WHERE space_id = ? AND {near}_type = ? AND {near}_id = ? AND {near}_slot = ?
                  AND {far}_type IN ('record', 'cell') {kind_sql}""",  # noqa: S608
            (space_id, ep.type, ep.id, slot, *kind_args),
        )
        out.update(r["rid"] for r in rows)
    return out


def _value(record: dict, slot: str) -> Any:
    return next((c["value"] for c in record["cells"] if c["slot"] == slot), None)


def _sort_key(v: Any):
    # None last; numbers before strings; booleans as numbers.
    if v is None:
        return (2, 0, "")
    if isinstance(v, bool | int | float):
        return (0, float(v), "")
    return (1, 0, json.dumps(v) if not isinstance(v, str) else v)


def run_query(store: Store, actor: str, space_id: int, spec: O.QuerySpec) -> dict:
    nodes = _visible_nodes(store, actor, space_id, spec)
    if not nodes:
        return {"count": 0} if spec.count else {"records": [], "total": 0}
    holes = ",".join("?" * len(nodes))
    sql = f"SELECT id, shape_id FROM records WHERE node_id IN ({holes})"  # noqa: S608
    args: list[Any] = list(nodes)
    if spec.shape:
        ids = _shape_ids(store, spec.shape)
        if not ids:
            return {"count": 0} if spec.count else {"records": [], "total": 0}
        sql += f" AND shape_id IN ({','.join('?' * len(ids))})"
        args += ids
    rows = store._all(sql + " ORDER BY id LIMIT ?", (*args, SCAN_MAX))
    hidden = {i for key in store.hidden_shapes for i in _shape_ids(store, key)}
    ids = [r["id"] for r in rows if spec.shape or r["shape_id"] not in hidden]
    if spec.linked_to is not None:
        linked = _linked_records(store, space_id, spec.linked_to, spec.link_kind)
        ids = [i for i in ids if i in linked]
    records = [store._record_view(i) for i in ids]
    for slot, wanted in spec.where.items():
        records = [r for r in records if _value(r, slot) == wanted]
    if spec.group_by:
        groups: dict[str, dict] = {}
        for r in records:
            v = _value(r, spec.group_by)
            key = json.dumps(v, sort_keys=True)
            groups.setdefault(key, {"value": v, "count": 0})["count"] += 1
        ordered = sorted(groups.values(), key=lambda g: (-g["count"], _sort_key(g["value"])))
        return {"groups": ordered[: spec.limit], "count": len(records)}
    if spec.count:
        return {"count": len(records)}
    if spec.order_by:
        records.sort(key=lambda r: _sort_key(_value(r, spec.order_by)), reverse=spec.desc)
    return {"records": records[: spec.limit], "total": len(records)}
