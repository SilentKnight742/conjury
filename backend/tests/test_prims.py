"""The primitives layer: expressions, sources, grant levels, proposals,
workspace and anchors, understanding, actions and runs, secrets, saving,
viewers, widgets, undo, and replay of everything that is evented."""

import dataclasses
import sys
import textwrap
import time

import pytest

from conftest import make_store, settings
from conjury.agent import Connections
from conjury.kernel import Refused
from conjury.prims import PrimError, Prims
from conjury.prims.base import SetGrantLevel
from conjury.prims.buffers import span_diff
from conjury.prims.code import parse_js, parse_python
from conjury.prims.expr import ExprError, evaluate

USER = "user:1"
PY = sys.executable


def build(tmp_path, **overrides):
    store = make_store()
    s = dataclasses.replace(settings(), **overrides)
    conns = Connections(store, s)
    prims = Prims(store, s, conns)
    user = store.user_actor("visitor-one-0000000")
    space = store.create_space(user, "Demo", "a demo")["operations"][0]["id"]
    root = tmp_path / "ws"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text(
        textwrap.dedent(
            """\
            def helper(x):
                return x * 2


            def main():
                return helper(21)


            class Greeter:
                def hello(self, name):
                    return "hi " + name
            """
        )
    )
    (root / "tests").mkdir()
    (root / "tests" / "test_app.py").write_text(
        "import sys\nsys.path.insert(0, 'src')\nfrom app import main\n\n\n"
        "def test_main():\n    assert main() == 42\n"
    )
    prims.workspace.set(user, space, str(root))
    prims.code.index(space)
    return store, prims, conns, user, space, root


def agent(conns, user, space, label="Claude Code"):
    info, _token = conns.create(user, space, label)
    return f"agent:{info['id']}"


# ---------- expressions ----------


def test_expressions():
    assert evaluate('status == "failed" and count > 0', {"status": "failed", "count": 2})
    assert evaluate("run.result.passed", {"run": {"result": {"passed": True}}}) is True
    assert evaluate('coalesce(x, "none")', {}) == "none"
    assert evaluate('text(3) + " stale"') == "3 stale"
    assert evaluate("1 / 0") is None
    assert evaluate('"a" in ["a", "b"]') is True
    for bad in ("__import__('os')", "x.__class__", "open('f')", "[i for i in x]", "lambda: 1"):
        with pytest.raises(ExprError):
            evaluate(bad, {"x": 1})


# ---------- sources, grants, proposals ----------


def test_sources_and_default_levels(tmp_path):
    _store, prims, conns, user, space, _ = build(tmp_path)
    a = agent(conns, user, space)
    core = prims.core
    assert core.source(user).kind == "user"
    assert core.source(a).label == "Claude Code"
    assert core.level(space, user, "keep_edit") == "allowed"
    assert core.level(space, a, "apply") == "allowed"
    assert core.level(space, a, "keep_edit", "path:src/app.py") == "confirm"
    assert core.level(space, a, "run:run_tests") == "allowed"
    assert core.level(space, "service:9", "run:run_tests") == "denied"


def test_grant_levels_most_specific_wins_and_only_the_person_sets_them(tmp_path):
    _store, prims, conns, user, space, _ = build(tmp_path)
    a = agent(conns, user, space)
    core = prims.core
    core.apply(
        user,
        space,
        [
            SetGrantLevel(
                op="set_grant_level",
                source="agent:*",
                ability="keep_edit",
                scope="path:src",
                level="allowed",
            ),
            SetGrantLevel(
                op="set_grant_level",
                source=a,
                ability="keep_edit",
                scope="path:src/app.py",
                level="denied",
            ),
        ],
    )
    assert core.level(space, a, "keep_edit", "path:src/other.py") == "allowed"
    assert core.level(space, a, "keep_edit", "path:src/app.py") == "denied"
    assert core.level(space, a, "keep_edit", "path:srcx/a.py") == "confirm"
    with pytest.raises(Refused) as e:
        core.apply(
            a, space, [SetGrantLevel(op="set_grant_level", source=a, ability="*", level="allowed")]
        )
    assert e.value.event["refusal"]["code"] == "grant.user_only"


