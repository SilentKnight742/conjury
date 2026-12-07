"""G3.5 through the MCP tools: entering a node lets the agent map its next
layer lightly (and nothing deeper or sideways), the canvas is laid out by
Conjury and never moved by the agent, and asked widgets (fixed icons,
scopes, overlays, temporary sections) need an approved outline."""

import pytest

from conftest import Agent
from conjury import layers
from conjury.layout import (
    GRID,
    OBJECT_SIZES,
    Rect,
    place_object,
    place_section,
    place_temporary,
)

ROOT = {"title": "lumen", "reason": "What lumen is.", "root": True}
PY = {"title": "Python bindings", "reason": "You know Python."}
QUERY = {"title": "Query layer", "reason": "Where Python calls go."}


def mapped(agent: Agent) -> dict:
    """An approved outline (root row + two areas), built with kinds."""
    outline = agent.outline([ROOT, PY, QUERY])
    agent.approve(outline["id"])
    agent.call("set_node", node=agent.space.id, kind="code.repo")
    nodes = {}
    for item in outline["items"]:
        if item["root"]:
            continue
        out = agent.call("create_node", outline_item=item["id"], kind="code.area", explored="light")
        nodes[item["title"]] = out["created"][0]
    return nodes


def entered(agent: Agent, node: int) -> dict:
    agent.desk.enter(agent.user, node)
    items = agent.call("wait_for_user", timeout_s=1)["items"]
    return next(i for i in items if i["type"] == "entered")


