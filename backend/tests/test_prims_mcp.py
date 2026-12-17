"""The 9 primitive tools at /mcp/prims, the person's routes under /api/prims,
and the headless in-app chat (with a stand-in for Claude Code)."""

import json
import os
import stat
import sys

import anyio
from mcp import Client

from conftest import V1, V2, make_client
from conjury.agent import Unauthorised
from conjury.prims.base import SetGrantLevel
from conjury.prims.mcp import build_prims_server
from test_prims import build

TOOLS = {
    "get_context",
    "query",
    "read_code",
    "describe",
    "apply",
    "propose_edit",
    "run_action",
    "read_run",
    "save_widget",
}


class PrimAgent:
    def __init__(self, tmp_path, **overrides):
        self.store, self.prims, self.conns, self.user, self.space, self.root = build(
            tmp_path, **overrides
        )
        info, self.token = self.conns.create(self.user, self.space, "Claude Code")
        self.actor = f"agent:{info['id']}"
        self.server = build_prims_server(self.prims, self.conns, token=self.token)

    def raw(self, tool, **args):
        async def go():
            async with Client(self.server) as client:
                return await client.call_tool(tool, args)

        return anyio.run(go)

    def call(self, tool, **args) -> dict:
        result = self.raw(tool, **args)
        assert not result.is_error, result.content[0].text
        return result.structured_content

    def fails(self, tool, **args) -> str:
        result = self.raw(tool, **args)
        assert result.is_error, result.structured_content
        return result.content[0].text

    def level(self, ability, level, scope="*"):
        self.prims.core.apply(
            self.user,
            self.space,
            [
                SetGrantLevel(
                    op="set_grant_level",
                    source="agent:*",
                    ability=ability,
                    scope=scope,
                    level=level,
                )
            ],
        )


def test_exactly_nine_tools(tmp_path):
    a = PrimAgent(tmp_path)

    async def names():
        async with Client(a.server) as client:
            return {t.name for t in (await client.list_tools()).tools}

    assert anyio.run(names) == TOOLS


def test_context_query_read_and_describe(tmp_path):
    a = PrimAgent(tmp_path)
    ctx = a.call("get_context")
    assert ctx["space"]["id"] == a.space
    assert ctx["you"]["kind"] == "agent"
    assert ctx["workspace"]["root"].endswith("ws")
    assert ctx["waiting_for_person"] == {"proposals": [], "edits": []}

    anchors = a.call("query", what="anchors", path="src/app.py")["anchors"]
    ids = {x["id"] for x in anchors}
    assert {"src/app.py::helper", "src/app.py::main", "src/app.py::Greeter.hello"} <= ids

    code = a.call("read_code", anchor="src/app.py::helper")
    assert code["text"].startswith("def helper")
    assert code["understanding"] == []
    lines = a.call("read_code", path="src/app.py", start=5, end=6)
    assert lines["lines"] == [5, 6] and "def main" in lines["text"]
    # What the person has typed but not saved is what the agent reads.
    a.prims.workspace.set(a.user, a.space, str(a.root), autosave=False)
    buf = a.prims.buffers.open(a.space, "src/app.py")
    a.prims.buffers.edit(a.user, a.space, "src/app.py", buf["version"], "# draft\n" + buf["text"])
    unsaved = a.call("read_code", path="src/app.py", start=1, end=1)
    assert unsaved["unsaved_changes"] is True and unsaved["text"] == "# draft"

    d = a.call("describe")
    names = {x["name"] for x in d["actions"]}
    assert {"run_tests", "explain", "parse_code", "chat"} <= names
    assert "editor" in {v["name"] for v in d["viewers"]}
    assert "create_record" in d["operations"]["kernel"]
    assert d["your_levels"]["apply"] == "allowed"
    assert d["your_levels"]["keep_edit"] == "confirm"
    # No tool reaches grants, secrets or installs.
    assert "set_grant_level" not in d["operations"]["primitives"]


