"""The scripted lumen run plays every stage through the real MCP tools."""

import importlib.util
import json
from pathlib import Path

from conjury import layers
from conjury.blocks import register_blocks
from conjury.kernel import Store

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "demo_lumen.py"


def load():
    spec = importlib.util.spec_from_file_location("demo_lumen", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_stage_plays(tmp_path, monkeypatch, capsys):
    demo = load()
    db = str(tmp_path / "demo.db")
    monkeypatch.setattr("sys.argv", ["demo", "--db", db, "--stages", ",".join(demo.STAGES)])
    demo.main()
    spaces = json.loads(capsys.readouterr().out.strip().splitlines()[-1])["spaces"]
    assert list(spaces) == demo.STAGES
    store = Store(db)
    register_blocks(store)
    user = store.user_actor(demo.VISITOR)
    space = spaces["wrapper"]
    titles = {
        r["title"]: r["id"]
        for r in store._all("SELECT id, title FROM nodes WHERE space_id = ?", (space,))
    }
    root = layers.layer(store, user, space)
    assert len(root["children"]) == 7 and len(root["edges"]) == 5
    # The root canvas: a landing card whose index matches its sections, the MAP.
    rc = layers.canvas(store, user, space)
    assert [i["title"] for i in rc["landing"]["index"]] == [s["title"] for s in rc["sections"]]
    assert {
        "What lumen is",
        "How a query travels",
        "MAP",
        "Files at the top",
        "Build and run",
        "Releases",
        "Explanations",
        "People",
        "Notes",
    } <= {s["title"] for s in rc["sections"]}
    blocks = {o["block"] for sec in rc["sections"] for o in sec["objects"]}
    assert blocks == {
        "explanation",
        "code",
        "list",
        "step",
        "map",
        "file",
        "command",
        "tracker",
        "person",
        "note",
        "issue",
        "ci",
    }
    # Every object that isn't code says which widget made it.
    for sec in rc["sections"]:
        for o in sec["objects"]:
            if o["block"] in ("explanation", "step", "list", "tracker", "person"):
                assert o["made_by"], o
    # Python bindings: its parts as node cards beside what they touch.
    pc = layers.canvas(store, user, titles["Python bindings"])
    cards = {c["title"]: c for c in pc["nodes"]}
    assert set(cards) == {"Python API", "Rust wrapper", "Tests", "Build", "Examples"}
    assert all(cards[t]["touches"] for t in ("Python API", "Rust wrapper", "Tests", "Build"))
    tags = [t for sec in pc["sections"] for o in sec["objects"] for t in o["tags"]]
    assert {t["tag"] for t in tags} >= {"#431", "#440", "#436", "#444"}
    assert all(t["tainted"] for t in tags)  # issue numbers came from GitHub
    # Go bindings is fog; Examples is empty; files are not layers.
    go = layers.canvas(store, user, titles["Go bindings"])
    assert all(s["fog"] for s in go["sections"]) and go["landing"]["cta"]["kind"] == "read"
    ex = layers.canvas(store, user, titles["Examples"])
    assert ex["landing"]["empty"] and ex["sections"] == []
    wrapper = layers.canvas(store, user, titles["Rust wrapper"])
    assert [o["node"]["title"] for o in wrapper["sections"][0]["objects"]] == [
        "lib.rs",
        "cursor.rs",
        "connection.rs",
    ]
    # The General thread: a reply with numbered wing cards from the canvas.
    thread = layers.thread(store, user, spaces["area"])["messages"]
    reply = thread[-1]
    assert [r["n"] for r in reply["refs"]] == [1, 2, 3, 4, 5]
    assert {r["object"]["block"] for r in reply["refs"]} == {"file"}
    # Placed widgets: Good first issues and CI on the root.
    placed = layers.canvas(store, user, spaces["placed"])
    titles = {s["title"]: s for s in placed["sections"]}
    assert titles["Good first issues"]["sub"] == "placed from Issues · 6"
    assert titles["CI · main"]["objects"][0]["block"] == "ci"
    assert titles["CI · main"]["signal"]["tone"] == "fail"
    # The Explainer's temporary section, and the widget built in the chat.
    ex_titles = {
        r["title"]: r["id"]
        for r in store._all("SELECT id, title FROM nodes WHERE space_id = ?", (spaces["explain"],))
    }
    ex = layers.canvas(store, user, ex_titles["Python bindings"])
    [tmp] = [s for s in ex["sections"] if s["temporary"]]
    assert ex["focus"] == tmp["id"] and tmp["objects"][0]["block"] == "codefile"
    cards = [
        m["card"] for m in layers.thread(store, user, spaces["explain"])["messages"] if m["card"]
    ]
    assert [c["type"] for c in cards][-2:] == ["widget", "gap"]
    assert cards[-2]["made_from"][0] == "GitHub pull requests"
    # Issue summaries describe the problem; they never repeat the title.
    for r in store._all(
        """SELECT r.id FROM records r JOIN shapes s ON s.id = r.shape_id
           WHERE s.name = 'issue' AND r.space_id = ?""",
        (spaces["placed"],),
    ):
        cells = {c["slot"]: c["value"] for c in store._record_view(r["id"])["cells"]}
        assert cells["summary"] and cells["title"].lower() not in cells["summary"].lower()
    # A ref carries what it is linked to, for the peek's chips.
    refs = layers.thread(store, user, spaces["explain"])["messages"]
    cursor = next(
        r
        for m in refs
        for r in m["refs"]
        if r["object"]["fields"].get("name", {}).get("value") == "cursor.rs"
    )
    rel = {(x["relation"], x["arrow"]) for x in cursor["related"]}
    assert {("issue", "↑"), ("PR", "↑"), ("called from", "←"), ("checked by", "↓")} <= rel
    # Nothing the agent tried was refused, in any stage.
    for sid in spaces.values():
        assert (
            store._all("SELECT id FROM events WHERE space_id = ? AND status = 'refused'", (sid,))
            == []
        )
    store.close()
