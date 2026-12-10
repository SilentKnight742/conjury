"""Session limits come from settings; going over says how to go on."""

import dataclasses

from conftest import Agent, settings


def limited(**kw) -> Agent:
    return Agent(cfg=dataclasses.replace(settings(), **kw))


def test_call_limit():
    agent = limited(agent_max_calls=2)
    agent.call("get_brief")
    agent.call("get_brief")
    assert "calls limit reached; create a new connection" in agent.fails("get_brief")


def test_write_outline_message_and_gap_limits():
    agent = limited(
        agent_max_writes=3, agent_max_outlines=1, agent_max_messages=1, agent_max_gaps=1
    )
    agent.call("report_gap", asked_for="x", missing="view")
    assert "gaps limit reached" in agent.fails("report_gap", asked_for="y", missing="view")
    agent.call("post_message", node=agent.space.id, text="hi", source="self")
    assert "messages limit reached" in agent.fails(
        "post_message", node=agent.space.id, text="again", source="self"
    )
    assert "writes limit reached" in agent.fails(
        "propose_outline",
        kind="initial",
        items=[{"title": "A", "reason": "r"}, {"title": "B", "reason": "r"}],
    )


def test_open_delete_requests_limit():
    agent = limited(agent_max_open_deletes=1)
    node = agent.space.node("Old")
    agent.call("request_delete", target_type="node", target_id=node, reason="x", source="self")
    assert "limit reached; create a new connection" in agent.fails(
        "request_delete", target_type="node", target_id=node, reason="y", source="self"
    )


def test_per_call_limits(agent):
    assert "validation error" in agent.fails("wait_for_user", timeout_s=601)
    assert "validation error" in agent.fails("recent_events", limit=51)
    assert "validation error" in agent.fails(
        "post_message", node=agent.space.id, text="x" * 4001, source="self"
    )
    assert "validation error" in agent.fails(
        "ask_questions", questions=[{"text": "q", "choices": ["a"] * 6}]
    )
