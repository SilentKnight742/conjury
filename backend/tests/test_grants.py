"""Grants (hooks, single user): the owner grant, `can()` up the tree, refusals
without a grant, and both actor and on_behalf_of checked on writes."""

import pytest

from conftest import Space, op
from conjury.kernel import NotFound, Refused

AGENT = "agent:claude-code"


def test_creating_a_space_grants_its_owner(space):
    grants = space.store.dump()["grants"]
    assert [(g["actor"], g["ability"], g["node_id"]) for g in grants] == [
        (space.user, "own", space.id)
    ]
    deep = space.node("B", parent=space.node("A"))
    assert space.store.can(space.user, "edit", deep)  # inherited from the root
    assert not space.store.can("user:999", "view", deep)


def test_grants_on_a_subtree_only_reach_that_subtree(space):
    a = space.node("A")
    b = space.node("B")
    space.store.grant(space.user, space.id, AGENT, "edit", a)
    child = space.node("A1", parent=a)
    assert space.store.can(AGENT, "edit", child)
    assert not space.store.can(AGENT, "edit", b)
    space.apply(op(op="rename_node", node=child, title="ok"), actor=AGENT)
    with pytest.raises(Refused) as caught:
        space.apply(op(op="rename_node", node=b, title="no"), actor=AGENT)
    assert caught.value.event["refusal"]["code"] == "grant.denied"


def test_view_is_not_edit(space):
    space.store.grant(space.user, space.id, AGENT, "view", space.id)
    assert space.store.node(AGENT, space.id)
    with pytest.raises(Refused) as caught:
        space.apply(op(op="rename_node", node=space.id, title="x"), actor=AGENT)
    assert caught.value.event["refusal"]["code"] == "grant.denied"


def test_on_behalf_of_must_also_be_allowed(space, store):
    space.store.grant(space.user, space.id, AGENT, "edit", space.id)
    ok = space.apply(
        op(op="rename_node", node=space.id, title="x"), actor=AGENT, on_behalf_of=space.user
    )
    assert (ok["actor"], ok["on_behalf_of"]) == (AGENT, space.user)
    stranger = Space(store, "visitor-two-0000000").user
    with pytest.raises(Refused) as caught:
        space.apply(
            op(op="rename_node", node=space.id, title="y"), actor=AGENT, on_behalf_of=stranger
        )
    assert caught.value.event["refusal"]["code"] == "grant.denied"


def test_without_a_grant_writes_are_refused_and_reads_hidden(space):
    node = space.node("A")
    space.store.revoke_all(space.user, space.id)
    with pytest.raises(NotFound):
        space.apply(op(op="rename_node", node=node, title="x"))
    with pytest.raises(NotFound):
        space.store.node(space.user, node)
    assert space.store.spaces(space.user) == []


def test_only_an_owner_can_grant(space):
    space.store.grant(space.user, space.id, AGENT, "edit", space.id)
    with pytest.raises(Refused) as caught:
        space.store.grant(AGENT, space.id, "agent:other", "edit", space.id)
    assert caught.value.event["refusal"]["code"] == "grant.denied"
