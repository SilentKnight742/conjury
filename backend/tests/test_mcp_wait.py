"""wait_for_user: a long poll that wakes when the person acts, times out
quietly, resumes from the connection's cursor, and never hears another
space."""

import anyio
from mcp import Client

from conftest import Agent
from conjury.mcp_server import build_server


def test_wakes_when_the_person_writes(agent):
    agent.call("get_brief")  # present

    async def go():
        async with Client(agent.server) as client:

            async def person():
                await anyio.sleep(0.4)
                agent.desk.send_message(agent.user, agent.space.id, "Are you there?")

            async with anyio.create_task_group() as tg:
                tg.start_soon(person)
                started = anyio.current_time()
                result = await client.call_tool("wait_for_user", {"timeout_s": 10})
                took = anyio.current_time() - started
            return result.structured_content, took

    got, took = anyio.run(go)
    assert got["items"][0]["text"]["value"] == "Are you there?"
    assert 0.3 < took < 5


def test_times_out_and_resumes_after_reconnect(agent):
    assert agent.call("wait_for_user", timeout_s=1) == {"items": [], "timed_out": True}
    agent.call("get_brief")
    agent.desk.send_message(agent.user, agent.space.id, "While you were away")
    # A new MCP session with the same token (a reconnect) picks it up.
    again = build_server(
        agent.store, agent.settings, agent.connections, agent.desk, token=agent.token
    )

    async def go():
        async with Client(again) as client:
            return (await client.call_tool("wait_for_user", {"timeout_s": 1})).structured_content

    assert anyio.run(go)["items"][0]["text"]["value"] == "While you were away"
    assert agent.call("wait_for_user", timeout_s=1)["timed_out"] is True


def test_never_hears_another_space(agent):
    other = Agent(store=agent.store, visitor="visitor-two-0000000")
    other.call("get_brief")
    other.desk.send_message(other.user, other.space.id, "Not for you")
    assert agent.call("wait_for_user", timeout_s=1)["items"] == []
    # Its own agent's writes are not echoed back to it either.
    other.call("post_message", node=other.space.id, text="mine", source="self")
    items = other.call("wait_for_user", timeout_s=1)["items"]
    assert [i["text"]["value"] for i in items] == ["Not for you"]
