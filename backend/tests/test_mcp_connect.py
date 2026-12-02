"""Connections: one token, one space, one actor; only the token's hash is
stored; a removed connection is refused. Over HTTP: the token gate on /mcp,
the Origin gate on /mcp and /api, and the exact tool list."""

import anyio
import pytest
from mcp import Client

from conftest import V1, Agent, make_client
from conjury.kernel.store import NotFound

TOOLS = {
    "get_brief",
    "ask_questions",
    "propose_outline",
    "wait_for_user",
    "list_shapes",
    "create_node",
    "create_record",
    "set_cell",
    "link",
    "place",
    "unplace",
    "query",
    "recent_events",
    "post_message",
    "report_gap",
    "request_delete",
}


def test_the_tool_list(agent):
    async def names():
        async with Client(agent.server) as client:
            return {t.name for t in (await client.list_tools()).tools}

    assert anyio.run(names) == TOOLS


def test_only_the_hash_is_stored_and_removal_revokes(agent):
    dump = "\n".join(str(tuple(r)) for r in agent.store._all("SELECT * FROM agent_connections"))
    assert agent.token not in dump
    grants = agent.store._all("SELECT * FROM grants WHERE actor = ?", (agent.actor,))
    assert [(g["ability"], g["node_id"]) for g in grants] == [("edit", agent.space.id)]
    agent.connections.remove(agent.user, agent.conn.id)
    assert "unauthorised" in agent.fails("get_brief")
    assert agent.store._all("SELECT * FROM grants WHERE actor = ?", (agent.actor,)) == []
    events = agent.store.events(agent.user, space_id=agent.space.id)["events"]
    assert events[0]["operations"][0]["op"] == "revoke"


def test_one_token_one_space(agent):
    other = Agent(store=agent.store, visitor="visitor-two-0000000")
    # agent's token cannot read the other space; the tools take no space id.
    brief = agent.call("get_brief")
    assert brief["space"]["id"] == agent.space.id != other.space.id
    assert "not found" in agent.fails("query", node=other.space.id)
    # A stranger cannot connect an agent to someone else's space.
    with pytest.raises(NotFound):
        agent.connections.create(other.user, agent.space.id)


def _space_and_token(client):
    sid = client.post(
        "/api/spaces", json={"title": "lumen", "brief": "First contribution."}, headers=V1
    ).json()["space"]["id"]
    made = client.post(f"/api/spaces/{sid}/agents", headers=V1)
    assert made.status_code == 201
    return sid, made.json()


INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def test_http_token_gate_and_command():
    client, _ = make_client()
    with client:
        sid, made = _space_and_token(client)
        assert made["command"] == (
            "claude mcp add --transport http conjury http://127.0.0.1:8000/mcp "
            f'--header "Authorization: Bearer {made["token"]}"'
        )
        assert client.post("/mcp", json=INIT, headers=MCP_HEADERS).status_code == 401
        bad = {**MCP_HEADERS, "Authorization": "Bearer cj_nope"}
        assert client.post("/mcp", json=INIT, headers=bad).status_code == 401
        good = {**MCP_HEADERS, "Authorization": f"Bearer {made['token']}"}
        assert client.post("/mcp", json=INIT, headers=good).status_code == 200
        # The list never shows the token.
        listed = client.get(f"/api/spaces/{sid}/agents", headers=V1).json()
        assert made["token"] not in str(listed)
        # Removing it closes /mcp.
        cid = made["connection"]["id"]
        assert client.delete(f"/api/agents/{cid}", headers=V1).json()["revoked"] is True
        assert client.post("/mcp", json=INIT, headers=good).status_code == 401


def test_origin_gate():
    client, _ = make_client()
    with client:
        _, made = _space_and_token(client)
        evil = {"Origin": "http://evil.example"}
        assert client.get("/api/spaces", headers={**V1, **evil}).status_code == 403
        assert (
            client.post(
                "/mcp",
                json=INIT,
                headers={**MCP_HEADERS, **evil, "Authorization": f"Bearer {made['token']}"},
            ).status_code
            == 403
        )
        # The Vite dev origin, and clients that send no Origin, pass.
        vite = {"Origin": "http://localhost:5173"}
        assert client.get("/api/spaces", headers={**V1, **vite}).status_code == 200
        assert client.get("/api/spaces", headers=V1).status_code == 200


def test_presence(agent):
    assert agent.connections.presence(agent.space.id) == {"connected": False}
    agent.call("get_brief")
    p = agent.connections.presence(agent.space.id)
    assert p["connected"] is True and p["connection"] == agent.conn.id
    # The test clock ticks a second per read; 60 s later it has gone quiet.
    for _ in range(61):
        agent.store._clock()
    assert agent.connections.presence(agent.space.id) == {"connected": False}
