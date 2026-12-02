"""The one write path: batches are all-or-nothing, refusals are recorded as
events, `$ref`s resolve within a batch, and parse errors never reach it."""

import pytest
from pydantic import ValidationError

from conftest import op
from conjury.kernel import Refused
from conjury.kernel import ops as O
from conjury.kernel.store import REFUSAL_MAX


def test_a_batch_is_all_or_nothing(space):
    before = space.store.dump()
    with pytest.raises(Refused) as caught:
        space.apply(
            op(op="create_node", ref="a", parent=space.id, title="Getting started"),
            op(op="create_record", node="$a", shape="core.note", cells={"title": "ok"}),
            op(op="create_record", node="$a", shape="core.note", cells={"title": ""}),
        )
    assert space.store.dump() == before  # nothing half-written
    event = caught.value.event
    assert event["status"] == "refused"
    assert event["refusal"] == {"index": 2, "code": "cell.required", "message": "title: required"}
    assert event["space_id"] == space.id
    # The refused event keeps the batch as submitted, refs and all.
    assert event["operations"][1]["node"] == "$a"
    assert len(event["operations"]) == 3


def test_refs_resolve_and_the_event_holds_real_ids(space):
    event = space.apply(
        op(op="create_node", ref="a", parent=space.id, title="Python bindings"),
        op(op="create_node", ref="b", parent="$a", title="cursor.rs"),
        op(op="create_record", ref="r", node="$b", shape="core.note", cells={"title": "n"}),
        op(
            op="link",
            kind="core.related",
            **{"from": {"type": "record", "id": "$r"}},
            to={"type": "node", "id": "$a"},
        ),
    )
    a, b, r, link = (o["id"] for o in event["operations"])
    assert event["operations"][1]["parent"] == a
    assert event["operations"][2]["node"] == b
    assert event["operations"][3]["from"] == {"type": "record", "id": r}
    assert event["operations"][3]["to"] == {"type": "node", "id": a}
    assert space.store.link(space.user, link)["kind"] == "core.related"


def test_ref_errors(space):
    for ops, code in [
        (
            [op(op="create_record", node="$nope", shape="core.note", cells={"title": "x"})],
            "ref.unknown",
        ),
        (
            [
                op(op="create_node", ref="a", parent=space.id, title="x"),
                op(op="create_node", ref="a", parent=space.id, title="y"),
            ],
            "ref.duplicate",
        ),
        (
            [
                op(op="create_node", ref="a", parent=space.id, title="x"),
                op(op="set_cell", record="$a", slot="title", value="y"),
            ],
            "ref.type",
        ),
    ]:
        with pytest.raises(Refused) as caught:
            space.apply(*ops)
        assert caught.value.event["refusal"]["code"] == code


def test_operations_apply_in_order(space):
    node = space.node("Old")
    event = space.apply(
        op(op="rename_node", node=node, title="Middle"),
        op(op="rename_node", node=node, title="New"),
    )
    assert space.store.node(space.user, node)["node"]["title"] == "New"
    assert [o["title"] for o in event["operations"]] == ["Middle", "New"]


def test_refusal_messages_are_capped(space):
    long_title = "x" * 300
    with pytest.raises(Refused) as caught:
        space.apply(
            op(
                op="create_record",
                node=space.id,
                shape="t." + "a" * 39,
                cells={"title": long_title},
            )
        )
    assert len(caught.value.event["refusal"]["message"]) <= REFUSAL_MAX
    # A message built from long input is cut, not stored whole.
    from conjury.kernel.store import _Refuse

    assert len(_Refuse("x", "y" * 5000).message) == REFUSAL_MAX


def test_parse_errors_never_reach_apply():
    bad = [
        {"operations": []},
        {"operations": [{"op": "explode"}]},
        {"operations": [{"op": "create_node", "parent": 1, "title": ""}]},
        {"operations": [{"op": "create_node", "parent": 0, "title": "x"}]},
        {"operations": [{"op": "create_node", "parent": "1", "title": "x"}]},
        {"operations": [{"op": "create_node", "parent": 1, "title": "x", "extra": 1}]},
        {"operations": [{"op": "create_space", "title": "x"}]},  # internal only
        {"operations": [{"op": "grant", "actor": "user:2", "ability": "own", "node": 1}]},
        {"operations": [{"op": "set_cell", "record": 1, "slot": "Bad Slot"}]},
        {"operations": [{"op": "create_node", "parent": 1, "title": "x"}] * 201},
        {
            "operations": [
                {
                    "op": "place",
                    "canvas": 1,
                    "target": {"type": "node", "id": 2},
                    "x": 10**7,
                    "y": 0,
                }
            ]
        },
    ]
    for body in bad:
        with pytest.raises(ValidationError):
            O.Batch.model_validate(body)


def test_cause_must_be_an_applied_event_in_this_space(space, store):
    other = type(space)(store, "visitor-two-0000000")
    first = space.apply(op(op="rename_node", node=space.id, title="lumen db"))
    ok = space.apply(op(op="rename_node", node=space.id, title="lumen"), cause=first["id"])
    assert ok["cause_id"] == first["id"]
    foreign = other.apply(op(op="rename_node", node=other.id, title="t"))
    for cause in (foreign["id"], 999_999):
        with pytest.raises(Refused) as caught:
            space.apply(op(op="rename_node", node=space.id, title="x"), cause=cause)
        assert caught.value.event["refusal"]["code"] == "space.mismatch"


def test_on_behalf_of_is_stored(space):
    event = space.apply(op(op="rename_node", node=space.id, title="x"), on_behalf_of=space.user)
    assert event["on_behalf_of"] == space.user
    assert space.apply(op(op="rename_node", node=space.id, title="y"))["on_behalf_of"] is None
