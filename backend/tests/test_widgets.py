"""Widgets: a kit view bound to a query or to chosen records, placed on its
node's canvas; checked bindings, cascades, and replay."""

import pytest
from pydantic import ValidationError

from conftest import make_store, op
from conjury.kernel import Refused


def code(space, *ops, **kw):
    with pytest.raises(Refused) as caught:
        space.apply(*ops, **kw)
    return caught.value.event["refusal"]["code"]


def test_create_place_update_and_delete(space):
    n = space.node("My issue")
    r = space.record(n, cells={"title": "Plan"})
    ev = space.apply(
        op(
            op="create_widget",
            ref="w",
            node=n,
            view="checklist",
            title="Plan",
            binding={"records": [r]},
        ),
        op(op="place", canvas=n, target={"type": "widget", "id": "$w"}, x=0, y=0, w=400, h=300),
    )
    wid = ev["operations"][0]["id"]
    view = space.store.node(space.user, n)
    assert view["widgets"][0]["binding"] == {"records": [r]}
    assert view["placements"][0]["target"] == {"type": "widget", "id": wid}
    space.apply(
        op(
            op="update_widget",
            widget=wid,
            title="Plan (7)",
            binding={"query": {"node": n, "shape": "core.note"}},
        )
    )
    w = space.store.node(space.user, n)["widgets"][0]
    assert (w["title"], w["binding"]["query"]["node"]) == ("Plan (7)", n)
    ev = space.apply(op(op="delete_widget", widget=wid))
    assert ev["operations"][0]["removed"]["placements"]
    assert space.store.node(space.user, n)["widgets"] == []


def test_bindings_are_checked(space, store):
    from conftest import Space

    n = space.node()
    other = Space(store, "visitor-two-0000000")
    theirs = other.record(other.id)
    assert (
        code(
            space,
            op(op="create_widget", node=n, view="list", title="x", binding={"records": [theirs]}),
        )
        == "space.mismatch"
    )
    assert (
        code(
            space,
            op(
                op="create_widget",
                node=n,
                view="list",
                title="x",
                binding={"query": {"node": other.id}},
            ),
        )
        == "space.mismatch"
    )
    assert (
        code(
            space,
            op(
                op="create_widget",
                node=n,
                view="list",
                title="x",
                binding={"query": {"node": n, "shape": "t.nope"}},
            ),
        )
        == "shape.unknown"
    )
    with pytest.raises(ValidationError):  # not a kit view: a parse error, no event
        op(op="create_widget", node=n, view="gantt", title="x", binding={"records": [1]})
    w = space.apply(
        op(op="create_widget", node=n, view="list", title="x", binding={"query": {"node": n}})
    )["operations"][0]["id"]
    assert (
        code(space, op(op="place", canvas=space.id, target={"type": "widget", "id": w}, x=0, y=0))
        == "placement.canvas"
    )
    assert (
        code(
            space,
            op(
                op="link",
                kind="core.related",
                **{"from": {"type": "node", "id": n}},
                to={"type": "widget", "id": w},
            ),
        )
        == "link.endpoint"
    )


def test_deleting_a_node_deletes_its_widgets(space):
    a = space.node("A")
    b = space.node("B", parent=a)
    space.apply(
        op(
            op="create_widget",
            ref="w",
            node=b,
            view="notes",
            title="Notes",
            binding={"query": {"node": b}},
        ),
        op(op="place", canvas=b, target={"type": "widget", "id": "$w"}, x=0, y=0),
    )
    ev = space.apply(op(op="delete_node", node=a))
    assert len(ev["operations"][0]["removed"]["widgets"]) == 1
    assert space.store.dump()["widgets"] == []


def test_agent_widgets_and_replay(agent):
    node = agent.build([{"title": "My issue", "reason": "The pick."}])["My issue"]
    agent.call(
        "place",
        canvas=node,
        x=0,
        y=0,
        widget={
            "view": "checklist",
            "title": "Plan",
            "binding": {"query": {"node": node, "shape": "core.note"}},
        },
    )
    assert "validation error" in agent.fails(
        "place",
        canvas=node,
        x=0,
        y=0,
        widget={"view": "gantt", "title": "x", "binding": {"query": {"node": node}}},
    )
    agent.connections.remove(agent.user, agent.conn.id)  # a revoke event too
    fresh = make_store()
    fresh.replay(agent.store.all_events())
    assert fresh.dump() == agent.store.dump()
