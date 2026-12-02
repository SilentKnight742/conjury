"""The event log: every change is an event, the log is complete (replaying
applied events rebuilds the same state), refused events change nothing and
are skipped by replay and by "what changed" paging, and events never change."""

import pytest

from conftest import Space, make_store, op
from conjury.kernel import Refused


def build_history(space):
    """A busy history touching every operation, with a refusal in the middle."""
    a = space.node("Python bindings")
    b = space.node("cursor.rs", parent=a)
    c = space.node("Getting started")
    r = space.record(
        b,
        shape="t.issue",
        cells={"title": "fetchmany", "number": 431},
        source="github:lumen-db/lumen#431",
    )
    note = space.record(
        a, cells={"title": "Read PR #402"}, derived_from=[{"record": r, "slot": "title"}]
    )
    space.apply(op(op="set_cell", record=r, slot="number", value=432))
    with pytest.raises(Refused):
        space.apply(
            op(op="rename_node", node=a, title="Renamed"), op(op="move_node", node=a, parent=b)
        )
    lid = space.apply(
        op(
            op="link",
            kind="core.related",
            **{"from": {"type": "record", "id": note}},
            to={"type": "cell", "id": r, "slot": "title"},
        )
    )["operations"][0]["id"]
    space.apply(
        op(op="place", canvas=space.id, target={"type": "node", "id": a}, x=0, y=0),
        op(op="place", canvas=a, target={"type": "record", "id": note}, x=20, y=20),
        op(op="place", canvas=space.id, target={"type": "node", "id": c}, x=320, y=0),
    )
    space.apply(op(op="move_node", node=c, parent=a))
    space.apply(op(op="unlink", link=lid))
    gone = space.node("Temporary", parent=c)
    space.record(gone)
    space.apply(op(op="delete_node", node=gone))
    space.apply(op(op="rename_node", node=b, title="cursor"))
    space.store.grant(space.user, space.id, "agent:claude-code", "edit", a)
    space.record(a, actor="agent:claude-code", on_behalf_of=space.user, source="self")
    deleted = space.record(c)
    space.apply(op(op="delete_record", record=deleted))
    return a


def test_replay_rebuilds_the_same_state(space, store):
    build_history(space)
    other = Space(store, "visitor-two-0000000")
    other.node("Theirs")
    events = store.all_events()
    assert any(e["status"] == "refused" for e in events)  # the replay must skip it
    fresh = make_store()
    fresh.replay(events)
    assert fresh.dump() == store.dump()


def test_every_change_has_an_event(space, store):
    a = build_history(space)
    events = store.all_events()
    applied = [e for e in events if e["status"] == "applied"]
    # Every node, record, link, placement and grant was created by an applied event.
    created = {(o["op"], o["id"]) for e in applied for o in e["operations"] if "id" in o}
    dump = store.dump()
    for table, op_name in [
        ("nodes", "create_node"),
        ("records", "create_record"),
        ("placements", "place"),
        ("grants", "grant"),
    ]:
        for row in dump[table]:
            ok = (op_name, row["id"]) in created or (
                table == "nodes" and ("create_space", row["id"]) in created
            )
            assert ok, (table, row["id"])
    # Each cell points at the applied event that last set it.
    applied_ids = {e["id"] for e in applied}
    assert all(c["event_id"] in applied_ids for c in dump["cells"])
    assert store.node(space.user, a)


def test_refused_events_change_nothing(space):
    node = space.node("A")
    before = space.store.dump()
    with pytest.raises(Refused) as caught:
        space.apply(op(op="rename_node", node=node, title="B"), op(op="delete_node", node=space.id))
    assert space.store.dump() == before
    event = caught.value.event
    assert event["refusal"]["code"] == "node.root"
    assert space.store.event(space.user, event["id"])["status"] == "refused"


def test_paging_skips_refused_events_unless_asked(space):
    a = space.node("A")
    for i in range(7):
        space.apply(op(op="rename_node", node=a, title=f"A{i}"))
    with pytest.raises(Refused):
        space.apply(op(op="delete_node", node=space.id))
    store = space.store
    seen, before = [], None
    while True:
        page = store.events(space.user, space_id=space.id, limit=3, before=before)
        seen += page["events"]
        before = page["next_before"]
        if before is None:
            break
    assert all(e["status"] == "applied" for e in seen)
    assert [e["id"] for e in seen] == sorted((e["id"] for e in seen), reverse=True)
    assert len(seen) == 9  # space creation, node creation, 7 renames
    inspector = store.events(space.user, space_id=space.id, include_refused=True)["events"]
    assert inspector[0]["status"] == "refused"


def test_events_by_node_with_and_without_descendants(space):
    a = space.node("A")
    b = space.node("B", parent=a)
    space.apply(op(op="rename_node", node=b, title="B2"))
    space.record(b)
    other = space.node("Other")
    space.apply(op(op="rename_node", node=other, title="O2"))
    store = space.store

    def ops(**kw):
        return [o["op"] for e in store.events(space.user, **kw)["events"] for o in e["operations"]]

    assert ops(node_id=a) == ["create_node", "create_node"]  # A's creation, and B's (A is parent)
    assert ops(node_id=a, descendants=True) == [
        "create_record",
        "rename_node",
        "create_node",
        "create_node",
    ]
    assert "rename_node" in ops(node_id=other)


def test_events_never_change_after_commit(space):
    space.node("A")
    frozen = space.store.all_events()
    build_history(space)
    assert space.store.all_events()[: len(frozen)] == frozen
    # And the store exposes no way to edit or delete one.
    names = [n for n in dir(space.store) if "event" in n.lower()]
    assert not [n for n in names if any(w in n for w in ("delete", "update", "edit", "remove"))]
