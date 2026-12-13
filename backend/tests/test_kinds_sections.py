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
    ev = space.apply(op(op="create_section", canvas=canvas, title=title, **kw))
    return ev["operations"][0]["id"]


def note(space, node, title="check size=0"):
    return space.record(node, shape="code.note", cells={"title": title})


def obj(canvas, s, target, **kw):
    return op(op="place", canvas=canvas, target=target, section_id=s, **kw)


def test_sections_are_stored_as_intent(space):
    area, _, _ = kinded(space)
    a = section(space, area, title="Files", sub="Files widget · 9 files", width=1100, columns=3)
    b = section(space, area, title="Notes", after=a)
    row = space.store._one("SELECT * FROM sections WHERE id = ?", (b,))
    assert (row["width"], row["columns"], row["after_id"]) == (820, 2, a)
    assert (row["x"], row["y"], row["w"], row["h"]) == (None, None, None, None)
    # Columns must leave each object at least 180 px.
    with pytest.raises(ValidationError):
        op(op="create_section", canvas=area, title="x", width=400, columns=3)
    # `after` is a section of the same canvas.
    other = section(space, space.id, title="Root files")
    assert code(space, op(op="create_section", canvas=area, title="x", after=other)) == (
        "placement.canvas"
    )


def test_objects_are_drawn_by_blocks(space):
    area, _, file = kinded(space)
    s = section(space, area)
    n = note(space, area)
    ev = space.apply(
        obj(area, s, {"type": "node", "id": file}, view="file"),
        obj(area, s, {"type": "record", "id": n}),
    )
    rows = space.store._all("SELECT * FROM placements WHERE section_id = ? ORDER BY id", (s,))
    assert [(p["target_type"], p["view"]) for p in rows] == [("node", "file"), ("record", "note")]
    assert ev["operations"][1]["view"] == "note"
    # A block that doesn't exist, or doesn't draw the target, is refused.
    other = space.record(area, shape="code.person", cells={"handle": "@tkade", "role": "Lead"})
    assert code(space, obj(area, s, {"type": "record", "id": other}, view="chart")) == (
        "block.unknown"
    )
    assert code(space, obj(area, s, {"type": "record", "id": other}, view="note")) == (
        "block.target"
    )
    assert code(space, obj(area, s, {"type": "node", "id": area}, view="file")) == ("block.target")
    # Objects that aren't code say which widget made them.
    assert code(space, obj(area, s, {"type": "record", "id": other})) == "block.footer"
    # ...and name a maker, not a source (run 1's footers said "self").
    for source in ("self", "github:pallets/itsdangerous", "url:https://x.example"):
        assert code(space, obj(area, s, {"type": "record", "id": other}, made_by=source)) == (
            "made_by.format"
        )
    space.apply(obj(area, s, {"type": "record", "id": other}, made_by="Overview · CODEOWNERS"))
    # A record without a block's required fields can't be drawn by it.
    bare = space.record(area, shape="code.guide", cells={"title": "Run the tests"})
    assert code(space, obj(area, s, {"type": "record", "id": bare}, view="command")) == (
        "block.fields"
    )
    # Twice in one section is refused; the section must be on the canvas.
    assert code(space, obj(area, s, {"type": "node", "id": file}, view="file")) == (
        "placement.twice"
    )
    assert code(space, obj(space.id, s, {"type": "node", "id": file}, view="file")) == (
        "placement.canvas"
    )


def test_a_section_holds_at_most_twelve_objects(space):
    area, _, _ = kinded(space)
    s = section(space, area, title="Notes")
    notes = [note(space, area, f"n{i}") for i in range(13)]
    space.apply(*[obj(area, s, {"type": "record", "id": n}) for n in notes[:12]])
    assert code(space, obj(area, s, {"type": "record", "id": notes[12]})) == "section.full"


def test_only_the_person_moves_and_sizes_sections(store):
    from conftest import Agent

    agent = Agent(store)
    space = agent.space
    s = section(space, space.id)
    space.apply(op(op="move_section", section=s, x=400, y=80))
    space.apply(op(op="move_section", section=s, w=900, h=400))
    row = space.store._one("SELECT x, y, w, h FROM sections WHERE id = ?", (s,))
    assert tuple(row) == (400, 80, 900, 400)
    space.apply(op(op="move_section", section=s, grow=True))
    row = space.store._one("SELECT x, y, w, h FROM sections WHERE id = ?", (s,))
    assert tuple(row) == (400, 80, None, None)
    with pytest.raises(ValidationError):
        op(op="move_section", section=s, x=1)
    with pytest.raises(ValidationError):
        op(op="move_section", section=s)
    as_agent = {"actor": agent.actor}
    assert code(space, op(op="move_section", section=s, x=1, y=1), **as_agent) == (
        "section.person_only"
    )
    assert code(space, op(op="move_section", section=s, grow=True), **as_agent) == (
        "section.person_only"
    )
    assert code(space, op(op="delete_section", section=s), **as_agent) == "section.person_only"


def test_node_cards_sit_beside_the_sections_they_touch(space):
    area, part, file = kinded(space)
    s = section(space, area, title="Files")
    t = section(space, area, title="How a call travels")
    space.apply(op(op="place_node_card", canvas=area, node=part, touches=[s, t, s]))
    row = space.store._one("SELECT touches FROM node_cards WHERE node_id = ?", (part,))
    assert row["touches"] == f"[{s}, {t}]"
    assert code(space, op(op="place_node_card", canvas=part, node=file)) == "node_card.file"
    assert code(space, op(op="place_node_card", canvas=space.id, node=part)) == ("placement.canvas")
    other = section(space, space.id, title="Root")
    assert code(space, op(op="place_node_card", canvas=area, node=part, touches=[other])) == (
        "placement.canvas"
    )
    ev = space.apply(op(op="delete_node", node=area))
    assert space.store._all("SELECT * FROM node_cards") == []
    assert sorted(ev["operations"][0]["removed"]["sections"]) == [s, t]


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
        code(space, op(op="create_section", canvas=area, title="x", temporary=True))
        == "section.temporary"
    )
    t = section(space, area, title="Call path", temporary=True, widget=w)
    keep = section(space, area)
    for s in (t, keep):
        space.apply(obj(area, s, {"type": "node", "id": file}, view="file"))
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
    area, part, file = kinded(space)
    w = widget(space, space.id, scope="universal", icon="issues")
    s = section(space, area, title="Call path", temporary=True, widget=w)
    space.apply(
        obj(area, s, {"type": "node", "id": file}, view="file"),
        op(op="move_section", section=s, x=100, y=100),
        op(op="move_section", section=s, w=900, h=300),
        op(op="place_node_card", canvas=area, node=part, touches=[s]),
        op(op="set_node", node=file, explored="mapped"),
    )
    fresh = make_store()
    fresh.replay(space.store.all_events())
    assert fresh.dump() == space.store.dump()


def test_a_map_object_draws_its_own_layer_only(space):
    area, _, _ = kinded(space)
    root = section(space, space.id, title="Areas")
    # Run 1 placed a MAP per area: refused, a child is a node card.
    target = {"type": "node", "id": area}
    assert code(space, obj(space.id, root, target, view="map")) == "map.target"
    space.apply(obj(space.id, root, {"type": "node", "id": space.id}, view="map"))
