"""G3 read models: the canvas, the space status, a record's history, the live
stream, widget field maps, and the v2 -> v3 database migration."""

import sqlite3

import anyio
import pytest

from conftest import V1, V2, Agent, make_client, settings
from conjury import views
from conjury.kernel import Store

GS = {"title": "Getting started", "reason": "How to build and test."}
MINE = {"title": "My issue", "reason": "The pick.", "deferred": True}


def built(agent: Agent) -> tuple[int, dict]:
    outline = agent.outline([GS, MINE])
    agent.approve(outline["id"])
    node = agent.call("create_node", outline_item=outline["items"][0]["id"], x=20, y=40)["created"][
        0
    ]
    return node, outline


def test_canvas_cards_ghosts_widgets_and_signals(agent):
    node, outline = built(agent)
    agent.call(
        "create_record",
        node=node,
        shape="contrib.guide",
        cells={"title": "Commits must be signed off", "important": True, "detail": "git commit -s"},
        source="github:lumen-db/lumen/CONTRIBUTING.md",
    )
    for i in range(3):
        agent.call(
            "create_record",
            node=node,
            shape="contrib.plan_step",
            cells={"title": f"Step {i}", "done": i == 0},
            source="self",
        )
    agent.call(
        "place",
        canvas=node,
        x=0,
        y=0,
        widget={
            "view": "checklist",
            "title": "Plan",
            "binding": {"query": {"node": node, "shape": "contrib.plan_step"}},
            "config": {"main": "title", "done": "done"},
        },
    )
    root = views.canvas(agent.store, agent.desk, agent.user, agent.space.id)
    card = root["children"][0]
    assert (card["title"], card["placement"]["x"], card["item"]) == (
        "Getting started",
        20,
        outline["items"][0]["id"],
    )
    assert card["lead"] is None or isinstance(card["lead"], str)
    assert [(s["severity"], s["label"], s["detail"]) for s in card["signals"]] == [
        ("watch", "Commits must be signed off", "git commit -s")
    ]
    assert card["signals"][0]["tainted"] is True
    assert card["signals"][0]["sources"] == ["github:lumen-db/lumen/CONTRIBUTING.md"]
    counts = {c["shape"]: c for c in card["counts"]}
    assert (counts["contrib.plan_step"]["n"], counts["contrib.plan_step"]["done"]) == (3, 1)
    assert counts["contrib.plan_step"]["many"] == "plan steps"
    # The deferred item is a dashed, approved-but-not-built card on the root.
    assert [(g["title"], g["state"], g["deferred"]) for g in root["ghosts"]] == [
        ("My issue", "approved", True)
    ]
    assert root["rollup"]["watch"] == 1
    inside = views.canvas(agent.store, agent.desk, agent.user, node)
    widget = inside["widgets"][0]
    assert (widget["config"], len(widget["records"])) == ({"main": "title", "done": "done"}, 3)
    assert widget["placement"]["target"]["type"] == "widget"
    assert any(r["signals"] for r in inside["widgets"][0]["records"]) is False


def test_proposed_items_show_as_proposed_ghosts(agent):
    built(agent)
    agent.outline([{"title": "Node bindings", "reason": "later"}], kind="addition")
    ghosts = views.canvas(agent.store, agent.desk, agent.user, agent.space.id)["ghosts"]
    assert {(g["title"], g["state"]) for g in ghosts} == {
        ("My issue", "approved"),
        ("Node bindings", "proposed"),
    }


def test_status(agent):
    st = views.status(agent.store, agent.desk, agent.connections, agent.user, agent.space.id)
    assert st["agent"] == {"connected": False}
    assert st["outline"] == {
        "pending": None,
        "approved": False,
        "nodes": 0,
        "built": 0,
        "waiting": [],
    }
    agent.call("ask_questions", questions=[{"text": "Docs?", "choices": ["Yes", "No"]}])
    built(agent)
    st = views.status(agent.store, agent.desk, agent.connections, agent.user, agent.space.id)
    assert st["agent"]["connected"] is True
    assert st["questions"]["open"] == 1
    assert (st["outline"]["nodes"], st["outline"]["built"]) == (2, 1)
    assert st["outline"]["waiting"] == []  # My issue is deferred
    assert st["last_agent_write"] is not None
    assert st["summary"] is None


