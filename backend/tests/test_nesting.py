"""Nested nodes: create, rename, move (no cycles, not the root, not across
spaces) and delete with its cascade; placements on canvases."""

import pytest

from conftest import Space, op
from conjury.kernel import Refused


def code(space, *ops):
    with pytest.raises(Refused) as caught:
        space.apply(*ops)
    return caught.value.event["refusal"]["code"]


def test_nodes_nest_without_a_depth_limit(space):
    parent = space.id
    chain = []
    for i in range(25):
        parent = space.node(f"Level {i}", parent=parent)
        chain.append(parent)
    view = space.store.node(space.user, chain[-1])
    assert [p["id"] for p in view["path"]] == [space.id, *chain]
    tree = space.store.tree(space.user, space.id, depth=3)
    assert tree["children"][0]["children"][0]["children"][0]["children"] == []
    assert tree["children"][0]["children"][0]["children"][0]["child_count"] == 1


def test_move_and_its_limits(space, store):
    a = space.node("A")
    b = space.node("B", parent=a)
    c = space.node("C")
    space.apply(op(op="move_node", node=b, parent=c))
    assert space.store.node(space.user, b)["node"]["parent_id"] == c
    assert code(space, op(op="move_node", node=a, parent=a)) == "node.cycle"
    space.apply(op(op="move_node", node=c, parent=a))
    assert code(space, op(op="move_node", node=a, parent=b)) == "node.cycle"  # b is under a
    assert code(space, op(op="move_node", node=space.id, parent=a)) == "node.root"
    other = Space(store, "visitor-two-0000000")
    foreign = other.node("Elsewhere")
    assert code(space, op(op="move_node", node=a, parent=foreign)) == "space.mismatch"


def test_moving_a_node_drops_its_old_placement(space):
    a = space.node("A")
    b = space.node("B")
    space.apply(op(op="place", canvas=space.id, target={"type": "node", "id": a}, x=0, y=0))
    event = space.apply(op(op="move_node", node=a, parent=b))
    assert event["operations"][0]["removed"]["placements"]
    assert space.store.node(space.user, space.id)["placements"] == []


def test_delete_cascades(space):
    a = space.node("Python bindings")
    b = space.node("cursor.rs", parent=a)
    keep = space.node("Getting started")
    r1 = space.record(a)
    r2 = space.record(b)
    r3 = space.record(keep)
    links = [
        space.apply(
            op(
                op="link",
                kind="core.related",
                **{"from": {"type": "record", "id": r3}},
                to={"type": "record", "id": r2},
            )
        )["operations"][0]["id"],
        space.apply(
            op(
                op="link",
                kind="core.related",
                **{"from": {"type": "node", "id": keep}},
                to={"type": "cell", "id": r1, "slot": "title"},
            )
        )["operations"][0]["id"],
    ]
    survivor = space.apply(
        op(
            op="link",
            kind="core.related",
            **{"from": {"type": "node", "id": keep}},
            to={"type": "record", "id": r3},
        )
    )["operations"][0]["id"]
    space.apply(
        op(op="place", canvas=space.id, target={"type": "node", "id": a}, x=0, y=0),
        op(op="place", canvas=a, target={"type": "node", "id": b}, x=0, y=0),
        op(op="place", canvas=b, target={"type": "record", "id": r2}, x=0, y=0),
    )
    event = space.apply(op(op="delete_node", node=a))
    removed = event["operations"][0]["removed"]
    assert removed["nodes"] == sorted([a, b])
    assert removed["records"] == sorted([r1, r2])
    assert removed["links"] == sorted(links)
    assert len(removed["placements"]) == 3
    dump = space.store.dump()
    assert {n["id"] for n in dump["nodes"]} == {space.id, keep}
    assert {r["id"] for r in dump["records"]} == {space.brief, r3}
    assert {lk["id"] for lk in dump["links"]} == {survivor}
    assert dump["placements"] == []
    assert {c["record_id"] for c in dump["cells"]} == {space.brief, r3}


def test_the_root_cannot_be_deleted(space):
    assert code(space, op(op="delete_node", node=space.id)) == "node.root"


def test_placements_sit_on_the_right_canvas(space):
    a = space.node("A")
    b = space.node("B", parent=a)
    r = space.record(a)
    first = space.apply(
        op(op="place", canvas=space.id, target={"type": "node", "id": a}, x=20, y=40)
    )["operations"][0]["id"]
    # Placing again moves the same placement.
    again = space.apply(
        op(
            op="place",
            canvas=space.id,
            target={"type": "node", "id": a},
            x=60,
            y=40,
            section="Code",
        )
    )["operations"][0]
    assert again["id"] == first
    p = space.store.node(space.user, space.id)["placements"][0]
    assert (p["x"], p["y"], p["section"]) == (60, 40, "Code")
    space.apply(op(op="place", canvas=a, target={"type": "record", "id": r}, x=0, y=0))
    assert (
        code(space, op(op="place", canvas=space.id, target={"type": "node", "id": b}, x=0, y=0))
        == "placement.canvas"
    )
    assert (
        code(space, op(op="place", canvas=space.id, target={"type": "record", "id": r}, x=0, y=0))
        == "placement.canvas"
    )
    assert (
        code(
            space,
            op(op="place", canvas=a, target={"type": "cell", "id": r, "slot": "title"}, x=0, y=0),
        )
        == "placement.target"
    )
    space.apply(op(op="unplace", placement=first))
    assert space.store.node(space.user, space.id)["placements"] == []