def test_apply_stamps_the_source_and_refuses_what_is_not_the_agents(tmp_path):
    a = PrimAgent(tmp_path)
    out = a.call(
        "apply",
        operations=[{"op": "create_node", "parent": a.space, "title": "Notes"}],
    )
    node = out["created"][0]
    ev = a.store._one("SELECT actor FROM events WHERE id = ?", (out["event_id"],))
    assert ev["actor"] == a.actor

    out = a.call(
        "apply",
        operations=[
            {
                "op": "place_viewer",
                "viewer": "editor",
                "subject": {"type": "file", "path": "src/app.py"},
            },
            {"op": "set_focus", "anchor": {"type": "code", "id": "src/app.py::main"}},
            {
                "op": "write_understanding",
                "subject": {"type": "code", "id": "src/app.py::main"},
                "kind": "summary",
                "body": {"text": "Returns helper(21)."},
                "pinned": True,
            },
        ],
    )
    known = a.prims.knowledge.read(a.space, {"type": "code", "id": "src/app.py::main"})
    assert known[0]["state"] == "fresh" and known[0]["pinned"] is False
    assert a.prims.viewers.focus(a.space)["anchor"]["id"] == "src/app.py::main"

    for op in (
        {"op": "set_grant_level", "source": "agent:*", "ability": "apply", "level": "allowed"},
        {"op": "set_secret_name", "environment": "local", "name": "TOKEN"},
        {"op": "install_widget", "widget": 1},
        {"op": "edit_buffer", "path": "src/app.py", "start": 0, "old": "", "new": "x"},
    ):
        assert "apply.denied" in a.fails("apply", operations=[op])
    # The kernel's own rules still hold: agents never delete.
    assert "refused" in a.fails("apply", operations=[{"op": "delete_node", "node": node}])
    assert a.store._one("SELECT id FROM nodes WHERE id = ?", (node,)) is not None


def test_apply_at_confirm_becomes_a_proposal(tmp_path):
    a = PrimAgent(tmp_path)
    a.level("apply", "confirm")
    before = a.store._one("SELECT COUNT(*) AS n FROM nodes")["n"]
    out = a.call("apply", operations=[{"op": "create_node", "parent": a.space, "title": "Later"}])
    assert out["status"] == "pending"
    assert a.store._one("SELECT COUNT(*) AS n FROM nodes")["n"] == before
    assert a.call("get_context")["waiting_for_person"]["proposals"][0]["kind"] == "ops"
    decided = a.prims.core.decide(a.user, a.space, out["proposal"], True)
    assert decided["status"] == "accepted"
    row = a.store._one("SELECT actor FROM events WHERE id = ?", (decided["outcome"]["event_id"],))
    assert row["actor"] == a.actor  # still the agent's write, on the person's say-so
    assert a.store._one("SELECT COUNT(*) AS n FROM nodes")["n"] == before + 1
    a.level("apply", "denied")
    assert "grant.denied" in a.fails(
        "apply", operations=[{"op": "create_node", "parent": a.space, "title": "No"}]
    )


def test_propose_edit_run_action_read_run_save_widget(tmp_path):
    a = PrimAgent(tmp_path)
    a.prims.actions.set_environment(
        a.user,
        a.space,
        "local",
        commands={"test": {"argv": [sys.executable, "-m", "pytest", "-q", "-rA"]}},
    )
    edit = a.call(
        "propose_edit",
        path="src/app.py",
        old="return x * 2",
        new="return x + x",
        reason="same result, clearer",
    )
    assert edit["status"] == "pending"
    assert "x * 2" in (a.root / "src" / "app.py").read_text()

    out = a.call("run_action", name="run_tests", wait_s=60)
    assert out["status"] == "started"
    assert out["run_record"]["status"] == "done"
    assert out["run_record"]["result"]["passed"] == 1
    page = a.call("read_run", run_id=out["run"], limit=5)
    assert page["run"]["source"]["kind"] == "agent"
    assert page["output"]["chunks"]

    # The chat is the person's alone: an agent cannot start Claude sessions.
    assert "grant.denied" in a.fails("run_action", name="chat", inputs={"text": "hi"})
    # An action with no undo waits for the person's yes.
    a.prims.actions.set_environment(
        a.user, a.space, "local", commands={"deploy": {"argv": ["true"], "undo": "none"}}
    )
    assert a.call("run_action", name="deploy")["status"] == "pending"

    saved = a.call(
        "save_widget",
        spec={"name": "lint", "title": "Lint", "row": {"label": "Lint", "value": "'ok'"}},
    )
    assert saved["status"] == "proposed"
    assert a.prims.widgets.widget(a.space, saved["widget"])["status"] == "proposed"


