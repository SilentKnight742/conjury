"""Links: endpoints must exist in this space, kinds constrain types, cycles
and fan-out; and a foreign id is refused exactly like a missing one."""

import pytest

from conftest import Space, op
from conjury.kernel import Refused


def link(space, kind, frm, to, **kw):
    return space.apply(op(op="link", kind=kind, **{"from": frm}, to=to, **kw))


def refused(space, *ops):
    with pytest.raises(Refused) as caught:
        space.apply(*ops)
    return caught.value.event["refusal"]


def test_link_kinds_constrain_endpoint_types(space):
    n = space.node()
    r = space.record(n)
    ok = link(
        space,
        "t.touches",
        {"type": "record", "id": r},
        {"type": "cell", "id": space.brief, "slot": "text"},
    )
    assert ok["operations"][0]["to"] == {"type": "cell", "id": space.brief, "slot": "text"}
    bad = refused(
        space,
        op(
            op="link",
            kind="t.touches",
            **{"from": {"type": "node", "id": n}},
            to={"type": "cell", "id": r, "slot": "title"},
        ),
    )
    assert bad["code"] == "link.type"
    assert (
        refused(
            space,
            op(
                op="link",
                kind="t.nope",
                **{"from": {"type": "node", "id": n}},
                to={"type": "node", "id": space.id},
            ),
        )["code"]
        == "link.kind_unknown"
    )


def test_endpoint_shape_rules(space):
    n = space.node()
    r = space.record(n)
    for frm, to, code in [
        ({"type": "cell", "id": r}, {"type": "node", "id": n}, "link.endpoint"),
        ({"type": "node", "id": n, "slot": "title"}, {"type": "node", "id": r}, "link.endpoint"),
        ({"type": "cell", "id": r, "slot": "nope"}, {"type": "node", "id": n}, "cell.unknown"),
        ({"type": "node", "id": n}, {"type": "node", "id": n}, "link.self"),
    ]:
        assert (
            refused(space, op(op="link", kind="core.related", **{"from": frm}, to=to))["code"]
            == code
        )


def test_duplicates_cycles_and_fan_out(space):
    a, b, c = space.node("A"), space.node("B"), space.node("C")
    node = lambda i: {"type": "node", "id": i}  # noqa: E731
    link(space, "core.related", node(a), node(b))
    assert (
        refused(space, op(op="link", kind="core.related", **{"from": node(a)}, to=node(b)))["code"]
        == "link.duplicate"
    )
    # Non-acyclic kinds may loop.
    link(space, "core.related", node(b), node(a))
    # t.part_of is acyclic with max_out 1.
    link(space, "t.part_of", node(a), node(b))
    link(space, "t.part_of", node(b), node(c))
    assert (
        refused(space, op(op="link", kind="t.part_of", **{"from": node(c)}, to=node(a)))["code"]
        == "link.cycle"
    )
    assert (
        refused(space, op(op="link", kind="t.part_of", **{"from": node(a)}, to=node(c)))["code"]
        == "link.max_out"
    )


def test_unlink(space):
    a, b = space.node("A"), space.node("B")
    lid = link(space, "core.related", {"type": "node", "id": a}, {"type": "node", "id": b})[
        "operations"
    ][0]["id"]
    space.apply(op(op="unlink", link=lid))
    assert space.store.dump()["links"] == []
    assert refused(space, op(op="unlink", link=lid))["code"] == "space.mismatch"


def test_endpoints_and_derived_from_must_be_in_this_space(space, store):
    other = Space(store, "visitor-two-0000000")
    foreign_node = other.node("Theirs")
    foreign_record = other.record(foreign_node)
    missing = 987_654
    mine = space.node("Mine")
    mine_record = space.record(mine)

    def attempt(**kw):
        return refused(space, op(op="link", kind="core.related", **kw))

    # A foreign id and a missing id are refused with the same code and the
    # same message shape: the refusal never says whether the id exists.
    for kind, foreign in (("node", foreign_node), ("record", foreign_record)):
        f = attempt(**{"from": {"type": "node", "id": mine}}, to={"type": kind, "id": foreign})
        m = attempt(**{"from": {"type": "node", "id": mine}}, to={"type": kind, "id": missing})
        assert f["code"] == m["code"] == "space.mismatch"
        assert f["message"] == f"{kind} {foreign} is not in this space"
        assert m["message"] == f"{kind} {missing} is not in this space"
        # Also as the `from` end.
        assert (
            attempt(**{"from": {"type": kind, "id": foreign}}, to={"type": "node", "id": mine})[
                "code"
            ]
            == "space.mismatch"
        )

    for record in (foreign_record, missing):
        derived = [{"record": record, "slot": "title"}]
        set_cell = refused(
            space,
            op(op="set_cell", record=mine_record, slot="title", value="x", derived_from=derived),
        )
        create = refused(
            space,
            op(
                op="create_record",
                node=mine,
                shape="core.note",
                cells={"title": "x"},
                derived_from=derived,
            ),
        )
        assert set_cell["code"] == create["code"] == "space.mismatch"
        assert set_cell["message"] == f"record {record} is not in this space"
    # Nothing about the other space leaked into the refused events' refusals.
    assert other.store.record(other.user, foreign_record)["cells"][0]["value"] == "A note"
