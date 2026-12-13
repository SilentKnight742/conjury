"""Read models for the three spaces (docs/architecture.md section 5a): one
layer of the map, the canvas of a layer, the widget rails, and search.

Layers are generic: every node with children is a layer. A layer shows the
node you are in (the frame), its children as cards, the connections between
them, and stubs for connections that leave it. Connections are links whose
kind has a map `style`; the agent declares them at whatever depth it knows,
and each layer projects them: both ends are lifted to the child of the
current node that holds them. Two different children: an edge. One end
outside the current node: a stub. Both in one child: hidden (that child's
own layer shows it).

Every read checks `can(actor, 'view', ...)` like the kernel's reads.
"""

import json
import re
from collections import Counter
from typing import Any

from .agent import Desk
from .agent.desk import marked_cell, marked_record
from .attention import SEVERITIES, record_signals, subtree_signals
from .kernel import Store
from .kernel import ops as O
from .kernel.query import run_query
from .kernel.store import BadInput, NotFound, is_agent

MAX_STUBS = 8
PULSE_ITEMS = 3
PEOPLE = 4
SEARCH_MAX = 50
_FIELD = re.compile(r"\{([a-z][a-z0-9_]{0,39})\}")


# ---------- the space's nodes, once per request ----------


class _Tree:
    def __init__(self, store: Store, actor: str, space_id: int):
        self.store = store
        rows = store._all(
            "SELECT id, parent_id, title, kind, explored FROM nodes WHERE space_id = ?",
            (space_id,),
        )
        self.nodes = {r["id"]: dict(r) for r in rows}
        self.children: dict[int, list[int]] = {}
        for r in sorted(rows, key=lambda r: r["id"]):
            if r["parent_id"] is not None:
                self.children.setdefault(r["parent_id"], []).append(r["id"])
        self._actor = actor
        self._can: dict[int, bool] = {}

    def visible(self, nid: int) -> bool:
        if nid not in self._can:
            self._can[nid] = nid in self.nodes and self.store.can(self._actor, "view", nid)
        return self._can[nid]

    def chain(self, nid: int) -> list[int]:
        """nid and its ancestors, nearest first."""
        out = []
        while nid is not None:
            out.append(nid)
            nid = self.nodes[nid]["parent_id"]
        return out

    def trail(self, nid: int) -> list[dict]:
        return [
            {"id": i, "title": self.nodes[i]["title"], "kind": self.nodes[i]["kind"]}
            for i in reversed(self.chain(nid))
        ]

    def subtree(self, nid: int) -> list[int]:
        out, stack = [], [nid]
        while stack:
            n = stack.pop()
            out.append(n)
            stack.extend(self.children.get(n, []))
        return out

    def beside(self, far: int, frame: int) -> int:
        """The node a stub stands for: `far` lifted to the child of the lowest
        common ancestor of `far` and `frame` (a neighbour of the frame's line)."""
        mine = set(self.chain(frame))
        prev = far
        for cur in self.chain(far):
            if cur in mine:
                return prev
            prev = cur
        return far  # pragma: no cover - every node shares the root

    def lift(self, nid: int, frame: int) -> tuple[str, int]:
        """('child', the child of `frame` holding nid), ('frame', frame) or ('out', nid)."""
        prev = None
        for cur in self.chain(nid):
            if cur == frame:
                return ("frame", frame) if prev is None else ("child", prev)
            prev = cur
        return ("out", nid)


def _home(store: Store, end_type: str, end_id: int, cache: dict) -> int | None:
    if end_type == "node":
        return end_id
    if end_id not in cache:
        row = store._one("SELECT node_id FROM records WHERE id = ?", (end_id,))
        cache[end_id] = row["node_id"] if row else None
    return cache[end_id]


def _styled_kinds(store: Store) -> dict[str, str]:
    return {
        k["key"]: k["style"] for k in store.link_kinds() if k.get("style") in ("code", "tooling")
    }


def _fill(template: str, values: dict[str, Any]) -> str:
    def one(m):
        v = values.get(m.group(1))
        return "?" if v is None else str(v)[:80]

    return _FIELD.sub(one, template)[:80]


# ---------- profiles, activity and the pulse ----------


def _profile(store: Store, node_id: int) -> dict | None:
    if not store.profile_shapes:
        return None
    keys = sorted(store.profile_shapes)
    holes = ",".join("?" * len(keys))
    row = store._one(
        f"""SELECT r.id FROM records r JOIN shapes s ON s.id = r.shape_id
            WHERE r.node_id = ? AND s.mod || '.' || s.name IN ({holes})
            ORDER BY r.id LIMIT 1""",  # noqa: S608
        (node_id, *keys),
    )
    if row is None:
        return None
    record = store._record_view(row["id"])
    return {"record": record["id"], **{c["slot"]: marked_cell(c) for c in record["cells"]}}


def _v(profile: dict | None, slot: str) -> Any:
    if not profile or slot not in profile:
        return None
    return profile[slot]["value"]


def _marked(profile: dict | None, slot: str) -> dict | None:
    """A profile cell with its mark, or None when it has no value."""
    if not profile or slot not in profile or profile[slot]["value"] is None:
        return None
    return profile[slot]