def test_http_gate_on_mcp_prims_and_legacy_still_works():
    client, _ = make_client()
    init = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
    }
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    with client:
        sid = client.post(
            "/api/spaces", json={"title": "lumen", "brief": "First contribution."}, headers=V1
        ).json()["space"]["id"]
        token = client.post(f"/api/spaces/{sid}/agents", headers=V1).json()["token"]
        good = {**headers, "Authorization": f"Bearer {token}"}
        assert client.post("/mcp/prims", json=init, headers=headers).status_code == 401
        bad = {**headers, "Authorization": "Bearer cj_nope"}
        assert client.post("/mcp/prims", json=init, headers=bad).status_code == 401
        assert client.post("/mcp/prims", json=init, headers=good).status_code == 200
        assert client.post("/mcp", json=init, headers=good).status_code == 200


def test_person_routes(tmp_path):
    client, _store = make_client()
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text("def one():\n    return 1\n")
    with client:
        sid = client.post(
            "/api/spaces", json={"title": "lumen", "brief": "First contribution."}, headers=V1
        ).json()["space"]["id"]
        base = f"/api/prims/{sid}"
        assert (
            client.put(base + "/workspace", json={"root": str(root)}, headers=V1).status_code == 200
        )
        # Someone else's space is a 404, reads and writes alike.
        assert client.get(base, headers=V2).status_code == 404
        assert (
            client.put(base + "/workspace", json={"root": str(root)}, headers=V2).status_code == 404
        )
        assert client.post(base + "/index", headers=V1).status_code == 200
        anchors = client.get(base + "/anchors", headers=V1).json()["anchors"]
        assert [x["id"] for x in anchors] == ["src/app.py::one"]

        buf = client.post(base + "/buffers/open", json={"path": "src/app.py"}, headers=V1).json()
        r = client.put(
            base + "/buffers",
            json={
                "path": "src/app.py",
                "version": buf["version"],
                "text": "def one():\n    return 2\n",
            },
            headers=V1,
        )
        assert r.status_code == 200
        assert "return 2" in (root / "src" / "app.py").read_text()  # autosaved
        history = client.get(base + "/buffers/history", params={"path": "src/app.py"}, headers=V1)
        change = history.json()["changes"][0]["id"]
        assert client.post(base + f"/buffers/changes/{change}/undo", headers=V1).status_code == 200
        assert (
            "return 1"
            in client.get(base + "/buffers", params={"path": "src/app.py"}, headers=V1).json()[
                "text"
            ]
        )

        # Secrets go in and never come out.
        r = client.put(
            base + "/environments/local/secrets/API_TOKEN",
            json={"value": "s3cr3t-value"},
            headers=V1,
        )
        assert r.status_code == 200 and "s3cr3t" not in r.text
        envs = client.get(base + "/environments", headers=V1)
        assert "s3cr3t" not in envs.text and "API_TOKEN" in envs.text

        r = client.put(
            base + "/grants",
            json={
                "source": "agent:*",
                "ability": "keep_edit",
                "scope": "path:src/",
                "level": "allowed",
            },
            headers=V1,
        )
        assert r.json()["grants"][0]["level"] == "allowed"

        placed = client.post(
            base + "/viewers",
            json={"viewer": "editor", "subject": {"type": "file", "path": "src/app.py"}},
            headers=V1,
        ).json()
        moved = client.patch(base + f"/viewers/{placed['id']}", json={"size": "full"}, headers=V1)
        assert moved.json()["size"] == "full"
        rep = client.post(
            base + f"/viewers/{placed['id']}/report",
            json={
                "kind": "selected",
                "payload": {"anchor": {"type": "code", "id": "src/app.py::one"}},
            },
            headers=V1,
        )
        assert rep.json()["focus"]["anchor"]["id"] == "src/app.py::one"

        w = client.post(base + "/widgets/builtin/explain", headers=V1)
        assert w.status_code == 200
        assert client.get(base + "/widgets/rows", headers=V1).json()["rows"]
        # An action with no undo needs the person's confirmation.
        client.put(
            base + "/environments/local",
            json={"commands": {"deploy": {"argv": ["true"], "undo": "none"}}},
            headers=V1,
        )
        r = client.post(base + "/actions/deploy", json={}, headers=V1)
        assert r.status_code == 409 and r.json()["code"] == "action.confirm"
        ctx = client.get(base, headers=V1).json()
        assert ctx["focus"]["anchor"]["id"] == "src/app.py::one"


