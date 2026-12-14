"""G4, working on code: a task proposed from chat, approved by the person, a
task session bound to it; changes and test runs on the task's layer, edits
outside the scope refused until a scope request is approved; the handoff
checks git diff --stat against the scope; messages naming the issue go to
the task session. Plus the playbook, the prompts, the resume block and the
idle pause."""

import anyio
import pytest
from mcp import Client

from conftest import Agent, ToolFailed
from conjury.agent.tasks import clean_path, diff_counts, stat_files
from conjury.mcp_server import build_server

ROOT = {"title": "itsdangerous", "reason": "What it is.", "root": True}
CORE = {"title": "Signing", "reason": "Where the change lives."}
DIFF = """--- a/src/itsdangerous/signer.py
+++ b/src/itsdangerous/signer.py
@@ -10,3 +10,4 @@
 def sign(self, value):
-    return value + sep
+    value = want_bytes(value)
+    return value + self.sep
"""


class TaskSession:
    """A second connection on the same space, bound to a task."""

    def __init__(self, agent: Agent, task: int):
        self.agent = agent
        out = agent.desk.start_task_session(agent.user, task)
        self.token = out["token"]
        self.conn = agent.connections.authenticate(self.token)
        self.server = build_server(
            agent.store, agent.settings, agent.connections, agent.desk, token=self.token
        )

    def raw(self, name: str, **args):
        async def go():
            async with Client(self.server) as client:
                return await client.call_tool(name, args)

        return anyio.run(go)

    def call(self, name: str, **args) -> dict:
        result = self.raw(name, **args)
        if result.is_error:
            raise ToolFailed(result.content[0].text)
        return result.structured_content

    def fails(self, name: str, **args) -> str:
        result = self.raw(name, **args)
        assert result.is_error, result.structured_content
        return result.content[0].text


def mapped(agent: Agent) -> int:
    nodes = agent.build([ROOT, CORE])
    return nodes["Signing"]


def proposed(agent: Agent, layer: int, files=("src/itsdangerous/signer.py",)) -> int:
    msg = agent.desk.send_message(agent.user, layer, "take #12")["message_id"]
    out = agent.call(
        "propose_task",
        node=layer,
        issue=12,
        title="sign() accepts str",
        files=[*list(files), "tests/test_signer.py"],
        plan="1. coerce to bytes 2. test",
        reply_to=msg,
    )
    assert out["status"] == "proposed"
    return out["task_id"]


def started(agent: Agent) -> tuple[int, int, TaskSession]:
    layer = mapped(agent)
    task = proposed(agent, layer)
    agent.desk.decide_task(agent.user, task, True)
    return layer, task, TaskSession(agent, task)


def test_helpers():
    assert clean_path("./src/a.py") == "src/a.py"
    with pytest.raises(ValueError):
        clean_path("../etc/passwd")
    assert diff_counts(DIFF) == (2, 1)
    stat = """ src/itsdangerous/signer.py     |  3 ++-
 tests/{old.py => test_signer.py} | 12 ++++++++++++
 docs/a.rst => docs/b.rst       |  0
 3 files changed, 14 insertions(+), 1 deletion(-)"""
    assert stat_files(stat) == ["src/itsdangerous/signer.py", "tests/test_signer.py", "docs/b.rst"]


def test_the_playbook_is_served(agent):
    brief = agent.call("get_brief")
    assert brief["playbook"]["version"] == 3
    text = brief["playbook"]["text"]
    assert "Never end your turn" in text and "`diff`: draws code.diff" in text
    # v2: notes answered where they were written, cited answers, labelled
    # guesses, exact source and date forms, the root is the space.
    assert "Answer a note inside the node built from **that row**" in text
    assert "**Cite what you rely on**" in text and "first place it on that layer" in text
    assert '"Guess:"' in text
    assert '"github:pallets/itsdangerous/commit/62fde54"' in text and "2026-12-12T09:30:00Z" in text
    assert "Don't `create_node` the root" in text
    assert "experimental" in text
    assert '`"Explainer · signer.py"`' in text
    # v3: a question about scope unless the brief states it (run 2 asked none
    # and mapped Docs and Build and CI).
    assert "**Always ask about scope**" in text and "Library plus tests" in text
    assert "in brackets: `[1]`" in text
    assert brief["wait"] == {"timeout_s": 240, "pauses_after_idle_s": 600}
    assert brief["session"] == "mapping" and brief["task"] is None

    async def served():
        async with Client(agent.server) as client:
            prompts = {p.name for p in (await client.list_prompts()).prompts}
            task = await client.get_prompt("task", {"task": "7"})
            res = await client.read_resource("conjury://playbook")
            return prompts, task, res

    prompts, task, res = anyio.run(served)
    assert prompts == {"map", "task"}
    assert "task 7" in task.messages[0].content.text
    assert "Conjury playbook" in res.contents[0].text