def test_status_summary_is_the_root_records_lines(agent):
    root = {"title": "lumen", "root": True, "reason": "What it is."}
    agent.approve(agent.outline([root, GS])["id"])
    agent.call(
        "create_record",
        node=agent.space.id,
        shape="contrib.repository",
        cells={"name": "lumen", "lines": "An embedded database.\nAbout 180 open issues."},
        source="github:lumen-db/lumen/README.md",
    )
    st = views.status(agent.store, agent.desk, agent.connections, agent.user, agent.space.id)
    assert st["summary"]["text"] == "An embedded database.\nAbout 180 open issues."
    assert st["summary"]["source"] == "github:lumen-db/lumen/README.md"
    assert st["summary"]["tainted"] is True


def test_record_history(agent):
    node, _ = built(agent)
    rid = agent.call(
        "create_record",
        node=node,
        shape="contrib.plan_step",
        cells={"title": "Claim it"},
        source="self",
    )["created"][0]
    agent.call("set_cell", record=rid, slot="done", value=True, source="self")
    agent.space.record(node)  # another record: not in this history
    hist = views.record_history(agent.store, agent.user, rid)
    assert [e["operations"][0]["op"] for e in hist["events"]] == ["set_cell", "create_record"]
    assert hist["events"][0]["actor"] == agent.actor


def test_stream_frames_events_presence_and_resume(agent):
    _node, _ = built(agent)
    last = agent.store.all_events()[-1]["id"]

    async def collect(after, seconds):
        frames = []
        async for f in views.stream(agent.store, agent.connections, agent.space.id, after, seconds):
            frames.append(f)
        return frames

    frames = anyio.run(collect, 0, 0.3)
    events = [f for f in frames if f.startswith("id: ")]
    assert len(events) == len(
        [e for e in agent.store.all_events() if e["space_id"] == agent.space.id]
    )
    assert any("event: presence" in f and '"connected": true' in f for f in frames)
    # Resume after the last id: only new events, refused ones included.
    agent.fails("create_node", title="Query planner")
    frames = anyio.run(collect, last, 0.3)
    events = [f for f in frames if f.startswith("id: ")]
    assert len(events) == 1 and '"status": "refused"' in events[0]


def test_stream_route_and_permissions():
    client, _ = make_client()
    sid = client.post("/api/spaces", json={"title": "t", "brief": "b"}, headers=V1).json()["space"][
        "id"
    ]
    with client.stream("GET", f"/api/spaces/{sid}/stream?timeout=1", headers=V1) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    assert "event: event" in body and '"op": "create_space"' in body
    assert client.get(f"/api/spaces/{sid}/stream?timeout=1", headers=V2).status_code == 404
    with client.stream(
        "GET", f"/api/spaces/{sid}/stream?timeout=1", headers={**V1, "Last-Event-ID": "999"}
    ) as r:
        assert "event: event" not in "".join(r.iter_text())
    for path in (f"/api/nodes/{sid}/canvas", f"/api/spaces/{sid}/status"):
        assert client.get(path, headers=V1).status_code == 200
        assert client.get(path, headers=V2).status_code == 404


def test_widget_config_is_checked(agent):
    node, _ = built(agent)
    assert "validation error" in agent.fails(
        "place",
        canvas=node,
        x=0,
        y=0,
        widget={
            "view": "list",
            "title": "x",
            "binding": {"query": {"node": node}},
            "config": {"main": "Not A Slot"},
        },
    )
    assert "validation error" in agent.fails(
        "place",
        canvas=node,
        x=0,
        y=0,
        widget={
            "view": "list",
            "title": "x",
            "binding": {"query": {"node": node}},
            "config": {"colour": "title"},
        },
    )


def test_shapes_carry_labels(client):
    shapes = {s["key"]: s for s in client.get("/api/shapes").json()}
    assert shapes["contrib.code_reference"]["label"] == {"one": "file", "many": "files"}


def test_a_g2_database_is_migrated(tmp_path):
    path = str(tmp_path / "g2.db")
    store = Store(path)
    store.close()
    db = sqlite3.connect(path)
    db.execute("ALTER TABLE widgets DROP COLUMN config")
    db.execute("PRAGMA user_version = 2")
    db.commit()
    db.close()
    store = Store(path)
    cols = [r[1] for r in store._all("PRAGMA table_info(widgets)")]
    assert "config" in cols
    store.close()
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 1")
    db.commit()
    db.close()
    with pytest.raises(RuntimeError, match="older Conjury"):
        Store(path)
    assert settings()  # keep the import used