FAKE_CLAUDE = """\
#!{python}
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[1:]
config_path = argv[argv.index("--mcp-config") + 1]
with open(config_path) as f:
    config = json.load(f)
mode = oct(os.stat(config_path).st_mode & 0o777)
prompt = sys.stdin.read()
with open(os.path.join(here, "seen.json"), "w") as f:
    json.dump({{"argv": argv, "config": config, "config_path": config_path,
               "mode": mode, "prompt": prompt}}, f)
print(json.dumps({{"type": "system", "subtype": "init"}}))
print(json.dumps({{"type": "result", "subtype": "success", "is_error": False,
                  "result": "You asked: " + prompt.strip(), "num_turns": 1}}))
"""


def test_headless_chat_with_a_stand_in_claude(tmp_path):
    fake = tmp_path / "bin" / "claude"
    fake.parent.mkdir()
    fake.write_text(FAKE_CLAUDE.format(python=sys.executable))
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    a = PrimAgent(tmp_path, claude_bin=str(fake), public_url="http://127.0.0.1:8000")
    assert a.prims.chat.available()

    sent = a.prims.chat.send(a.user, a.space, "what does main do?")
    run = a.prims.actions.wait(sent["run"], timeout=30)
    assert run["status"] == "done", run
    assert run["result"]["reply"] == "You asked: what does main do?"

    seen = json.loads((tmp_path / "bin" / "seen.json").read_text())
    server = seen["config"]["mcpServers"]["conjury"]
    assert server["url"] == "http://127.0.0.1:8000/mcp/prims"
    token = server["headers"]["Authorization"].split()[1]
    assert token not in " ".join(seen["argv"])  # never on the command line
    assert seen["mode"] == "0o600"
    assert not os.path.exists(seen["config_path"])  # removed after the run
    assert seen["argv"][seen["argv"].index("--allowedTools") + 1] == "mcp__conjury"
    assert seen["argv"][seen["argv"].index("--tools") + 1] == ""
    # The run's token stops working when the run ends.
    try:
        a.conns.authenticate(token)
        raise AssertionError("the chat token outlived its run")
    except Unauthorised:
        pass
    # The reply is a message from the chat's own agent connection.
    reply = run["result"]["message"]
    ev = a.store._one(
        "SELECT actor FROM events WHERE space_id = ? ORDER BY id DESC LIMIT 1", (a.space,)
    )
    conn = a.store._one("SELECT connection_id FROM prim_chat WHERE space_id = ?", (a.space,))
    assert ev["actor"] in (f"agent:{conn['connection_id']}", "system:conjury")
    assert a.store._one("SELECT id FROM records WHERE id = ?", (reply,)) is not None


def test_chat_without_claude_says_so(tmp_path):
    a = PrimAgent(tmp_path, claude_bin=str(tmp_path / "no-such-claude"))
    assert not a.prims.chat.available()
    sent = a.prims.chat.send(a.user, a.space, "hello")
    run = a.prims.actions.wait(sent["run"], timeout=30)
    assert run["status"] == "failed"
    assert "CONJURY_CLAUDE_BIN" in run["error"]
