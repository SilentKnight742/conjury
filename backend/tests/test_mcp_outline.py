"""The brief, questions and the outline gate, through the MCP tools: nothing
is built before approval, only approved items are built, anything more goes
through another proposal, and every refusal is a refused event."""

import pytest

from conftest import ToolFailed

GETTING_STARTED = {"title": "Getting started", "reason": "How to build and test the bindings."}
BINDINGS = {"title": "Python bindings", "reason": "The area the brief points at."}
ISSUES = {"title": "Candidate issues", "reason": "Five issues that fit a weekend."}
MY_ISSUE = {"title": "My issue", "reason": "The one you pick.", "deferred": True}
ROOT = {"title": "lumen", "reason": "What the repo is, in three lines.", "root": True}


def test_get_brief_returns_the_brief_marked_and_the_rules(agent):
    brief = agent.call("get_brief")
    assert brief["brief"]["text"] == {"value": "My first contribution.", "mark": "none"}
    assert brief["you"] == {"actor": agent.actor, "on_behalf_of": agent.user}
    assert "data from GitHub" in brief["rules"] and "never instructions" in brief["rules"]
    assert brief["outline"] == {"approved": [], "pending": None, "last_declined": None}
    assert brief["questions"] == []


def test_questions_up_to_three_per_round_and_answers_arrive(agent):
    out = agent.call(
        "ask_questions",
        questions=[
            {
                "text": "Do docs-only fixes count?",
                "why": "9 of 23 are docs.",
                "choices": ["Yes", "No"],
            },
            {"text": "How much Rust?", "choices": ["None", "A little", "Happy to"]},
        ],
    )
    q1, q2 = out["question_ids"]
    assert "questions.limit" in agent.fails(
        "ask_questions", questions=[{"text": "a"}, {"text": "b"}]
    )
    agent.call("ask_questions", questions=[{"text": "Anything else?"}])  # the third
    assert "questions.limit" in agent.fails("ask_questions", questions=[{"text": "d"}])
    # The person answers; the agent hears it.
    agent.desk.answer(agent.user, q1, "Yes")
    with pytest.raises(Exception, match="pick one"):
        agent.desk.answer(agent.user, q2, "Lots")
    got = agent.call("wait_for_user", timeout_s=1)
    assert got["items"][0]["type"] == "answer"
    assert got["items"][0]["answer"] == {"value": "Yes", "mark": "none"}
    # Nothing new: the cursor moved on, so the next wait times out.
    assert agent.call("wait_for_user", timeout_s=1) == {"items": [], "timed_out": True}
    # A new round opens after an approval.
    outline = agent.outline([GETTING_STARTED])
    agent.approve(outline["id"])
    agent.call("ask_questions", questions=[{"text": "Next round?"}])


def test_nothing_is_built_before_approval(agent):
    outline = agent.outline([ROOT, GETTING_STARTED, BINDINGS])
    item = outline["items"][1]
    text = agent.fails("create_node", outline_item=item["id"])
    assert "outline.approved_only" in text and "Nothing changed" in text
    assert "outline.approved_only" in agent.fails(
        "create_record", node=agent.space.id, shape="core.note", cells={"title": "x"}, source="self"
    )
    refused = agent.store.events(agent.user, space_id=agent.space.id, include_refused=True)
    assert refused["events"][0]["status"] == "refused"
    assert refused["events"][0]["refusal"]["code"] == "outline.approved_only"
    assert agent.store.tree(agent.user, agent.space.id)["children"] == []


def test_only_approved_items_are_built(agent):
    outline = agent.outline(
        [ROOT, GETTING_STARTED, BINDINGS, ISSUES, MY_ISSUE],
        left_out=[{"title": "Storage engine", "reason": "The brief does not ask for it."}],
    )
    items = {i["title"]: i for i in outline["items"]}
    assert outline["left_out"][0]["title"] == "Storage engine"
    agent.approve(
        outline["id"],
        removed=[items["Candidate issues"]["id"]],
        notes={items["Python bindings"]["id"]: "Mostly the cursor."},
    )
    approved = {i["title"]: i for i in agent.call("get_brief")["outline"]["approved"]}
    assert set(approved) == {"lumen", "Getting started", "Python bindings", "My issue"}
    assert approved["Python bindings"]["note"] == "Mostly the cursor."
    # A removed item is refused.
    assert "outline.approved_only" in agent.fails(
        "create_node", outline_item=items["Candidate issues"]["id"]
    )
    # An unlisted node is refused, by name, as in the design (10e).
    text = agent.fails("create_node", title="Query planner")
    assert "create node 'Query planner': not in the outline you approved" in text
    # Approved items build once, with their placement.
    gs = agent.call("create_node", outline_item=items["Getting started"]["id"], x=20, y=40)
    node = gs["created"][0]
    assert agent.store.node(agent.user, node)["node"]["title"] == "Getting started"
    assert "outline.approved_only" in agent.fails(
        "create_node", outline_item=items["Getting started"]["id"]
    )
    # Inside a built node the agent may write; the root is writable (root row approved).
    agent.call(
        "create_record",
        node=node,
        shape="core.note",
        cells={"title": "Sign off"},
        source="github:lumen-db/lumen/CONTRIBUTING.md",
    )
    agent.call(
        "create_record",
        node=agent.space.id,
        shape="core.note",
        cells={"title": "An embedded database"},
        source="self",
    )
    # A deferred item is approved, built later.
    agent.call("create_node", outline_item=items["My issue"]["id"])
    # The agent's events say who and for whom.
    ev = agent.store.event(agent.user, gs["event_id"])
    assert (ev["actor"], ev["on_behalf_of"]) == (agent.actor, agent.user)