# ---------- workspace and anchors ----------


def test_workspace_confinement(tmp_path):
    _store, prims, _conns, user, space, root = build(tmp_path)
    ws = prims.workspace
    for bad in ("../x", "/etc/passwd", ".git/config", "src/../../x"):
        with pytest.raises(PrimError):
            ws.resolve(space, bad, must_exist=False)
    (tmp_path / "outside.txt").write_text("secret")
    (root / "link").symlink_to(tmp_path)
    with pytest.raises(PrimError):
        ws.resolve(space, "link/outside.txt")
    with pytest.raises(PrimError):
        prims.workspace.set(user, space, "relative/path")


def test_python_and_js_anchors(tmp_path):
    _store, prims, _conns, _user, space, _ = build(tmp_path)
    ids = {a["id"] for a in prims.code.anchors(space)}
    assert {
        "src/app.py::helper",
        "src/app.py::main",
        "src/app.py::Greeter",
        "src/app.py::Greeter.hello",
    } <= ids
    assert prims.code.callees(space, "src/app.py::main") == ["src/app.py::helper"]
    assert "src/app.py::main" in prims.code.callers(space, "src/app.py::helper")
    js = parse_js(
        "export function a(x) {\n  return b(x)\n}\nconst b = (y) => {\n  return y\n}\n"
        "class C {\n  run(z) {\n    return a(z)\n  }\n}\n"
    )
    assert [(x["qual"], x["kind"]) for x in js] == [
        ("a", "function"),
        ("b", "function"),
        ("C", "class"),
        ("C.run", "method"),
    ]
    assert parse_python("def f(:\n") == []


# ---------- understanding and staleness ----------


def test_understanding_is_cached_by_content_and_goes_stale(tmp_path):
    _store, prims, conns, user, space, root = build(tmp_path)
    a = agent(conns, user, space)
    k = prims.knowledge
    main = {"type": "code", "id": "src/app.py::main"}
    k.write(a, space, main, "explanation", {"text": "doubles 21"})
    assert k.cached(space, main, "explanation")["value"] == {"text": "doubles 21"}
    k.write(user, space, main, "explanation", {"text": "returns 42"}, pinned=True)
    # Something main calls changes: main's entry is stale nearby.
    src = root / "src" / "app.py"
    src.write_text(src.read_text().replace("x * 2", "x + x"))
    prims.code.index(space)
    states = {(e["kind"], e["pinned"]): e["state"] for e in k.read(space, main)}
    assert states[("explanation", False)] == "stale_nearby"
    # main itself changes: stale; the person's pinned correction stays.
    src.write_text(src.read_text().replace("helper(21)", "helper(20) + 2"))
    prims.code.index(space)
    entries = k.read(space, main)
    assert entries[0]["pinned"] and entries[0]["value"] == {"text": "returns 42"}
    assert {e["state"] for e in entries} == {"stale"}
    assert k.cached(space, main, "explanation") is None
    assert len(k.stale(space)) == 2
    with pytest.raises(Refused):
        k.write(a, space, main, "explanation", {"text": "x"}, pinned=True)


def test_views_are_versioned(tmp_path):
    _store, prims, _conns, user, space, _ = build(tmp_path)
    k = prims.knowledge
    k.write_view(user, space, "map.layout", {"columns": 3})
    v2 = k.write_view(user, space, "map.layout", {"style": "rings"})
    assert v2["version"] == 2
    assert k.view(space, "map.layout")["spec"] == {"style": "rings"}
    assert k.view(space, "map.layout", 1)["spec"] == {"columns": 3}


# ---------- actions, runs, environments, secrets ----------


def env_with(prims, user, space, **commands):
    prims.actions.set_environment(
        user, space, "local", vars={"GREETING": "hello"}, commands=commands
    )