def _activity(profile: dict | None) -> list[int] | None:
    raw = _v(profile, "activity")
    if not isinstance(raw, str):
        return None
    try:
        days = [int(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        return None
    if not days or any(d < 0 for d in days):
        return None
    return days[-30:]


def _changes(store: Store, node_ids: list[int], limit: int) -> list[dict]:
    if not store.change_shapes or not node_ids:
        return []
    keys = sorted(store.change_shapes)
    holes = ",".join("?" * len(node_ids))
    kholes = ",".join("?" * len(keys))
    rows = store._all(
        f"""SELECT r.id FROM records r JOIN shapes s ON s.id = r.shape_id
            JOIN cells c ON c.record_id = r.id AND c.slot = 'when'
            WHERE r.node_id IN ({holes}) AND s.mod || '.' || s.name IN ({kholes})
            ORDER BY c.value DESC, r.id DESC LIMIT ?""",  # noqa: S608
        (*node_ids, *keys, limit),
    )
    out = []
    for r in rows:
        rec = store._record_view(r["id"])
        cells = {c["slot"]: marked_cell(c) for c in rec["cells"]}
        out.append({"record": rec["id"], "node": rec["node_id"], **cells})
    return out


def _pulse(store: Store, tree: _Tree, node_id: int) -> dict:
    ids = [n for n in tree.subtree(node_id) if tree.visible(n)]
    recent = _changes(store, ids, 20)
    people = Counter(
        c["who"]["value"] for c in recent if c.get("who") and c["who"]["value"]
    ).most_common(PEOPLE)
    return {"items": recent[:PULSE_ITEMS], "people": [p for p, _ in people]}


# ---------- asked widgets and what they draw ----------


def _in_scope(widget: dict, tree: _Tree, node_id: int) -> bool:
    if widget["scope"] == "universal":
        return True
    if widget["scope"] == "layer":
        if widget["node_id"] not in tree.chain(node_id):
            return False
        return widget["layer_kind"] is None or widget["layer_kind"] == tree.nodes[node_id]["kind"]
    res = widget["resource"]
    if res is None:
        return False
    if res["type"] == "node":
        return res["id"] == node_id or tree.nodes.get(res["id"], {}).get("parent_id") == node_id
    home = _home(tree.store, "record", res["id"], {})
    return home == node_id


def _widgets_in_scope(store: Store, tree: _Tree, space_id: int, node_id: int) -> list[dict]:
    from .kernel.store import _widget

    rows = store._all("SELECT * FROM widgets WHERE space_id = ? ORDER BY id", (space_id,))
    return [w for w in (_widget(r) for r in rows) if _in_scope(w, tree, node_id)]


def _widget_records(store: Store, actor: str, space_id: int, widget: dict) -> list[dict]:
    binding = widget["binding"]
    if "records" in binding:
        out = []
        for rid in binding["records"]:
            try:
                out.append(store.record(actor, rid))
            except NotFound:
                continue
        return out
    try:
        result = run_query(store, actor, space_id, O.QuerySpec(**binding["query"]))
    except NotFound:
        return []
    return result.get("records", [])


def _overlays(store: Store, actor: str, tree: _Tree, space_id: int, widgets: list[dict]) -> list:
    """Tags from asked widgets: each record's `overlay.link_kind` links, with
    the thing they point at and the node that holds it."""
    out = []
    homes: dict = {}
    for w in widgets:
        ov = w.get("overlay")
        if not ov:
            continue
        for rec in _widget_records(store, actor, space_id, w):
            values = {c["slot"]: c["value"] for c in rec["cells"]}
            tag = _fill(ov["tag"], values)
            used = set(_FIELD.findall(ov["tag"]))
            tainted = any(c["tainted"] for c in rec["cells"] if c["slot"] in used)
            for lk in rec["links"]:
                if lk["kind"] != ov["link_kind"] or lk["from"]["id"] != rec["id"]:
                    continue
                if lk["from"]["type"] not in ("record", "cell"):
                    continue
                to = lk["to"]
                target_type = "node" if to["type"] == "node" else "record"
                node = _home(store, target_type, to["id"], homes)
                if node is None or not tree.visible(node):
                    continue
                out.append(
                    {
                        "widget": w["id"],
                        "record": rec["id"],
                        "tag": tag,
                        "tainted": tainted,
                        "target": {"type": target_type, "id": to["id"]},
                        "node": node,
                    }
                )
    return out


def _overlay_badges(widgets: list[dict], overlays: list[dict], tree: _Tree, child: int) -> list:
    inside = set(tree.subtree(child))
    out = []
    for w in widgets:
        ov = w.get("overlay")
        if not ov or not ov.get("badge"):
            continue
        records = {o["record"] for o in overlays if o["widget"] == w["id"] and o["node"] in inside}
        if records:
            out.append(
                {
                    "label": ov["badge"]
                    .replace("{n}", str(len(records)))
                    .replace("{s}", "" if len(records) == 1 else "s"),
                    "tone": "asked",
                    "widget": w["id"],
                }
            )
    return out


# ---------- cards and the layer ----------


def _card(store: Store, actor: str, tree: _Tree, nid: int, widgets, overlays) -> dict:
    node = tree.nodes[nid]
    profile = _profile(store, nid)
    kids = [k for k in tree.children.get(nid, []) if tree.visible(k)]
    kinds = Counter(tree.nodes[k]["kind"] for k in kids)
    signals = subtree_signals(store, actor, nid)
    # One badge per severity: the signal nearest the card says it best (a
    # node's own "changed · cursor.rs" over cursor.rs's own signals).
    depth = {n: len(tree.chain(n)) for n in {s["node"] for s in signals}}
    nearest: dict[str, dict] = {}
    for s in sorted(signals, key=lambda s: depth[s["node"]]):
        nearest.setdefault(s["severity"], s)
    badges = [
        {"label": s["label"], "tone": s["severity"], "tainted": s["tainted"], "node": s["node"]}
        for s in signals
        if nearest.get(s["severity"]) is s
    ]
    badges += _overlay_badges(widgets, overlays, tree, nid)
    activity = _activity(profile)
    commits = _v(profile, "commits_30d")
    if commits is None and activity is not None:
        commits = sum(activity)
    count = _v(profile, "count")
    return {
        "id": nid,
        "title": node["title"],
        "kind": node["kind"],
        "explored": node["explored"],
        "short": _v(profile, "short") or node["title"],
        "summary": _marked(profile, "summary"),
        "count": count if count is not None else len(kids),
        "count_unit": _v(profile, "count_unit")
        or (_kind_label(store, kinds.most_common(1)[0][0], "many") if kids else None),
        "signal": signals[0]["severity"] if signals else None,
        "signals": len(signals),
        "badges": badges,
        "activity": activity,
        "commits_30d": commits,
        "as_of": _v(profile, "as_of"),
        "inside": {
            "count": len(kids),
            "label": _kind_label(
                store, kinds.most_common(1)[0][0], "many" if len(kids) > 1 else "one"
            )
            if kids
            else None,
        },
        "pulse": _pulse(store, tree, nid),
        "profile": profile,
    }


def _record_title(store: Store, record_id: int) -> str | None:
    for slot in ("title", "name", "path"):
        row = store._one(
            "SELECT value FROM cells WHERE record_id = ? AND slot = ?", (record_id, slot)
        )
        if row:
            value = json.loads(row["value"])
            if isinstance(value, str) and value:
                return value
    return None


def _kind_label(store: Store, key: str, form: str) -> str:
    kind = store.node_kind(key)
    return kind.public()["label"][form] if kind else key


def _project(store: Store, tree: _Tree, space_id: int, frame: int) -> tuple[list, list]:
    styles = _styled_kinds(store)
    if not styles:
        return [], []
    holes = ",".join("?" * len(styles))
    rows = store._all(
        f"SELECT * FROM links WHERE space_id = ? AND kind IN ({holes}) ORDER BY id",  # noqa: S608
        (space_id, *styles),
    )
    homes: dict = {}
    edges: dict[tuple, dict] = {}
    stubs: dict[tuple, dict] = {}
    for r in rows:
        a_node = _home(store, r["from_type"], r["from_id"], homes)
        b_node = _home(store, r["to_type"], r["to_id"], homes)
        if a_node is None or b_node is None:
            continue
        if not (tree.visible(a_node) and tree.visible(b_node)):
            continue
        a, b = tree.lift(a_node, frame), tree.lift(b_node, frame)
        depth = len(tree.chain(a_node)) + len(tree.chain(b_node))
        base = {
            "kind": r["kind"],
            "style": styles[r["kind"]],
            "label": r["label"],
            "tainted": bool(r["tainted"]),
        }
        if a[0] == "child" and b[0] == "child" and a[1] != b[1]:
            key = (a[1], b[1], r["kind"])
            e = edges.get(key)
            if e is None:
                edges[key] = {"from": a[1], "to": b[1], **base, "links": [r["id"]], "_d": depth}
            else:
                e["links"].append(r["id"])
                e["tainted"] = e["tainted"] or base["tainted"]
                if depth < e["_d"] and r["label"]:
                    e["label"], e["_d"] = r["label"], depth
            continue
        if a[0] in ("child", "frame") and b[0] == "out":
            side, inner, far, far_end = "out", a, b[1], (r["to_type"], r["to_id"])
        elif a[0] == "out" and b[0] in ("child", "frame"):
            side, inner, far, far_end = "in", b, a[1], (r["from_type"], r["from_id"])
        else:
            continue
        via = inner[1] if inner[0] == "child" else None
        # A link from one of this layer's children says more here than one
        # from the frame itself (that one is the parent layer's edge).
        rank = (via is None, depth)
        if far_end[0] != "node" and far in tree.chain(frame):
            # A record above this layer ("a program using lumen", homed at
            # the root): the stub is the record itself.
            title = _record_title(store, far_end[1])
            near, key = None, (side, ("record", far_end[1]), r["kind"])
            stub_head = {"node": None, "record": far_end[1], "title": title, "kind": None}
            stub_head["explored"] = None
            target = {"record": far_end[1], "title": title}
        else:
            near = tree.beside(far, frame)
            key = (side, near, r["kind"])
            stub_head = {
                "node": near,
                "record": None,
                "title": tree.nodes[near]["title"],
                "kind": tree.nodes[near]["kind"],
                "explored": tree.nodes[near]["explored"],
            }
            if far_end[0] == "node":
                target = {
                    "id": far,
                    "title": tree.nodes[far]["title"],
                    "kind": tree.nodes[far]["kind"],
                }
            else:  # a record in that node: name the record
                target = {
                    "id": far,
                    "record": far_end[1],
                    "title": _record_title(store, far_end[1]) or tree.nodes[far]["title"],
                    "kind": tree.nodes[far]["kind"],
                }
        s = stubs.get(key)
        if s is None:
            stubs[key] = {
                "side": side,
                **stub_head,
                "targets": [target],
                "via": [via] if via is not None else [],
                **base,
                "links": [r["id"]],
                "_d": rank,
            }
        else:
            s["links"].append(r["id"])
            if via is not None and via not in s["via"]:
                s["via"].append(via)
            if target not in s["targets"]:
                s["targets"].append(target)
            if rank < s["_d"] and r["label"]:
                s["label"], s["_d"] = r["label"], rank
    out_edges = [{k: v for k, v in e.items() if k != "_d"} for e in edges.values()]
    out_stubs = [{k: v for k, v in s.items() if k != "_d"} for s in stubs.values()]
    out_stubs.sort(key=lambda s: (s["side"], s["node"] or 0, s["record"] or 0))
    return out_edges, out_stubs[:MAX_STUBS]


def _is_file(tree: _Tree, nid: int) -> bool:
    return tree.nodes[nid]["kind"].endswith(".file")


def layer_node(store: Store, actor: str, node_id: int) -> dict:
    """A node you can be at: visible, and not a file (files are objects that
    open in place, not layers)."""
    node = store._visible_node(actor, node_id)
    if node["kind"].endswith(".file"):
        raise BadInput("a file is not a layer: it opens in place on its layer's canvas")
    return node


def layer(store: Store, actor: str, node_id: int) -> dict:
    """One layer of the map: the frame, its children as cards (every
    density's data), the connections between them, stubs, and the depth
    trail. The minimap and the full map read the same data. Files are not
    layers, so they aren't cards here."""
    node = layer_node(store, actor, node_id)
    space_id = node["space_id"]
    tree = _Tree(store, actor, space_id)
    widgets = _widgets_in_scope(store, tree, space_id, node_id)
    overlays = _overlays(store, actor, tree, space_id, widgets)
    kids = [k for k in tree.children.get(node_id, []) if tree.visible(k) and not _is_file(tree, k)]
    edges, stubs = _project(store, tree, space_id, node_id)
    edges = [e for e in edges if e["from"] in kids and e["to"] in kids]
    frame = _card(store, actor, tree, node_id, widgets, overlays)
    frame.pop("pulse")
    return {
        "node": frame,
        "trail": tree.trail(node_id),
        "depth": len(tree.chain(node_id)),
        "children": [
            {**_card(store, actor, tree, k, widgets, overlays), "contents": _contents(tree, k)}
            for k in kids
        ],
        "edges": edges,
        "stubs": stubs,
        "now": store._clock(),
    }


def _contents(tree: _Tree, nid: int) -> list[str]:
    """What a node card lists: its first few children by name or, before
    they are nodes, the files mapped in it (records drawn as files)."""
    kids = [tree.nodes[k]["title"] for k in tree.children.get(nid, []) if tree.visible(k)]
    if kids:
        return kids[:3]
    store = tree.store
    shapes = sorted(k for k, v in store.default_views.items() if v == "file")
    if not shapes:
        return []
    holes = ",".join("?" * len(shapes))
    rows = store._all(
        f"""SELECT c.value FROM records r JOIN shapes s ON s.id = r.shape_id
            JOIN cells c ON c.record_id = r.id AND c.slot = 'name'
            WHERE r.node_id = ? AND s.mod || '.' || s.name IN ({holes})
            ORDER BY r.id LIMIT 3""",  # noqa: S608
        (nid, *shapes),
    )
    return [json.loads(r["value"]) for r in rows if r["value"] not in (None, "null")]


# ---------- the canvas ----------

TONES = {"act_now": "fail", "needs_you": "needs", "watch": "watch", "changed": "changed"}
FOG_FILES = 9


def _tone(signals: list[dict]) -> dict | None:
    if not signals:
        return None
    s = min(signals, key=lambda s: SEVERITIES.index(s["severity"]))
    return {"tone": TONES[s["severity"]], "label": s["label"], "tainted": s["tainted"]}


def _object(store: Store, actor: str, tree: _Tree, p: dict) -> dict | None:
    """One canvas object: its block, the target's fields (marked cells), its
    signal, and the made-by footer."""
    if p["target_type"] == "record":
        try:
            record = marked_record(store.record(actor, p["target_id"]))
        except NotFound:
            return None
        return {
            "fields": record["cells"],
            "shape": record["shape"],
            "signal": _tone(record_signals(store, p["target_id"])),
        }
    nid = p["target_id"]
    if not tree.visible(nid):
        return None
    profile = _profile(store, nid)
    n = tree.nodes[nid]
    fields = {k: v for k, v in (profile or {}).items() if k != "record"}
    fields["title"] = {"value": n["title"], "mark": "none"}
    return {
        "fields": fields,
        "node": {"id": nid, "title": n["title"], "kind": n["kind"], "explored": n["explored"]},
        "signal": _tone(subtree_signals(store, actor, nid)),
    }


def _placed(store: Store, actor: str, tree: _Tree, p: dict, overlays: list) -> dict | None:
    """A placement as a canvas object: its block, fields, signal, tags and
    footer (the canvas and the thread's wing cards read the same thing)."""
    data = _object(store, actor, tree, p)
    if data is None:
        return None
    if p["view"] == "map":
        # The MAP shows its areas' signals on its cards, not as a ring.
        data["signal"] = None
    target = {"type": p["target_type"], "id": p["target_id"]}
    tags = [
        {"widget": o["widget"], "record": o["record"], "tag": o["tag"], "tainted": o["tainted"]}
        for o in overlays
        if o["target"] == target or (target["type"] == "node" and o["node"] == target["id"])
    ]
    return {
        "id": p["id"],
        "block": p["view"],
        "target": target,
        "made_by": p["made_by"],
        "tags": tags,
        "fresh": None,
        **data,
    }


def _seen(store: Store, actor: str, canvas_id: int) -> int:
    row = store._one(
        "SELECT event_id FROM seen WHERE actor = ? AND canvas_id = ?", (actor, canvas_id)
    )
    return row["event_id"] if row else 0


def mark_seen(store: Store, actor: str, node_id: int) -> dict:
    """The person looked at this canvas: what the agent added so far is no
    longer fresh."""
    layer_node(store, actor, node_id)
    with store.atomic():
        last = store._one("SELECT MAX(id) AS m FROM events", ())["m"] or 0
        store._x(
            """INSERT INTO seen (actor, canvas_id, event_id) VALUES (?, ?, ?)
               ON CONFLICT (actor, canvas_id) DO UPDATE SET event_id = excluded.event_id""",
            (actor, node_id, last),
        )
    return {"node": node_id, "seen": last}


def _fog_names(path: str | None) -> list[str]:
    """File names from a profile's `path` ("src/x/serializer.py, _json.py"),
    when it lists files rather than a folder."""
    names = []
    for part in (path or "").split(","):
        name = part.strip().rstrip("/").rsplit("/", 1)[-1]
        if name and "." in name and not part.strip().endswith("/"):
            names.append(name)
    return names[:FOG_FILES]


def _fog(count: int | None, unit: str, names: list[str] | None = None) -> list[dict]:
    """A layer not read yet: outlines only. Where a call travels (one row of
    steps) and the files, known by name only (the names, when the profile
    lists them)."""
    names = names or []

    def section(sid, title, sub, width, columns, n, height, after, labels=()):
        return {
            "id": sid,
            "title": title,
            "sub": sub,
            "width": width,
            "columns": columns,
            "after": after,
            "x": None,
            "y": None,
            "w": None,
            "h": None,
            "temporary": False,
            "widget": None,
            "fog": True,
            "signal": None,
            "objects": [
                {
                    "id": sid * 100 - i,
                    "block": "fog",
                    "target": None,
                    "fields": {
                        "height": {"value": height, "mark": "none"},
                        **(
                            {"name": {"value": labels[i], "mark": "agent"}}
                            if i < len(labels)
                            else {}
                        ),
                    },
                    "made_by": None,
                    "signal": None,
                    "tags": [],
                    "fresh": None,
                }
                for i in range(n)
            ],
        }

    files = len(names) or min(count or 6, FOG_FILES)
    sub = f"{count} {unit} · names only" if count else "names only"
    if not names:
        sub = f"{count} {unit} · not read yet" if count else "not read yet"
    return [
        section(-1, "How a call travels", "not read yet", 1200, 4, 4, 96, None),
        section(-2, "Files", sub, 1100, 3, files, 52, -1, names),
    ]


def canvas(store: Store, actor: str, node_id: int) -> dict:
    """What is at this layer, as stored intent for the app to lay out: the
    landing card, the sections (width, columns, after, the person's moves
    and sizes) with their objects in order, and the child nodes' cards with
    the sections they touch. A layer not read yet is fog."""
    node = layer_node(store, actor, node_id)
    space_id = node["space_id"]
    tree = _Tree(store, actor, space_id)
    widgets = _widgets_in_scope(store, tree, space_id, node_id)
    overlays = _overlays(store, actor, tree, space_id, widgets)
    seen = _seen(store, actor, node_id)
    times: dict[int, str] = {}

    def fresh(p: dict) -> dict | None:
        if not is_agent(p["actor"] or "") or p["event_id"] <= seen:
            return None
        if p["event_id"] not in times:
            times[p["event_id"]] = store.event_by_id(p["event_id"])["time"]
        return {"time": times[p["event_id"]], "event": p["event_id"]}

    sections = []
    for s in store._all("SELECT * FROM sections WHERE canvas_id = ? ORDER BY id", (node_id,)):
        objects = []
        for p in store._all(
            "SELECT * FROM placements WHERE section_id = ? ORDER BY id", (s["id"],)
        ):
            obj = _placed(store, actor, tree, p, overlays)
            if obj is None:
                continue
            obj["fresh"] = fresh(p)
            objects.append(obj)
        tones = [o["signal"] for o in objects if o["signal"]]
        order = list(TONES.values())
        sections.append(
            {
                "id": s["id"],
                "title": s["title"],
                "sub": s["sub"],
                "width": s["width"],
                "columns": s["columns"],
                "after": s["after_id"],
                "x": s["x"],
                "y": s["y"],
                "w": s["w"],
                "h": s["h"],
                "temporary": bool(s["temporary"]),
                "widget": s["widget_id"],
                "fog": False,
                "signal": min(tones, key=lambda t: order.index(t["tone"])) if tones else None,
                "objects": objects,
            }
        )
    profile = _profile(store, node_id)
    lasting = [s for s in sections if not s["temporary"]]
    # Fog only until the layer has sections of its own: while the agent maps
    # it, blank outlines beside real objects read as broken cards.
    if node["explored"] == "light" and not lasting:
        sections = (
            _fog(
                _v(profile, "count"),
                _v(profile, "count_unit") or "files",
                _fog_names(_v(profile, "path")),
            )
            + sections
        )
    kids = [k for k in tree.children.get(node_id, []) if tree.visible(k) and not _is_file(tree, k)]
    placed = {
        r["node_id"]: json.loads(r["touches"])
        for r in store._all("SELECT * FROM node_cards WHERE canvas_id = ?", (node_id,))
    }
    ids = {s["id"] for s in sections}
    cards = []
    for k in kids:
        card = _card(store, actor, tree, k, widgets, overlays)
        cards.append(
            {
                "id": k,
                "title": card["title"],
                "kind": card["kind"],
                "explored": card["explored"],
                "count": card["count"],
                "count_unit": card["count_unit"],
                # The profile's one line fills the card's middle.
                "summary": card["summary"],
                "contents": _contents(tree, k),
                "signal": card["signal"] and TONES[card["signal"]],
                "badges": card["badges"],
                "touches": [t for t in placed.get(k, []) if t in ids],
                # Only cards the agent placed sit on the canvas; the landing
                # card lists every part (and the root's MAP draws them all).
                "placed": k in placed,
            }
        )
    count = _v(profile, "count")
    unit = _v(profile, "count_unit") or "files"
    if node["explored"] == "light":
        cta = {
            "kind": "read",
            "text": f"Read {node['title']}" + (f" · {count} {unit}" if count else ""),
        }
    elif not lasting and not kids and node["explored"] != "light":
        cta = {"kind": "ask", "text": f"Ask about {node['title']}"}
    else:
        cta = None
    landing = {
        "title": node["title"],
        "path": [t["title"] for t in tree.trail(node_id)],
        "purpose": _marked(profile, "purpose") or _marked(profile, "summary"),
        "core_idea": _marked(profile, "core_idea"),
        "how_used": _marked(profile, "how_used"),
        "index": [
            {"section": s["id"], "title": s["title"], "count": len(s["objects"])}
            for s in sections
            if not s["temporary"]
        ],
        "parts": [{"id": c["id"], "title": c["title"]} for c in cards],
        "cta": cta,
        "empty": not lasting and not kids and node["explored"] != "light",
    }
    temporary = [s["id"] for s in sections if s["temporary"]]
    return {
        "node": {
            "id": node_id,
            "title": node["title"],
            "kind": node["kind"],
            "explored": node["explored"],
        },
        "landing": landing,
        "sections": sections,
        "nodes": cards,
        "focus": temporary[-1] if temporary else None,
        "seen": seen,
        "now": store._clock(),
    }


# ---------- the General thread ----------


# What a link means seen from each end: (relation, arrow) when the object is
# the link's source, and when it is the target. The peek's chip strip.
RELATIONS = {
    "calls": (("calls", "→"), ("called from", "←")),
    "checks": (("checks", "↑"), ("checked by", "↓")),
    "uses": (("uses", "→"), ("used by", "←")),
    "creates": (("creates", "→"), ("created by", "←")),
    "reads_writes": (("reads / writes", "→"), ("read by", "←")),
    "builds": (("builds", "→"), ("built by", "←")),
    "fixes": (("fixes", "→"), ("fixed by", "←")),
    "touches": (("touches", "→"), ("touched by", "↑")),
}
RELATED_MAX = 8


def _as_object(store: Store, actor: str, tree: _Tree, end_type: str, end_id: int) -> dict | None:
    """Something a link points at, as a card the peek can show: its first
    placement on a canvas, or else the record drawn by its shape's block."""
    p = store._one(
        """SELECT * FROM placements WHERE target_type = ? AND target_id = ?
           AND section_id IS NOT NULL ORDER BY id LIMIT 1""",
        (end_type, end_id),
    )
    if p is not None and tree.visible(p["canvas_id"]):
        obj = _placed(store, actor, tree, p, [])
        if obj is not None:
            return {
                **obj,
                "canvas": {"id": p["canvas_id"], "title": tree.nodes[p["canvas_id"]]["title"]},
            }
    if end_type != "record":
        return None
    try:
        rec = marked_record(store.record(actor, end_id))
    except NotFound:
        return None
    block = store.default_views.get(rec["shape"].split("@")[0])
    if block is None:
        return None
    return {
        "id": -end_id,
        "block": block,
        "target": {"type": "record", "id": end_id},
        "made_by": None,
        "tags": [],
        "fresh": None,
        "fields": rec["cells"],
        "shape": rec["shape"],
        "signal": _tone(record_signals(store, end_id)),
        "canvas": None,
    }


def _related(store: Store, actor: str, tree: _Tree, target: dict) -> list[dict]:
    """What a canvas object is linked to, each labelled by its relation and a
    direction arrow (↑ issue, ← called from, → calls, ↓ checked by)."""
    if target is None:
        return []
    t, i = target["type"], target["id"]
    out: list[dict] = []
    seen: set = set()
    rows = store._all(
        """SELECT * FROM links WHERE (from_type = ? AND from_id = ?) OR (to_type = ? AND to_id = ?)
           ORDER BY id""",
        (t, i, t, i),
    )
    for r in rows:
        kind = r["kind"].split(".", 1)[-1]
        if kind not in RELATIONS:
            continue
        mine_is_from = r["from_type"] == t and r["from_id"] == i
        other = (r["to_type"], r["to_id"]) if mine_is_from else (r["from_type"], r["from_id"])
        if other[0] not in ("record", "node") or other in seen:
            continue
        relation, arrow = RELATIONS[kind][0 if mine_is_from else 1]
        obj = _as_object(store, actor, tree, *other)
        if obj is None:
            continue
        if kind == "touches" and not mine_is_from:
            shape = (obj.get("shape") or "").split(".")[-1].split("@")[0]
            relation = {"issue": "issue", "pull_request": "PR"}.get(shape, relation)
        seen.add(other)
        canvas = obj.pop("canvas", None)
        out.append(
            {
                "relation": relation,
                "arrow": arrow,
                "label": r["label"],
                "canvas": canvas,
                "object": obj,
            }
        )
        if len(out) >= RELATED_MAX:
            break
    return out


def thread(store: Store, actor: str, space_id: int, desk=None) -> dict:
    """The General thread: every message of the space, oldest first, each
    with its layer tag, the canvas objects it refers to (numbered: the wing
    cards) and the card under it (a widget built, a gap hit). Threads per
    task come with tasks (G3.5b)."""
    from .agent import shapes as S
    from .kernel.store import _widget

    space = store._visible_node(actor, space_id)
    if space["parent_id"] is not None:
        raise NotFound("space")
    tree = _Tree(store, actor, space_id)
    overlay_cache: dict[int, list] = {}

    def overlays_for(canvas: int) -> list:
        if canvas not in overlay_cache:
            overlay_cache[canvas] = _overlays(
                store, actor, tree, space_id, _widgets_in_scope(store, tree, space_id, canvas)
            )
        return overlay_cache[canvas]

    rows = store._all(
        """SELECT r.id FROM records r JOIN shapes s ON s.id = r.shape_id
           WHERE r.space_id = ? AND s.mod || '.' || s.name = ? ORDER BY r.id""",
        (space_id, S.MESSAGE),
    )
    out = []
    n = 0
    for row in rows:
        rec = store._record_view(row["id"])
        if not tree.visible(rec["node_id"]):
            continue
        cells = {c["slot"]: c for c in rec["cells"]}
        ev = store.event_by_id(rec["created_event"])
        refs = []
        raw = cells.get("refs", {}).get("value")
        for pid in json.loads(raw) if raw else []:
            p = store._one("SELECT * FROM placements WHERE id = ?", (pid,))
            if p is None or not tree.visible(p["canvas_id"]):
                continue
            obj = _placed(store, actor, tree, p, overlays_for(p["canvas_id"]))
            if obj is None:
                continue
            n += 1
            section = store._one("SELECT title FROM sections WHERE id = ?", (p["section_id"],))
            refs.append(
                {
                    "n": n,
                    "canvas": {"id": p["canvas_id"], "title": tree.nodes[p["canvas_id"]]["title"]},
                    "section": section["title"] if section else None,
                    "object": obj,
                    "related": _related(store, actor, tree, obj["target"]),
                }
            )
        card = None
        widget_id = cells.get("widget", {}).get("value")
        gap_id = cells.get("gap", {}).get("value")
        record_card = cells.get("card", {}).get("value")
        if record_card and desk is not None:
            card = desk.card(actor, int(record_card))
        elif widget_id:
            w = store._one("SELECT * FROM widgets WHERE id = ?", (widget_id,))
            if w is not None:
                wd = _widget(w)
                card = {
                    "type": "widget",
                    "id": wd["id"],
                    "title": wd["title"],
                    "icon": wd["icon"],
                    "made_from": wd["config"].get("made_from") or [],
                    "overlay": wd["overlay"],
                }
        elif gap_id:
            try:
                g = store.record(actor, gap_id)
                gv = {c["slot"]: c["value"] for c in g["cells"]}
                card = {
                    "type": "gap",
                    "asked_for": gv.get("asked_for"),
                    "missing": gv.get("missing"),
                    "words": gv.get("words"),
                    "did_instead": gv.get("did_instead"),
                }
            except NotFound:
                card = None
        node = rec["node_id"]
        out.append(
            {
                "id": rec["id"],
                "author": ev["actor"],
                "time": ev["time"],
                "kind": cells["kind"]["value"],
                "text": marked_cell(cells["text"]),
                "reply_to": cells["reply_to"]["value"],
                "layer": {"id": node, "title": tree.nodes[node]["title"]},
                "refs": refs,
                "card": card,
            }
        )
    return {"thread": {"id": "general", "title": "General"}, "messages": out}


def place_widget(
    store: Store, actor: str, widget_id: int, node_id: int, title: str | None, value: str | None
) -> dict:
    """The person placed a widget's list on a canvas: a lasting section of
    its records ("placed from Issues · 6"), each "Issues widget · ...". It
    belongs to the widget: removing the widget removes it."""
    from .kernel.store import _widget

    row = store._one("SELECT * FROM widgets WHERE id = ?", (widget_id,))
    if row is None:
        raise NotFound("widget")
    w = _widget(row)
    node = layer_node(store, actor, node_id)
    if store.space_of("widget", widget_id, actor) != node["space_id"]:
        raise NotFound("widget")
    records = _widget_records(store, actor, node["space_id"], w)
    slot = (w["config"] or {}).get("filter")
    if value is not None and slot:

        def has(r: dict) -> bool:
            v = next((c["value"] for c in r["cells"] if c["slot"] == slot), None)
            return value in [x.strip() for x in str(v or "").split(",")]

        records = [r for r in records if has(r)]
    records = [r for r in records if store.default_views.get(r["shape"].split("@")[0])][
        : O.SECTION_MAX_OBJECTS
    ]
    if not records:
        raise BadInput("nothing to place: the widget's list is empty")
    ops: list = [
        O.CreateSection(
            op="create_section",
            ref="s",
            canvas=node_id,
            title=(title or value or w["title"])[:200],
            sub=f"placed from {w['title']} · {len(records)}",
            # One object (live runs): a one-column section; a board: two.
            width=860 if len(records) == 1 else 820,
            columns=1 if len(records) == 1 else 2,
            widget=widget_id,
        )
    ]
    for r in records:
        ops.append(
            O.Place(
                op="place",
                canvas=node_id,
                target=O.Endpoint(type="record", id=r["id"]),
                section_id="$s",
                made_by=f"{w['title']} widget",
            )
        )
    return store.apply(actor, node["space_id"], ops)


# ---------- the rails ----------


def _badge(widget: dict, records: list[dict]) -> dict | None:
    if widget["badge"] == "count":
        return {"type": "count", "n": len(records)}
    if widget["badge"] == "steps":
        done = sum(
            1 for r in records if any(c["slot"] == "done" and c["value"] for c in r["cells"])
        )
        return {"type": "steps", "done": done, "total": len(records)}
    return None


def widgets(store: Store, desk: Desk, actor: str, node_id: int) -> dict:
    """The left rail (the mod's widget blocks for this layer's kind, then
    'any') and the right rail (widgets the agent added on request, in scope
    here), with their records and badges."""
    node = store._visible_node(actor, node_id)
    space_id = node["space_id"]
    tree = _Tree(store, actor, space_id)
    kind = node["kind"]
    left = [
        {"kind": kind, "widgets": [t for t in store.widget_templates if t["layer_kind"] == kind]},
        {"kind": "any", "widgets": [t for t in store.widget_templates if t["layer_kind"] == "any"]},
    ]
    right = []
    for w in _widgets_in_scope(store, tree, space_id, node_id):
        records = _widget_records(store, actor, space_id, w)
        asked = None
        if w["asked_in"]:
            try:
                msg = store.record(actor, w["asked_in"])
                text = next((c for c in msg["cells"] if c["slot"] == "text"), None)
                asked = {"message": msg["id"], "text": marked_cell(text) if text else None}
            except NotFound:
                asked = None
        placed = store._one(
            """SELECT id, canvas_id FROM sections WHERE widget_id = ? AND temporary = 0
               ORDER BY id LIMIT 1""",
            (w["id"],),
        )
        failing = any(
            s["severity"] == "act_now" for r in records for s in record_signals(store, r["id"])
        )
        right.append(
            {
                **{k: w[k] for k in ("id", "title", "icon", "view", "scope", "layer_kind")},
                "asked_at": tree.nodes[w["node_id"]]["title"]
                if w["node_id"] in tree.nodes
                else None,
                "placed": {"section": placed["id"], "canvas": placed["canvas_id"]}
                if placed
                else None,
                "signal": "fail" if failing else None,
                "resource": w["resource"],
                "config": w["config"],
                "overlay": w["overlay"],
                "badge": _badge(w, records),
                "asked_in": asked,
                "records": [marked_record(r) for r in records],
                "created_event": w["created_event"],
            }
        )
    return {
        "node": {"id": node_id, "kind": kind},
        "left": left,
        "right": right,
        "agent": desk.connections.presence(space_id),
    }


# ---------- search ----------


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def search(store: Store, actor: str, space_id: int, q: str, limit: int = 20) -> dict:
    """Nodes by title and records by their title, name, path or short line,
    in this space; the hits a Search widget lists."""
    root = store._visible_node(actor, space_id)
    if root["parent_id"] is not None:
        raise NotFound("space")
    q = q.strip()
    limit = max(1, min(limit, SEARCH_MAX))
    if not q:
        return {"q": q, "hits": []}
    tree = _Tree(store, actor, space_id)
    pattern = _like(q.lower())
    hits: list[dict] = []
    for r in store._all(
        """SELECT id FROM nodes WHERE space_id = ? AND LOWER(title) LIKE ? ESCAPE '\\'
           ORDER BY id LIMIT ?""",
        (space_id, pattern, limit),
    ):
        if tree.visible(r["id"]):
            n = tree.nodes[r["id"]]
            hits.append(
                {
                    "type": "node",
                    "id": r["id"],
                    "title": n["title"],
                    "kind": n["kind"],
                    "trail": tree.trail(r["id"]),
                }
            )
    hidden = sorted(store.hidden_shapes)
    holes = ",".join("?" * len(hidden)) or "''"
    rows = store._all(
        f"""SELECT DISTINCT r.id, r.node_id FROM records r
            JOIN shapes s ON s.id = r.shape_id
            JOIN cells c ON c.record_id = r.id
            WHERE r.space_id = ? AND c.slot IN ('title', 'name', 'path', 'short')
              AND s.mod || '.' || s.name NOT IN ({holes})
              AND LOWER(c.value) LIKE ? ESCAPE '\\'
            ORDER BY r.id LIMIT ?""",  # noqa: S608
        (space_id, *hidden, pattern, limit),
    )
    for r in rows:
        if len(hits) >= limit or not tree.visible(r["node_id"]):
            continue
        rec = store._record_view(r["id"])
        title = next(
            (
                c["value"]
                for slot in ("title", "name", "path", "short")
                for c in rec["cells"]
                if c["slot"] == slot and c["value"]
            ),
            None,
        )
        hits.append(
            {
                "type": "record",
                "id": r["id"],
                "shape": rec["shape"],
                "title": title,
                "node": r["node_id"],
                "trail": tree.trail(r["node_id"]),
            }
        )
    return {"q": q, "hits": hits[:limit]}


__all__ = ["canvas", "layer", "search", "widgets"]
