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
    "set_node",
    "create_section",
    "add_to_canvas",
    "place_node_card",
    "show_on_canvas",
    "add_widget",
    "remove_widget",
    "query",
    "recent_events",
    "post_message",
    "report_gap",
    "request_delete",
    "propose_task",
    "report_change",
    "report_test_run",
    "request_scope_change",
    "report_handoff",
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
        # The token is never in the command: it is pasted at a hidden prompt.
        assert made["token"] not in made["command"]
        # Works in zsh and bash; the prompt is typed once the servers connect.
        assert made["command"].endswith("&& claude --permission-mode default")
        # The command points Claude Code at the MCP address it shows.
        assert made["url"] == "http://127.0.0.1:8000/mcp"
        assert "export CONJURY_URL=http://127.0.0.1:8000 &&" in made["command"]
        assert "read -rs CONJURY_TOKEN" in made["command"] and "read -rsp" not in made["command"]
        assert made["start"] == "/mcp__conjury__map"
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
    gone = agent.connections.presence(agent.space.id)
    assert gone["connected"] is False
    # Gone quiet, it still says when it was last seen (the reconnect screen).
    assert gone["last_seen"] == p["last_seen"]
    described = agent.connections.describe(agent.conn.id)
    assert described["last_seen"] == p["last_seen"] and described["connected"] is False
    assert described["paused"] is False


def test_host_gate():
    """DNS rebinding: a page on evil.example resolved to 127.0.0.1 sends a
    same-origin GET with no Origin header, but its Host names evil.example."""
    client, _ = make_client()
    with client:
        _, made = _space_and_token(client)
        token = {"Authorization": f"Bearer {made['token']}"}
        for host in ("evil.example", "evil.example:8000", "localhost", "127.0.0.1:9999", ""):
            bad = {"Host": host}
            assert client.get("/api/spaces", headers={**V1, **bad}).status_code == 403, host
            r = client.post("/mcp", json=INIT, headers={**MCP_HEADERS, **token, **bad})
            assert r.status_code == 403, host
            assert client.get("/api/health", headers=bad).json() == {"detail": "Host not allowed."}
        for host in ("127.0.0.1:8000", "localhost:8000", "LOCALHOST:8000"):
            ok = {"Host": host}
            assert client.get("/api/spaces", headers={**V1, **ok}).status_code == 200, host
            r = client.post("/mcp", json=INIT, headers={**MCP_HEADERS, **token, **ok})
            assert r.status_code == 200, host


def test_allowed_hosts_from_the_environment(monkeypatch):
    from conjury.config import DEFAULT_HOSTS, load_settings

    monkeypatch.delenv("CONJURY_ALLOWED_HOSTS", raising=False)
    assert load_settings().allowed_hosts == DEFAULT_HOSTS == ("127.0.0.1:8000", "localhost:8000")
    monkeypatch.setenv("CONJURY_ALLOWED_HOSTS", " 127.0.0.1:9000, Localhost:9000 ")
    assert load_settings().allowed_hosts == ("127.0.0.1:9000", "localhost:9000")


def test_the_default_hosts_refuse_anything_else():
    import dataclasses

    from fastapi.testclient import TestClient

    from conftest import make_store, settings
    from conjury.api import create_app

    cfg = dataclasses.replace(settings(), allowed_hosts=("127.0.0.1:8000", "localhost:8000"))
    client = TestClient(create_app(store=make_store(), settings=cfg))
    assert client.get("/api/health").status_code == 403  # Host: testserver
    assert client.get("/api/health", headers={"Host": "127.0.0.1:8000"}).json() == {"ok": True}


def test_the_command_follows_the_public_url():
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from conftest import make_store, settings
    from conjury.api import create_app

    cfg = replace(settings(), public_url="http://127.0.0.1:8020")
    with TestClient(create_app(store=make_store(), settings=cfg)) as client:
        _, made = _space_and_token(client)
    assert made["url"] == "http://127.0.0.1:8020/mcp"
    assert "export CONJURY_URL=http://127.0.0.1:8020 &&" in made["command"]