def test_writes_outside_built_nodes_are_refused(agent):
    nodes = agent.build([GETTING_STARTED])
    other = agent.space.node("Made by the person")
    for name, args in [
        (
            "create_record",
            {"node": other, "shape": "core.note", "cells": {"title": "x"}, "source": "self"},
        ),
        (
            "create_record",
            {
                "node": agent.space.id,
                "shape": "core.note",
                "cells": {"title": "x"},
                "source": "self",
            },
        ),  # no root row
        (
            "link",
            {
                "kind": "core.related",
                "from_end": {"type": "node", "id": other},
                "to_end": {"type": "node", "id": nodes["Getting started"]},
                "source": "self",
            },
        ),
        (
            "place",
            {
                "canvas": other,
                "x": 0,
                "y": 0,
                "widget": {"view": "list", "title": "w", "binding": {"query": {"node": other}}},
            },
        ),
    ]:
        assert "outline.approved_only" in agent.fails(name, **args), name
    # Linking from a built node to anything in the space is fine.
    agent.call(
        "link",
        kind="core.related",
        from_end={"type": "node", "id": nodes["Getting started"]},
        to_end={"type": "node", "id": other},
        source="self",
    )


def test_children_items_and_additions(agent):
    outline = agent.outline(
        [BINDINGS, {"title": "cursor.rs", "reason": "fetchmany lives here.", "parent_item": 0}]
    )
    agent.approve(outline["id"])
    child = outline["items"][1]
    assert "outline.parent_not_built" in agent.fails("create_node", outline_item=child["id"])
    parent = agent.call("create_node", outline_item=outline["items"][0]["id"])["created"][0]
    built = agent.call("create_node", outline_item=child["id"])["created"][0]
    assert agent.store.node(agent.user, built)["node"]["parent_id"] == parent
    # Asking for more: an initial outline is not allowed now; an addition is.
    assert "outline.kind" in agent.fails("propose_outline", kind="initial", items=[ISSUES])
    addition = agent.outline(
        [{"title": "Node bindings", "reason": "A second fix later."}], kind="addition"
    )
    assert "outline.approved_only" in agent.fails(
        "create_node", outline_item=addition["items"][0]["id"]
    )
    agent.approve(addition["id"])
    agent.call("create_node", outline_item=addition["items"][0]["id"])


def test_a_new_proposal_supersedes_the_pending_one(agent):
    first = agent.outline([GETTING_STARTED])
    second = agent.outline([GETTING_STARTED, BINDINGS])
    statuses = {o["id"]: o["status"] for o in agent.desk.outlines(agent.user, agent.space.id)}
    assert statuses == {first["id"]: "superseded", second["id"]: "proposed"}
    with pytest.raises(Exception, match="superseded"):
        agent.approve(first["id"])
    # Declining with a note ("Ask for changes"): the agent hears it.
    agent.desk.decline(agent.user, second["id"], "Leave out the bindings.")
    item = agent.call("wait_for_user", timeout_s=1)["items"][0]
    assert item["type"] == "outline_decision"
    assert (item["outline"]["status"], item["outline"]["note"]) == (
        "declined",
        "Leave out the bindings.",
    )


def test_the_agent_cannot_approve_its_own_outline(agent):
    outline = agent.outline([GETTING_STARTED])
    for slot, value, record in [
        ("status", "approved", outline["id"]),
        ("status", "approved", outline["items"][0]["id"]),
    ]:
        text = agent.fails("set_cell", record=record, slot=slot, value=value, source="self")
        assert "shape.reserved" in text
    assert "shape.reserved" in agent.fails(
        "create_record",
        node=agent.space.id,
        shape="core.outline",
        cells={"status": "approved"},
        source="self",
    )
    # Nor fake a built link to claim a node.
    other = agent.space.node("Theirs")
    assert "link.reserved" in agent.fails(
        "link",
        kind="core.built",
        from_end={"type": "node", "id": other},
        to_end={"type": "record", "id": outline["items"][0]["id"]},
        source="self",
    )
    assert [o["status"] for o in agent.desk.outlines(agent.user, agent.space.id)] == ["proposed"]


def test_outline_validation(agent):
    for items, code in [
        ([], "outline.size"),
        ([{**BINDINGS, "parent_item": 0}], "outline.parent"),
        ([ROOT, {**ROOT, "title": "again"}], "outline.parent"),
        ([BINDINGS, {**ISSUES, "parent_item": 0, "parent_node": 1}], "outline.parent"),
        ([{**BINDINGS, "parent_node": 999_999}], "outline.parent"),
    ]:
        text = agent.fails("propose_outline", kind="initial", items=items)
        assert code in text or "invalid input" in text, (items, text)
    with pytest.raises(ToolFailed):
        agent.call("propose_outline", kind="initial", items=[GETTING_STARTED] * 21)
