"""The query layer: by shape, node (with or without descendants) or link;
filters, order, limits, counts; only what the asker may view."""

import pytest
from pydantic import ValidationError

from conftest import Space, op
from conjury.kernel import ops as O
from conjury.kernel.query import run_query
from conjury.kernel.store import NotFound


def q(space, actor=None, **spec):
    return run_query(space.store, actor or space.user, space.id, O.QuerySpec(**spec))


@pytest.fixture
def lumen(space):
    a = space.node("Candidate issues")
    b = space.node("Deeper", parent=a)
    issues = {}
    for n, (title, number) in enumerate([("fetchmany", 431), ("arraysize", 388), ("docs", 377)]):
        issues[title] = space.record(
            a if n < 2 else b, shape="t.issue", cells={"title": title, "number": number}
        )
    space.record(a, cells={"title": "A note"})
    space.apply(
        op(
            op="link",
            kind="core.related",
            **{"from": {"type": "node", "id": b}},
            to={"type": "record", "id": issues["fetchmany"]},
        )
    )
    return space, a, b, issues


def test_by_node_shape_and_descendants(lumen):
    space, a, _, _ = lumen
    assert q(space, node=a)["total"] == 3
    assert q(space, node=a, shape="t.issue")["total"] == 2
    assert q(space, node=a, shape="t.issue", descendants=True)["total"] == 3
    assert q(space, node=a, shape="t.issue@1")["total"] == 0  # pinned to a version
    assert q(space, node=space.id, descendants=True, count=True) == {"count": 5}  # brief too


def test_filters_order_limit_and_groups(lumen):
    space, a, _, issues = lumen
    got = q(space, node=a, descendants=True, shape="t.issue", order_by="number", desc=True)
    assert [r["id"] for r in got["records"]] == [
        issues["fetchmany"],
        issues["arraysize"],
        issues["docs"],
    ]
    assert (
        q(space, node=a, descendants=True, where={"number": 388})["records"][0]["id"]
        == (issues["arraysize"])
    )
    assert len(q(space, node=a, descendants=True, limit=1)["records"]) == 1
    groups = q(space, node=a, descendants=True, group_by="title")["groups"]
    assert {g["value"] for g in groups} == {"fetchmany", "arraysize", "docs", "A note"}


def test_by_link(lumen):
    space, _, b, issues = lumen
    got = q(space, node=space.id, descendants=True, linked_to={"type": "node", "id": b})
    assert [r["id"] for r in got["records"]] == [issues["fetchmany"]]
    assert (
        q(
            space,
            node=space.id,
            descendants=True,
            linked_to={"type": "node", "id": b},
            link_kind="core.references",
        )["total"]
        == 0
    )


def test_permission_filtered(lumen, store):
    space, a, b, _ = lumen
    other = Space(store, "visitor-two-0000000")
    with pytest.raises(NotFound):
        q(space, actor=other.user, node=a)
    # A grant on a subtree sees only that subtree.
    space.store.grant(space.user, space.id, other.user, "view", b)
    assert q(space, actor=other.user, node=b)["total"] == 1
    with pytest.raises(NotFound):
        q(space, actor=other.user, node=a, descendants=True)
    # Another space's node is not reachable through this space.
    with pytest.raises(NotFound):
        run_query(store, other.user, space.id, O.QuerySpec(node=other.id))


def test_conversation_records_are_hidden_unless_named(agent):
    agent.call("ask_questions", questions=[{"text": "Docs count?"}])
    root = agent.space
    assert q(root, node=root.id)["total"] == 1  # the brief only
    assert q(root, node=root.id, shape="core.question")["total"] == 1


def test_spec_limits():
    for bad in [
        {"node": 1, "limit": 201},
        {"node": 1, "where": {f"s{i}": 1 for i in range(11)}},
        {"node": 1, "where": {"x": "y" * 501}},
        {"node": 1, "extra": 1},
    ]:
        with pytest.raises(ValidationError):
            O.QuerySpec(**bad)


def test_query_route(client):
    from conftest import V1, V2

    sid = client.post("/api/spaces", json={"title": "t", "brief": "b"}, headers=V1).json()["space"][
        "id"
    ]
    assert (
        client.post(f"/api/spaces/{sid}/query", json={"node": sid}, headers=V1).json()["total"] == 1
    )
    assert (
        client.post(f"/api/spaces/{sid}/query", json={"node": sid}, headers=V2).status_code == 404
    )
