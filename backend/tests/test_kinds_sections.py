"""G3.5 kernel additions: node kinds and nesting, fog (explored), link labels,
sections and canvas objects (only the person moves them), and what goes when
a widget or node goes. Replay still rebuilds the same state."""

import pytest
from pydantic import ValidationError

from conftest import make_store, op
from conjury.kernel import Refused


def code(space, *ops, **kw):
    with pytest.raises(Refused) as caught:
        space.apply(*ops, **kw)
    return caught.value.event["refusal"]["code"]


def kinded(space):
    """The root as a repo, an area, a part and a file."""
    space.apply(op(op="set_node", node=space.id, kind="code.repo"))
    ev = space.apply(
        op(op="create_node", ref="a", parent=space.id, title="Python bindings", kind="code.area"),
        op(op="create_node", ref="p", parent="$a", title="Rust wrapper", kind="code.part"),
        op(
            op="create_node",
            ref="f",
            parent="$p",
            title="cursor.rs",
            kind="code.file",
            explored="light",
        ),
    )
    return [o["id"] for o in ev["operations"]]


def test_kinds_nest_by_the_mods_rules(space):
    area, part, file = kinded(space)
    node = space.store.node(space.user, file)["node"]
    assert (node["kind"], node["explored"]) == ("code.file", "light")
    assert space.store.node(space.user, area)["node"]["explored"] == "mapped"
    # An item only sits in a file or an item; an area only under a repo.
    assert (
        code(space, op(op="create_node", parent=area, title="fn x", kind="code.item"))
        == "node.kind_nesting"
    )
    assert (
        code(space, op(op="create_node", parent=part, title="Area", kind="code.area"))
        == "node.kind_nesting"
    )
    assert (
        code(space, op(op="create_node", parent=part, title="x", kind="code.nope"))
        == "node.kind_unknown"
    )
    # Moving checks it too; so does changing a kind under existing children.
    assert code(space, op(op="move_node", node=part, parent=space.id)) == "node.kind_nesting"
    assert code(space, op(op="set_node", node=part, kind="code.file")) == "node.kind_nesting"
    assert code(space, op(op="set_node", node=space.id, kind="code.area")) == "node.kind_nesting"
    # A generic node sits anywhere, and holds only generic or unconstrained kinds.
    plain = space.node("Notes", parent=area)
    assert space.store.node(space.user, plain)["node"]["kind"] == "core.node"


def test_set_node_marks_fog_lifted(space):
    _, _, file = kinded(space)
    ev = space.apply(op(op="set_node", node=file, explored="mapped"))
    assert ev["operations"][0] == {"op": "set_node", "node": file, "explored": "mapped"}
    assert space.store.node(space.user, file)["node"]["explored"] == "mapped"
    with pytest.raises(ValidationError):
        op(op="set_node", node=file)
    with pytest.raises(ValidationError):
        op(op="set_node", node=file, explored="foggy")


def test_links_carry_a_label(space):
    a, b = space.node("A"), space.node("B")
    ev = space.apply(
        op(
            op="link",
            kind="code.calls",
            label="execute(sql)",
            **{"from": {"type": "node", "id": a}},
            to={"type": "node", "id": b},
        )
    )
    link = space.store.link(space.user, ev["operations"][0]["id"])
    assert (link["label"], link["kind"]) == ("execute(sql)", "code.calls")
    with pytest.raises(ValidationError):
        op(
            op="link",
            kind="code.calls",
            label="x" * 61,
            **{"from": {"type": "node", "id": a}},
            to={"type": "node", "id": b},
        )
    # Connections join nodes or records, not cells.
    r = space.record(a)
    assert (
        code(
            space,
            op(
                op="link",
                kind="code.uses",
                **{"from": {"type": "cell", "id": r, "slot": "title"}},
                to={"type": "node", "id": b},
            ),
        )
        == "link.type"
    )


def section(space, canvas, title="Rust wrapper", **kw):
    ev = space.apply(
        op(op="create_section", canvas=canvas, title=title, x=0, y=0, w=660, h=300, **kw)
    )
    return ev["operations"][0]["id"]


def test_sections_hold_objects_and_only_the_person_moves_them(space):
    area, _, file = kinded(space)
    s = section(space, area)
    r = space.record(area)
    ev = space.apply(
        op(
            op="place",
            canvas=area,
            target={"type": "node", "id": file},
            x=20,
            y=40,
            w=200,
            h=80,
            section_id=s,
            view="file",
        ),
        op(
            op="place",
            canvas=area,
            target={"type": "record", "id": r},
            x=240,
            y=40,
            section_id=s,
        ),
    )
    file_obj = ev["operations"][0]["id"]
    rows = space.store._all("SELECT * FROM placements WHERE section_id = ?", (s,))
    assert [(p["target_type"], p["view"]) for p in rows] == [("node", "file"), ("record", None)]
    # An object can be anything in the space (here: the space's own root).
    space.apply(
        op(
            op="place",
            canvas=area,
            target={"type": "node", "id": space.id},
            x=460,
            y=40,
            section_id=s,
            view="stub",
        )
    )
    # A view belongs to objects; a section must be on the same canvas.
    assert (
        code(
            space,
            op(
                op="place",
                canvas=area,
                target={"type": "record", "id": r},
                x=0,
                y=0,
                view="card",
            ),
        )
        == "placement.view"
    )
    assert (
        code(
            space,
            op(
                op="place",
                canvas=space.id,
                target={"type": "node", "id": file},
                x=0,
                y=0,
                section_id=s,
            ),
        )
        == "placement.canvas"
    )
    # The person moves objects and sections.
    space.apply(
        op(
            op="place",
            canvas=area,
            target={"type": "node", "id": file},
            x=100,
            y=40,
            section_id=s,
        )
    )
    assert space.store._one("SELECT x, view FROM placements WHERE id = ?", (file_obj,))["x"] == 100
    space.apply(op(op="move_section", section=s, x=400, y=80))
    row = space.store._one("SELECT x, y FROM sections WHERE id = ?", (s,))
    assert (row["x"], row["y"]) == (400, 80)