def test_issue_summary_never_repeats_the_title(agent):
    layer = mapped(agent)
    cells = {"number": 12, "title": "sign() fails on str", "summary": "Sign() fails on str."}
    text = agent.fails(
        "create_record", node=layer, shape="code.issue", cells=cells, source="github:o/r#12"
    )
    assert "issue.summary_repeats_title" in text
    cells["summary"] = "sign('x') raises TypeError: it concatenates str and bytes"
    rec = agent.call(
        "create_record", node=layer, shape="code.issue", cells=cells, source="github:o/r#12"
    )["created"][0]
    text = agent.fails(
        "set_cell", record=rec, slot="summary", value="sign() fails on str", source="self"
    )
    assert "issue.summary_repeats_title" in text


def test_a_task_from_chat_to_handoff(agent):
    layer, _task, session = started(agent)
    # The mapping session hears the decision.
    items = agent.call("wait_for_user", timeout_s=1)["items"]
    assert any(i["type"] == "task_decision" and i["status"] == "approved" for i in items)
    brief = session.call("get_brief")
    assert brief["session"] == "task"
    assert brief["task"]["scope"] == ["src/itsdangerous/signer.py", "tests/test_signer.py"]
    # A task session only reports on its task.
    assert "task.session" in session.fails("create_node", parent=layer, title="x")
    # A change in scope: one Diff, placed in "#12 · changes", updated in place.
    first = session.call(
        "report_change", file="src/itsdangerous/signer.py", diff=DIFF, reason="coerce", step="1"
    )
    assert (first["added"], first["removed"], first["updated"]) == (2, 1, False)
    again = session.call(
        "report_change", file="./src/itsdangerous/signer.py", diff=DIFF, reason="coerce", step="1"
    )
    assert again == {**again, "diff_id": first["diff_id"], "updated": True}
    run = session.call(
        "report_test_run",
        title="pytest tests/test_signer.py",
        rows=[
            {"name": "test_sign_str", "result": "failed", "reason": "TypeError"},
            {"name": "test_sign_bytes", "result": "passed"},
        ],
        ran="python -m pytest tests/test_signer.py",
    )
    assert (run["passed"], run["failed"]) == (1, 1)
    canvas = agent.store._all(
        """SELECT s.title, p.view FROM placements p JOIN sections s ON s.id = p.section_id
           WHERE p.canvas_id = ? ORDER BY p.id""",
        (layer,),
    )
    assert [tuple(r) for r in canvas] == [("#12 · changes", "diff"), ("#12 · changes", "test_run")]
    # Diffs are agent-reported outside data: tainted.
    rec = agent.store.record(agent.user, first["diff_id"])
    assert next(c for c in rec["cells"] if c["slot"] == "diff")["mark"] == "outside"
    # Outside the scope: refused (recorded), until a scope request is approved.
    text = session.fails("report_change", file="src/itsdangerous/_json.py", diff=DIFF, reason="x")
    assert "task.out_of_scope" in text
    req = session.call(
        "request_scope_change", files=["src/itsdangerous/_json.py"], reason="shared helper"
    )
    assert req["status"] == "pending"
    agent.desk.decide_scope(agent.user, req["request_id"], True)
    got = session.call("wait_for_user", timeout_s=1)["items"]
    assert [i["type"] for i in got] == ["scope_decision"] and got[0]["status"] == "approved"
    # The mapping session never sees scope decisions.
    assert all(
        i["type"] != "scope_decision" for i in agent.call("wait_for_user", timeout_s=1)["items"]
    )
    session.call("report_change", file="src/itsdangerous/_json.py", diff=DIFF, reason="helper")
    # The handoff: a file outside the scope is flagged.
    stat = """ src/itsdangerous/signer.py | 3 ++-
 src/itsdangerous/_json.py  | 3 ++-
 setup.cfg                  | 1 +
 3 files changed"""
    out = session.call("report_handoff", stat=stat, summary="sign() takes str.", branch="fix-12")
    assert out["outside_scope"] == ["setup.cfg"]
    assert agent.desk.tasks(agent.user, agent.space.id)[0]["status"] == "handed_off"
    # The thread carries the cards.
    from conjury import layers

    cards = [
        m["card"]
        for m in layers.thread(agent.store, agent.user, agent.space.id, agent.desk)["messages"]
    ]
    types = [c["type"] for c in cards if c]
    assert types == ["task", "scope", "handoff"]
    assert [c for c in cards if c][-1]["outside"] == ["setup.cfg"]