def test_entering_a_node_lets_the_agent_map_its_next_layer(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    # Before the person goes in, its children are not allowed.
    text = agent.fails("create_node", parent=py, title="Rust wrapper", kind="code.part")
    assert "outline.approved_only" in text
    item = entered(agent, py)
    assert (item["node"], item["node_title"], item["explored"]) == (py, "Python bindings", "light")
    assert item["children"] == 0
    assert agent.call("get_brief")["entered"][0]["node"] == py
    # Now its direct children, their profile and connections, and its canvas.
    wrapper = agent.call(
        "create_node", parent=py, title="Rust wrapper", kind="code.part", explored="light"
    )["created"][0]
    api = agent.call("create_node", parent=py, title="Python API", kind="code.part")["created"][0]
    agent.call(
        "create_record",
        node=wrapper,
        shape="code.profile",
        cells={"short": "Rust", "count": 3, "count_unit": "files", "as_of": "2026-12-07T10:00Z"},
        source="github:lumen-db/lumen/bindings/python/src",
    )
    agent.call(
        "link",
        kind="code.calls",
        label="calls (PyO3)",
        from_end={"type": "node", "id": api},
        to_end={"type": "node", "id": wrapper},
        source="github:lumen-db/lumen/bindings/python",
    )
    s = agent.call("create_section", node=py, title="Rust wrapper")["created"][0]
    agent.call("add_to_canvas", section=s, items=[{"target": {"type": "node", "id": wrapper}}])
    agent.call("set_node", node=py, explored="mapped")
    layer = layers.layer(agent.store, agent.user, py)
    assert layer["node"]["explored"] == "mapped"
    assert {c["title"] for c in layer["children"]} == {"Rust wrapper", "Python API"}
    assert layer["edges"][0]["label"] == "calls (PyO3)"
    # The why is recorded: each child links to the visit.
    row = agent.store._one(
        "SELECT to_id FROM links WHERE kind = 'core.mapped' AND from_id = ?", (wrapper,)
    )
    assert row["to_id"] == agent.call("get_brief")["entered"][0]["visit"]


def test_deeper_or_sideways_needs_an_outline_addition(agent):
    nodes = mapped(agent)
    py, query = nodes["Python bindings"], nodes["Query layer"]
    entered(agent, py)
    wrapper = agent.call("create_node", parent=py, title="Rust wrapper", kind="code.part")[
        "created"
    ][0]
    # Deeper: a child of the mapped child (not entered).
    text = agent.fails("create_node", parent=wrapper, title="cursor.rs", kind="code.file")
    assert "create node 'cursor.rs': not in the outline you approved" in text
    # Sideways: a sibling of the entered node, or a child of a node not entered.
    assert "outline.approved_only" in agent.fails(
        "create_node", parent=agent.space.id, title="Node bindings", kind="code.area"
    )
    assert "outline.approved_only" in agent.fails(
        "create_node", parent=query, title="executor.rs", kind="code.file"
    )
    # The refused attempts are recorded.
    refused = agent.store._all("SELECT refusal FROM events WHERE status = 'refused'")
    assert len(refused) >= 3
    # The outline path still works for deeper nodes.
    outline = agent.outline(
        [{"title": "cursor.rs", "reason": "The bug is here.", "parent_node": wrapper}],
        kind="addition",
    )
    agent.approve(outline["id"])
    out = agent.call("create_node", outline_item=outline["items"][0]["id"], kind="code.file")
    assert agent.store.node(agent.user, out["created"][0])["node"]["parent_id"] == wrapper
    # Entering again is not a new go-ahead (no new item).
    agent.call("wait_for_user", timeout_s=1)  # the addition's approval
    agent.desk.enter(agent.user, py)
    assert agent.call("wait_for_user", timeout_s=1)["items"] == []


def test_the_reserved_mapped_link_cannot_be_written(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    entered(agent, py)
    visit = agent.call("get_brief")["entered"][0]["visit"]
    text = agent.fails(
        "link",
        kind="core.mapped",
        from_end={"type": "node", "id": nodes["Query layer"]},
        to_end={"type": "record", "id": visit},
        source="self",
    )
    assert "link.reserved" in text
    # A visit is the person's; the agent cannot fake one.
    assert "shape.reserved" in agent.fails(
        "create_record", node=py, shape="core.visit", cells={"node": py}, source="self"
    )


def test_the_canvas_is_laid_out_and_never_moved_by_the_agent(agent):
    nodes = mapped(agent)
    root = agent.space.id
    a = agent.call("create_section", node=root, title="What lumen is", size="s")["created"][0]
    b = agent.call("create_section", node=root, title="How a query travels", size="m")["created"][0]
    rows = {
        r["id"]: Rect(r["x"], r["y"], r["w"], r["h"])
        for r in agent.store._all("SELECT * FROM sections")
    }
    assert not rows[a].clashes(rows[b], 0)
    assert all(v % GRID == 0 for r in rows.values() for v in (r.x, r.y, r.w, r.h))
    repo = agent.call(
        "create_record",
        node=root,
        shape="code.repository",
        cells={"name": "lumen", "facts": "Rust\n214 files"},
        source="github:lumen-db/lumen",
    )["created"][0]
    out = agent.call(
        "add_to_canvas",
        section=a,
        items=[{"target": {"type": "record", "id": repo}}],
    )
    placed = agent.store._one("SELECT * FROM placements WHERE id = ?", (out["created"][0],))
    assert (placed["view"], placed["w"], placed["h"]) == ("card", *OBJECT_SIZES["card"])
    # A small section is full after one card.
    text = agent.fails(
        "add_to_canvas",
        section=a,
        items=[{"target": {"type": "node", "id": nodes["Query layer"]}, "view": "stub"}],
    )
    assert "section.full" in text
    # Several in one call land side by side, never overlapping.
    out = agent.call(
        "add_to_canvas",
        section=b,
        items=[
            {"target": {"type": "node", "id": nodes["Python bindings"]}},
            {"target": {"type": "node", "id": nodes["Query layer"]}},
        ],
    )
    objs = [
        Rect(r["x"], r["y"], r["w"], r["h"])
        for r in agent.store._all("SELECT * FROM placements WHERE section_id = ?", (b,))
    ]
    assert len(objs) == 2 and not objs[0].clashes(objs[1], 0)
    # The canvas tools are gated like everything else: not in a node not built.
    other = agent.space.node("Made by the person")
    assert "outline.approved_only" in agent.fails("create_section", node=other, title="x")
    # Bad targets: cells and unknown sections.
    assert "canvas.target" in agent.fails(
        "add_to_canvas",
        section=b,
        items=[{"target": {"type": "cell", "id": repo, "slot": "name"}}],
    )
    assert "section.unknown" in agent.fails(
        "add_to_canvas", section=99999, items=[{"target": {"type": "record", "id": repo}}]
    )


def ask(agent: Agent, text="I want to contribute") -> int:
    return agent.desk.send_message(agent.user, agent.space.id, text)["message_id"]


ISSUES = {
    "title": "Issues",
    "icon": "issues",
    "view": "list",
    "badge": "count",
}


def test_add_widget_needs_an_approved_outline_and_a_fixed_icon(agent):
    agent.connections.touch(agent.conn)
    binding = {"query": {"node": agent.space.id}}
    assert "outline.approved_only" in agent.fails("add_widget", binding=binding, **ISSUES)
    mapped(agent)
    for icon in (
        "https://evil.example/icon.png",
        "data:image/svg+xml,<svg/>",
        "<svg onload=alert(1)></svg>",
        "rocket",
        "",
    ):
        text = agent.fails("add_widget", binding=binding, **{**ISSUES, "icon": icon})
        assert "invalid input" in text or "validation error" in text, icon
    msg = ask(agent)
    out = agent.call("add_widget", binding=binding, in_reply_to=msg, **ISSUES)
    w = out["created"][0]
    stored = agent.store._one("SELECT * FROM widgets WHERE id = ?", (w,))
    assert (stored["icon"], stored["scope"], stored["asked_in"], stored["node_id"]) == (
        "issues",
        "universal",
        msg,
        agent.space.id,
    )
    right = layers.widgets(agent.store, agent.desk, agent.user, agent.space.id)["right"]
    assert right[0]["asked_in"]["text"]["value"] == "I want to contribute"
    # in_reply_to is the person's own message, not the agent's.
    reply = agent.call("post_message", node=agent.space.id, text="On it.", source="self")
    assert "widget.asked_in" in agent.fails(
        "add_widget", binding=binding, in_reply_to=reply["message_id"], **ISSUES
    )
    # A layer widget names its node; a resource widget names its resource.
    assert "widget.node" in agent.fails("add_widget", binding=binding, scope="layer", **ISSUES)
    assert "widget.resource" in agent.fails(
        "add_widget", binding=binding, scope="resource", **ISSUES
    )
    assert "validation error" in agent.fails("add_widget", binding=binding, scope="task", **ISSUES)


def test_show_on_canvas_and_remove_widget(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    w = agent.call("add_widget", binding={"query": {"node": py}}, **ISSUES)["created"][0]
    note = agent.call(
        "create_record", node=py, shape="core.note", cells={"title": "Call path"}, source="self"
    )["created"][0]
    # A temporary section: placed right of everything, in focus.
    agent.call("create_section", node=py, title="Python API")
    out = agent.call(
        "show_on_canvas",
        widget=w,
        node=py,
        title="Call path: fetchmany",
        items=[{"target": {"type": "record", "id": note}}],
    )
    canvas = layers.canvas(agent.store, agent.user, py)
    temp = next(s for s in canvas["sections"] if s["temporary"])
    keep = next(s for s in canvas["sections"] if not s["temporary"])
    assert canvas["focus"] == temp["id"] and temp["widget"] == w
    assert temp["x"] > keep["x"] + keep["w"]
    assert out["created"][0] == temp["id"]
    # The agent may clear its own temporary section's contents only by removing the widget.
    agent.call("remove_widget", widget=w)
    canvas = layers.canvas(agent.store, agent.user, py)
    assert [s["title"] for s in canvas["sections"]] == ["Python API"]
    assert canvas["focus"] is None
    assert "widget.unknown" in agent.fails("remove_widget", widget=w)


def test_resource_widget_lives_with_its_resource(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    rec = agent.call(
        "create_record", node=py, shape="core.note", cells={"title": "x"}, source="self"
    )["created"][0]
    out = agent.call(
        "add_widget",
        binding={"records": [rec]},
        scope="resource",
        resource={"type": "record", "id": rec},
        **{**ISSUES, "title": "About this note", "icon": "note"},
    )
    stored = agent.store._one("SELECT * FROM widgets WHERE id = ?", (out["created"][0],))
    assert (stored["node_id"], stored["resource_type"], stored["resource_id"]) == (
        py,
        "record",
        rec,
    )


# ---------- layout, directly ----------


def test_sections_wrap_and_never_overlap():
    taken: list[Rect] = []
    for size in ("s", "m", "l", "xl", "m", "s", "l"):
        r = place_section(taken, size)
        assert all(not r.clashes(t, 0) for t in taken)
        assert r.x + r.w <= 2000 or r.x == 0
        taken.append(r)
    assert len({r.y for r in taken}) > 1  # it wrapped
    t = place_temporary(taken, "m")
    assert t.x >= max(r.x + r.w for r in taken) and t.y == 0
    assert place_temporary([], "s").x == 0


def test_objects_fill_a_section_then_refuse():
    box = Rect(0, 0, 680, 300)
    taken: list[Rect] = []
    while (spot := place_object(box, taken, "file")) is not None:
        assert spot.x + spot.w <= box.w and spot.y + spot.h <= box.h
        assert all(not spot.clashes(t, 0) for t in taken)
        taken.append(spot)
    assert len(taken) == 6  # 3 per row, 2 rows
    with pytest.raises(KeyError):
        place_object(box, [], "gantt")
    assert place_object(Rect(0, 0, 340, 240), [], "code") is None