def test_the_agent_never_moves_or_removes_sections(store):
    from conftest import Agent

    agent = Agent(store)
    space = agent.space
    s = section(space, space.id)
    n = space.node("A")
    space.apply(
        op(
            op="place",
            canvas=space.id,
            target={"type": "node", "id": n},
            x=20,
            y=40,
            section_id=s,
        )
    )
    as_agent = {"actor": agent.actor}
    assert code(space, op(op="move_section", section=s, x=1, y=1), **as_agent) == (
        "section.person_only"
    )
    assert code(space, op(op="delete_section", section=s), **as_agent) == "section.person_only"
    assert (
        code(
            space,
            op(
                op="place",
                canvas=space.id,
                target={"type": "node", "id": n},
                x=60,
                y=40,
                section_id=s,
            ),
            **as_agent,
        )
        == "section.person_only"
    )


def widget(space, node, **kw):
    ev = space.apply(
        op(
            op="create_widget",
            node=node,
            view="list",
            title="Issues",
            binding={"query": {"node": node}},
            **kw,
        )
    )
    return ev["operations"][0]["id"]


def test_temporary_sections_go_with_their_widget(space):
    area, _, file = kinded(space)
    w = widget(space, space.id, scope="universal", icon="issues")
    assert (
        code(space, op(op="create_section", canvas=area, title="x", x=0, y=0, w=1, h=1, widget=w))
        == "section.temporary"
    )
    assert (
        code(
            space,
            op(op="create_section", canvas=area, title="x", x=0, y=0, w=1, h=1, temporary=True),
        )
        == "section.temporary"
    )
    t = section(space, area, title="Call path", temporary=True, widget=w)
    keep = section(space, area)
    for s in (t, keep):
        space.apply(
            op(
                op="place",
                canvas=area,
                target={"type": "node", "id": file},
                x=20,
                y=40,
                section_id=s,
            )
        )
    ev = space.apply(op(op="delete_widget", widget=w))
    removed = ev["operations"][0]["removed"]
    assert removed["sections"] == [t] and len(removed["placements"]) == 1
    assert [r["id"] for r in space.store._all("SELECT id FROM sections")] == [keep]
    # Deleting a node removes the sections on its canvas and what is in them.
    ev = space.apply(op(op="delete_node", node=area))
    assert ev["operations"][0]["removed"]["sections"] == [keep]
    assert space.store.dump()["placements"] == []


def test_widget_scope_icon_and_overlay(space):
    area, _, file = kinded(space)
    w = widget(
        space,
        space.id,
        scope="universal",
        icon="issues",
        badge="count",
        overlay={"link_kind": "code.touches", "tag": "#{number}", "badge": "{n} issues"},
    )
    stored = space.store.node(space.user, space.id)["widgets"][0]
    assert (stored["id"], stored["scope"], stored["icon"], stored["badge"]) == (
        w,
        "universal",
        "issues",
        "count",
    )
    assert stored["overlay"]["tag"] == "#{number}"
    widget(space, file, scope="resource", resource={"type": "node", "id": file}, icon="file")
    widget(space, area, layer_kind="code.file", icon="history")
    # Icons are names from a fixed set: never a URL or markup.
    for icon in ("https://evil.example/x.svg", "<svg onload=alert(1)>", "rocket", ""):
        with pytest.raises(ValidationError):
            op(
                op="create_widget",
                node=area,
                view="list",
                title="x",
                binding={"query": {"node": area}},
                icon=icon,
            )
    with pytest.raises(ValidationError):  # resource scope needs a resource
        op(
            op="create_widget",
            node=area,
            view="list",
            title="x",
            binding={"query": {"node": area}},
            scope="resource",
        )
    with pytest.raises(ValidationError):  # tasks arrive in G3.5b
        op(
            op="create_widget",
            node=area,
            view="list",
            title="x",
            binding={"query": {"node": area}},
            scope="task",
        )
    assert code(
        space,
        op(
            op="create_widget",
            node=area,
            view="list",
            title="x",
            binding={"query": {"node": area}},
            overlay={"link_kind": "code.nope", "tag": "x"},
        ),
    ) == ("link.kind_unknown")
    assert code(
        space,
        op(
            op="create_widget",
            node=area,
            view="list",
            title="x",
            binding={"query": {"node": area}},
            layer_kind="code.nope",
        ),
    ) == ("node.kind_unknown")


def test_replay_rebuilds_kinds_sections_and_widgets(space):
    area, _, file = kinded(space)
    w = widget(space, space.id, scope="universal", icon="issues")
    s = section(space, area, title="Call path", temporary=True, widget=w)
    space.apply(
        op(
            op="place",
            canvas=area,
            target={"type": "node", "id": file},
            x=20,
            y=40,
            section_id=s,
            view="file",
        ),
        op(op="move_section", section=s, x=100, y=100),
        op(op="set_node", node=file, explored="mapped"),
    )
    fresh = make_store()
    fresh.replay(space.store.all_events())
    assert fresh.dump() == space.store.dump()