def test_run_tests_records_a_run_with_results(tmp_path):
    _store, prims, _conns, user, space, _ = build(tmp_path)
    env_with(
        prims,
        user,
        space,
        test={
            "argv": [PY, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider"],
            "undo": "read_only",
        },
    )
    started = prims.actions.call(user, space, "run_tests")
    run = prims.actions.wait(started["run"], 60)
    assert run["status"] == "done", run
    assert run["result"]["passed"] is True
    assert run["result"]["tests"][0]["id"] == "tests/test_app.py::test_main"
    assert run["source"]["kind"] == "user"
    out = prims.actions.output(space, run["id"])
    assert "passed" in "".join(c["text"] for c in out["chunks"])


def test_secrets_are_write_only_and_scrubbed(tmp_path):
    store, prims, _conns, user, space, _ = build(tmp_path)
    code = "import os; print('key=' + os.environ['API_KEY'], os.environ['GREETING'])"
    env_with(prims, user, space, show={"argv": [PY, "-c", code], "undo": "read_only"})
    prims.actions.set_secret(user, space, "local", "API_KEY", "s3cr3t-value")
    env = prims.actions.environment(space, "local")
    assert env["secrets"] == ["API_KEY"]
    assert "s3cr3t-value" not in str(env)
    run = prims.actions.wait(prims.actions.call(user, space, "show")["run"], 30)
    text = "".join(c["text"] for c in prims.actions.output(space, run["id"])["chunks"])
    assert "key=••••" in text and "hello" in text
    assert "s3cr3t-value" not in text
    for e in store.events_since(0) if hasattr(store, "events_since") else []:
        assert "s3cr3t-value" not in str(e)
    rows = store._all("SELECT operations FROM events")
    assert all("s3cr3t-value" not in r["operations"] for r in rows)


def test_agent_runs_follow_grant_levels_and_cancel(tmp_path):
    _store, prims, conns, user, space, _ = build(tmp_path)
    a = agent(conns, user, space)
    env_with(
        prims,
        user,
        space,
        deploy={"argv": [PY, "-c", "print('deployed')"], "undo": "inverse:rollback"},
        rollback={"argv": [PY, "-c", "print('rolled back')"], "undo": "none"},
        slow={"argv": [PY, "-c", "import time; time.sleep(30)"], "undo": "read_only"},
        risky={"argv": [PY, "-c", "print(1)"]},
    )
    # No undo declared: an agent's call becomes a pending proposal.
    got = prims.actions.call(a, space, "risky")
    assert got["status"] == "pending"
    # The person must confirm it themselves too.
    with pytest.raises(PrimError):
        prims.actions.call(user, space, "risky")
    accepted = prims.core.decide(user, space, got["proposal"], True)
    assert accepted["status"] == "accepted"
    run = prims.actions.wait(accepted["outcome"]["run"], 30)
    assert run["status"] == "done" and run["source"]["actor"] == a and run["on_behalf_of"] == user
    # An inverse is declared: undo runs it.
    deployed = prims.actions.wait(prims.actions.call(a, space, "deploy")["run"], 30)
    undone = prims.actions.undo(user, space, deployed["id"])
    back = prims.actions.wait(undone["run"], 30)
    assert back["action"] == "rollback" and back["undoes"] == deployed["id"]
    # Cancel stops the process.
    slow = prims.actions.call(a, space, "slow")
    time.sleep(0.5)
    prims.actions.cancel(user, space, slow["run"])
    assert prims.actions.wait(slow["run"], 10)["status"] == "cancelled"


def test_services_are_outside_data_and_denied_by_default(tmp_path):
    _store, prims, _conns, user, space, _ = build(tmp_path)
    from conjury.prims.base import AddService

    event = prims.core.apply(user, space, [AddService(op="add_service", label="GitHub webhook")])
    svc = f"service:{event['operations'][0]['id']}"
    assert prims.core.source(svc).label == "GitHub webhook"
    with pytest.raises(PrimError) as e:
        prims.actions.call(svc, space, "run_tests")
    assert e.value.code == "grant.denied"


# ---------- saving ----------


def test_person_typing_autosaves_and_can_be_undone(tmp_path):
    _store, prims, _conns, user, space, root = build(tmp_path)
    b = prims.buffers
    buf = b.open(space, "src/app.py")
    new = buf["text"].replace("x * 2", "x * 3")
    out = b.edit(user, space, "src/app.py", buf["version"], new)
    assert not out["dirty"]
    assert "x * 3" in (root / "src" / "app.py").read_text()
    change = b.history(space, "src/app.py")[0]
    assert change["source"]["kind"] == "user"
    b.undo(user, space, change["id"])
    assert "x * 2" in (root / "src" / "app.py").read_text()


def test_autosave_off_keeps_the_buffer_dirty(tmp_path):
    _store, prims, _conns, user, space, root = build(tmp_path)
    prims.workspace.set(user, space, str(root), autosave=False)
    b = prims.buffers
    buf = b.open(space, "src/app.py")
    out = b.edit(user, space, "src/app.py", buf["version"], buf["text"] + "\n# note\n")
    assert out["dirty"] and "# note" not in (root / "src" / "app.py").read_text()
    # The file changed on disk meanwhile: saving asks first.
    (root / "src" / "app.py").write_text("changed elsewhere\n")
    with pytest.raises(PrimError) as e:
        b.save(user, space, "src/app.py")
    assert e.value.code == "buffer.disk_changed"
    b.save(user, space, "src/app.py", force=True)
    assert "# note" in (root / "src" / "app.py").read_text()


def test_agent_edits_are_proposed_until_kept(tmp_path):
    _store, prims, conns, user, space, root = build(tmp_path)
    a = agent(conns, user, space)
    b = prims.buffers
    got = b.propose(a, space, "src/app.py", "return x * 4", "make it four", old="return x * 2")
    assert not got["kept"] and got["anchor"] == "src/app.py::helper"
    assert "x * 2" in (root / "src" / "app.py").read_text()
    # It shows on an editor as the proposed-edits layer.
    placed = prims.viewers.place(user, space, "editor", {"type": "file", "path": "src/app.py"})
    assert placed["layers"]["proposed_edits"][0]["edit"] == got["id"]
    kept = b.decide(user, space, got["id"], keep=True)
    assert kept["status"] == "kept"
    assert "x * 4" in (root / "src" / "app.py").read_text()
    # An agent cannot write a buffer directly.
    from conjury.prims.buffers import EditBuffer

    with pytest.raises(Refused):
        prims.core.apply(
            a, space, [EditBuffer(op="edit_buffer", path="src/app.py", start=0, old="", new="x")]
        )


def test_agent_edit_kept_where_a_grant_allows_unless_the_person_is_editing_it(tmp_path):
    _store, prims, conns, user, space, root = build(tmp_path)
    a = agent(conns, user, space)
    prims.core.apply(
        user,
        space,
        [
            SetGrantLevel(
                op="set_grant_level",
                source="agent:*",
                ability="keep_edit",
                scope="path:src",
                level="allowed",
            )
        ],
    )
    b = prims.buffers
    got = b.propose(
        a,
        space,
        None,
        "def hello(self, name):\n        return 'hey ' + name",
        "friendlier",
        anchor={"type": "code", "id": "src/app.py::Greeter.hello"},
    )
    assert got["kept"] and "'hey ' + name" in (root / "src" / "app.py").read_text()
    # The person types in helper; an agent edit to helper right after stays proposed.
    buf = b.open(space, "src/app.py")
    b.edit(user, space, "src/app.py", buf["version"], buf["text"].replace("x * 2", "x * 2  # mine"))
    got = b.propose(a, space, "src/app.py", "return x * 5", "five", old="return x * 2  # mine")
    assert not got["kept"] and got["why"] == "you were editing this function"


def test_span_diff():
    assert span_diff("abcdef", "abXYef") == (2, "cd", "XY")
    assert span_diff("abc", "abc") == (0, "", "")
    assert span_diff("", "new") == (0, "", "new")


# ---------- viewers, focus, layers ----------


def test_viewer_contract(tmp_path):
    _store, prims, conns, user, space, _ = build(tmp_path)
    a = agent(conns, user, space)
    v = prims.viewers
    placed = v.place(a, space, "diagram", {"type": "code", "id": "src/app.py::main"})
    assert placed["layers"]["calls"]["calls"] == ["src/app.py::helper"]
    filled = v.fill(
        a,
        space,
        placed["id"],
        "highlights",
        [
            {
                "anchor": {"type": "code", "id": "src/app.py::helper"},
                "kind": "hot",
                "tone": "attention",
                "label": "called often",
            }
        ],
    )
    item = filled["layers"]["highlights"][0]
    assert item["tone"] == "attention" and item["source"]["kind"] == "agent" and not item["stale"]
    with pytest.raises(Refused) as e:
        v.fill(a, space, placed["id"], "made_up", [])
    assert e.value.event["refusal"]["code"] == "viewer.layer"
    with pytest.raises(Refused):
        v.place(a, space, "log", {"type": "file", "path": "src/app.py"})
    with pytest.raises(Refused):
        v.place(a, space, "editor", {"type": "file", "path": "src/app.py"}, w=10, h=10)
    v.report(
        user,
        space,
        placed["id"],
        "selected",
        {"anchor": {"type": "code", "id": "src/app.py::helper"}},
    )
    assert v.focus(space)["anchor"]["id"] == "src/app.py::helper"
    v.save_state(user, space, placed["id"], {"scroll": 120})
    assert v.placement(space, placed["id"])["state"] == {"scroll": 120}
    with pytest.raises(PrimError):
        v.report(user, space, placed["id"], "action_asked", {"action": "deploy"})


# ---------- widgets ----------


def test_agent_widget_is_a_proposal_the_person_installs(tmp_path):
    _store, prims, conns, user, space, _ = build(tmp_path)
    a = agent(conns, user, space)
    spec = {
        "name": "todo_count",
        "title": "TODOs",
        "row": {"label": "TODOs", "value": "text(pending)"},
        "viewers": [{"viewer": "editor", "subject": {"type": "file", "path": "src/app.py"}}],
        "grants": [{"ability": "run:git_diff", "level": "allowed"}],
        "rules": [{"on": "manual", "do": {"run": "git_diff"}}],
    }
    saved = prims.widgets.save(a, space, spec)
    assert saved["status"] == "proposed"
    assert prims.viewers.placements(space) == []
    with pytest.raises(Refused):
        prims.core.apply(
            a,
            space,
            [
                __import__("conjury.prims.widgets", fromlist=["x"]).InstallWidget(
                    op="install_widget", widget=saved["widget"]
                )
            ],
        )
    installed = prims.widgets.install(user, space, saved["widget"])
    assert installed["status"] == "installed"
    assert len(prims.viewers.placements(space)) == 1
    assert prims.core.level(space, a, "run:git_diff") == "allowed"
    rows = prims.widgets.rows(space)
    assert rows[0]["label"] == "TODOs" and rows[0]["value"] == "0"
    with pytest.raises(PrimError):
        prims.widgets.save(
            a, space, {**spec, "rules": [{"on": "timer:5", "do": {"run": "git_diff"}}]}
        )
    with pytest.raises(PrimError):
        prims.widgets.save(a, space, {**spec, "row": {"label": "x", "value": "__import__('os')"}})


def test_tests_widget_runs_tests_on_edit_and_shows_its_row(tmp_path):
    _store, prims, _conns, user, space, _ = build(tmp_path)
    env_with(
        prims,
        user,
        space,
        test={
            "argv": [PY, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider"],
            "undo": "read_only",
        },
    )
    w = prims.widgets.install_builtin(user, space, "tests")
    placement = prims.viewers.placements(space)[0]
    assert placement["viewer"] == "test_runner"
    editor = prims.viewers.place(user, space, "editor", {"type": "file", "path": "src/app.py"})
    prims.viewers.report(user, space, editor["id"], "edit_made", {"path": "src/app.py"})
    run = prims.actions.runs(space, "run_tests")[0]
    assert run["source"]["actor"] == "system:rules" and run["on_behalf_of"] == user
    prims.actions.wait(run["id"], 60)
    row = prims.widgets.rows(space)[0]
    assert row["widget"] == w["id"] and row["value"] == "all passing" and row["tone"] == "good"
    results = prims.viewers.placement(space, placement["id"])["layers"]["results"]
    assert results["tests"][0]["status"] == "passed"


def test_deploy_rule_never_runs_without_a_yes(tmp_path):
    _store, prims, _conns, user, space, _ = build(tmp_path)
    prims.actions.set_environment(
        user,
        space,
        "production",
        commands={"deploy": {"argv": [PY, "-c", "print('up')"], "undo": "none"}},
    )
    w = prims.widgets.install_builtin(user, space, "deploy")
    with pytest.raises(PrimError) as e:
        prims.widgets.fire(user, space, w["id"], 0)
    assert e.value.code == "action.confirm"
    started = prims.widgets.fire(user, space, w["id"], 0, confirmed=True)
    assert prims.actions.wait(started["run"], 30)["status"] == "done"
    # A timer rule asking for it only proposes.
    got = prims.actions.call(
        "system:rules", space, "deploy", environment="production", on_behalf_of=user
    )
    assert got["status"] == "pending"


def test_explain_reuses_understanding_without_claude(tmp_path):
    _store, prims, _conns, user, space, _ = build(tmp_path, claude_bin="/nonexistent/claude")
    w = prims.widgets.install_builtin(user, space, "explain")
    assert w["status"] == "installed"
    anchor = {"type": "code", "id": "src/app.py::main"}
    first = prims.actions.wait(
        prims.actions.call(user, space, "explain", {"anchor": anchor})["run"], 30
    )
    assert first["result"]["kind"] == "outline" and not first["result"]["cached"]
    again = prims.actions.wait(
        prims.actions.call(user, space, "explain", {"anchor": anchor})["run"], 30
    )
    assert again["result"]["cached"]


# ---------- undo and replay ----------


def test_undo_through_events(tmp_path):
    store, prims, _conns, user, space, _ = build(tmp_path)
    v = prims.viewers
    v.set_focus(user, space, {"type": "code", "id": "src/app.py::main"})
    v.set_focus(user, space, {"type": "code", "id": "src/app.py::helper"})
    last = store._one("SELECT MAX(id) AS m FROM events")["m"]
    prims.undo.undo(user, space, last)
    assert v.focus(space)["anchor"]["id"] == "src/app.py::main"
    placed = v.place(user, space, "editor", {"type": "file", "path": "src/app.py"})
    ev = store._one("SELECT event_id FROM prim_viewers WHERE id = ?", (placed["id"],))["event_id"]
    prims.undo.undo(user, space, ev)
    assert v.placements(space) == []
    with pytest.raises(PrimError) as e:
        prims.undo.undo(user, space, 1)
    assert e.value.code in ("undo.none", "undo.unknown")


def test_everything_evented_replays(tmp_path):
    store, prims, conns, user, space, _root = build(tmp_path)
    a = agent(conns, user, space)
    env_with(prims, user, space, test={"argv": [PY, "-c", "print('ok')"], "undo": "read_only"})
    prims.actions.wait(prims.actions.call(user, space, "run_tests")["run"], 30)
    prims.knowledge.write(a, space, {"type": "code", "id": "src/app.py::main"}, "summary", {"t": 1})
    prims.knowledge.write_view(user, space, "v", {"a": 1})
    placed = prims.viewers.place(a, space, "editor", {"type": "file", "path": "src/app.py"})
    prims.viewers.fill(
        a,
        space,
        placed["id"],
        "notes",
        [{"anchor": {"type": "lines", "path": "src/app.py", "start": 1, "end": 2}}],
    )
    prims.viewers.set_focus(user, space, {"type": "file", "path": "src/app.py"})
    prims.buffers.propose(a, space, "src/app.py", "return x * 9", "nine", old="return x * 2")
    prims.widgets.install_builtin(user, space, "tests")
    buf = prims.buffers.open(space, "src/app.py")
    prims.buffers.edit(user, space, "src/app.py", buf["version"], buf["text"] + "\n")
    events = [store.event_by_id(r["id"]) for r in store._all("SELECT id FROM events ORDER BY id")]
    # A fresh store with the same layer, rebuilt from the log alone.
    other = make_store()
    Prims(other, settings(), Connections(other, settings()))
    other.replay(events)
    mine, theirs = store.dump(), other.dump()
    # Buffers are a cache of disk plus changes; their ids differ on replay.
    for d in (mine, theirs):
        d.pop("prim_buffers", None)
        for c in d["prim_buffer_changes"]:
            c.pop("buffer_id")
    assert mine == theirs
