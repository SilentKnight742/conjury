"""Taint: outside values are tainted (`outside`), values derived from tainted
cells stay tainted (`derived`), agent writes with no source are tainted
(`agent`); only a user writing with no source and no derived_from clears it."""

from conftest import op

AGENT = "agent:claude-code"


def cell(space, record, slot="title"):
    rec = space.store.record(space.user, record)
    return next(c for c in rec["cells"] if c["slot"] == slot)


def test_outside_values_are_tainted_with_provenance(space):
    node = space.node()
    rid = space.record(node, source="github:lumen-db/lumen#431")
    c = cell(space, rid)
    assert (c["tainted"], c["mark"], c["source"]) == (True, "outside", "github:lumen-db/lumen#431")
    event = space.store.event(space.user, c["event_id"])
    assert event["tainted"] is True
    assert event["operations"][0]["id"] == rid  # provenance: the event that set it
    # Unset optional cells carry no taint.
    assert cell(space, rid, "body")["tainted"] is False


def test_derived_values_inherit_taint(space):
    node = space.node()
    outside = space.record(node, source="github:x")
    clean = space.record(node)
    derived = space.record(node, derived_from=[{"record": outside, "slot": "title"}])
    assert (cell(space, derived)["tainted"], cell(space, derived)["mark"]) == (True, "derived")
    from_clean = space.record(node, derived_from=[{"record": clean, "slot": "title"}])
    assert cell(space, from_clean)["tainted"] is False
    # Mixed inputs: one tainted input taints the result.
    mixed = space.record(
        node,
        derived_from=[{"record": clean, "slot": "title"}, {"record": outside, "slot": "title"}],
    )
    assert cell(space, mixed)["mark"] == "derived"
    ev = space.store.event(space.user, cell(space, mixed)["event_id"])
    assert ev["operations"][0]["derived_from"] == [
        {"record": clean, "slot": "title"},
        {"record": outside, "slot": "title"},
    ]


def test_agent_writes_with_no_source_are_tainted(space):
    node = space.node()
    space.store.grant(space.user, space.id, AGENT, "edit", space.id)
    rid = space.record(node, actor=AGENT)
    assert (cell(space, rid)["tainted"], cell(space, rid)["mark"]) == (True, "agent")
    # An agent overwriting a clean cell, with no source, still taints it.
    clean = space.record(node)
    space.apply(op(op="set_cell", record=clean, slot="title", value="By the agent"), actor=AGENT)
    assert (cell(space, clean)["tainted"], cell(space, clean)["mark"]) == (True, "agent")
    # An agent copying a clean value with derived_from is tainted too.
    copied = space.record(node, actor=AGENT, derived_from=[{"record": space.brief, "slot": "text"}])
    assert cell(space, copied)["mark"] == "agent"
    # With a source, the mark says where it came from.
    sourced = space.record(node, actor=AGENT, source="github:x")
    assert cell(space, sourced)["mark"] == "outside"


def test_only_a_plain_user_write_clears_taint(space):
    node = space.node()
    rid = space.record(node, source="github:x")
    # A user copying from a tainted cell does not clear it.
    space.apply(
        op(
            op="set_cell",
            record=rid,
            slot="title",
            value="mine",
            derived_from=[{"record": rid, "slot": "title"}],
        )
    )
    assert cell(space, rid)["mark"] == "derived"
    # A user writing with a source keeps it tainted.
    space.apply(op(op="set_cell", record=rid, slot="title", value="mine", source="web:docs"))
    assert cell(space, rid)["mark"] == "outside"
    # A user writing plainly clears it.
    space.apply(op(op="set_cell", record=rid, slot="title", value="mine"))
    c = cell(space, rid)
    assert (c["tainted"], c["mark"], c["source"]) == (False, None, None)


def test_links_carry_taint_and_events_record_it(space):
    a, b = space.node("A"), space.node("B")
    ev = space.apply(
        op(
            op="link",
            kind="core.related",
            **{"from": {"type": "node", "id": a}},
            to={"type": "node", "id": b},
            source="github:x",
        )
    )
    link = space.store.link(space.user, ev["operations"][0]["id"])
    assert (link["tainted"], link["mark"], link["source"]) == (True, "outside", "github:x")
    assert ev["tainted"] is True
    plain = space.apply(op(op="rename_node", node=a, title="A2"))
    assert plain["tainted"] is False
    # An event caused by a tainted event is tainted.
    caused = space.apply(op(op="rename_node", node=a, title="A3"), cause=ev["id"])
    assert caused["tainted"] is True