def test_messages_naming_the_issue_go_to_the_task_session(agent):
    layer, _task, session = started(agent)
    agent.call("wait_for_user", timeout_s=1)  # the decision
    session.call("get_brief")  # the session is live
    agent.desk.send_message(agent.user, layer, "how is #12 going?")
    agent.desk.send_message(agent.user, layer, "what does the Signing area do?")
    to_task = [i["text"]["value"] for i in session.call("wait_for_user", timeout_s=1)["items"]]
    to_map = [
        i["text"]["value"]
        for i in agent.call("wait_for_user", timeout_s=1)["items"]
        if i["type"] == "message"
    ]
    assert to_task == ["how is #12 going?"]
    assert to_map == ["what does the Signing area do?"]


def test_a_task_needs_a_mapped_layer_and_the_mapping_session(agent):
    layer = mapped(agent)
    with pytest.raises(ToolFailed, match=r"task\.files"):
        agent.call("propose_task", node=layer, title="x", files=["../x"])
    # Not a task session: no reports.
    assert "task.no_session" in agent.fails("report_change", file="a.py", diff=DIFF, reason="x")
    task = proposed(agent, layer)
    # Not approved yet: no session.
    with pytest.raises(Exception, match=r"not_approved|proposed"):
        agent.desk.start_task_session(agent.user, task)


def test_the_task_route_for_the_script():
    from conftest import V1, make_client

    client, _ = make_client()
    space = client.post("/api/spaces", json={"title": "s", "brief": "b"}, headers=V1).json()
    assert client.get("/api/agent/task").status_code == 401
    token = client.post(f"/api/spaces/{space['space']['id']}/agents", headers=V1).json()["token"]
    got = client.get("/api/agent/task", headers={"Authorization": f"Bearer {token}"})
    assert got.status_code == 404  # a mapping token is not a task session


def test_resume_lists_what_is_left(agent):
    layer = mapped(agent)
    agent.desk.send_message(agent.user, layer, "what is in Signing?")
    resume = agent.call("get_brief")["resume"]
    assert [m["text"]["value"] for m in resume["unanswered_messages"]] == ["what is in Signing?"]
    msg = resume["unanswered_messages"][0]["message_id"]
    agent.call("post_message", node=layer, text="Two parts.", source="self", reply_to=msg)
    assert agent.call("get_brief")["resume"] is None


def test_an_idle_session_pauses_and_any_call_resumes(agent):
    clock = {"t": 1_800_000_000_000}
    agent.store._clock = lambda: clock["t"]
    agent.call("get_brief")  # active now
    clock["t"] += 601_000
    out = agent.call("wait_for_user", timeout_s=1)
    assert out["paused"] is True
    presence = agent.connections.presence(agent.space.id)
    assert presence == {**presence, "connected": False, "paused": True}
    assert presence["resume"] == "/mcp__conjury__map"
    agent.call("get_brief")
    assert agent.connections.presence(agent.space.id)["connected"] is True


def test_waiting_on_the_person_does_not_count_as_idle(agent):
    clock = {"t": 1_800_000_000_000}
    agent.store._clock = lambda: clock["t"]
    # An outline waiting for approval: an hour later, still waiting, not paused.
    outline = agent.outline([{"title": "lumen", "reason": "The repo.", "root": True}])
    clock["t"] += 3_600_000
    out = agent.call("wait_for_user", timeout_s=1)
    assert not out.get("paused")
    assert agent.connections.presence(agent.space.id)["connected"] is True
    # Approved: nothing waits on the person, so the idle clock runs again,
    # from when the waiting stopped counting.
    agent.approve(outline["id"])
    agent.call("wait_for_user", timeout_s=1)  # takes the approval
    clock["t"] += 601_000
    assert agent.call("wait_for_user", timeout_s=1)["paused"] is True


def test_open_questions_and_requests_count_as_waiting(agent):
    assert agent.desk.waiting_on_person(agent.space.id) is False
    agent.call("ask_questions", questions=[{"text": "Docs too?", "choices": ["Yes", "No"]}])
    assert agent.desk.waiting_on_person(agent.space.id) is True
    q = agent.desk.questions_view(agent.space.id)[0]
    agent.desk.answer(agent.user, q["id"], "Yes")
    assert agent.desk.waiting_on_person(agent.space.id) is False
