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
    file_space = spaces["file"]
    titles = {
        r["title"]: r["id"]
        for r in store._all("SELECT id, title FROM nodes WHERE space_id = ?", (file_space,))
    }
    root = layers.layer(store, user, file_space)
    assert len(root["children"]) == 7 and len(root["edges"]) == 5
    py = layers.layer(store, user, titles["Python bindings"])
    assert {s["title"] for s in py["stubs"]} == {"a program using lumen", "Query layer"}
    cursor = layers.layer(store, user, titles["cursor.rs"])
    assert [t["title"] for t in cursor["trail"]] == [
        "lumen",
        "Python bindings",
        "Rust wrapper",
        "cursor.rs",
    ]
    assert len(cursor["children"]) == 5
    canvas = layers.canvas(store, user, titles["Python bindings"])
    tags = [t for sec in canvas["sections"] for o in sec["objects"] for t in o["tags"]]
    assert {t["tag"] for t in tags} == {"#431", "#440", "#436", "#444"}
    assert all(t["tainted"] for t in tags)  # issue numbers came from GitHub
    # Nothing the agent tried was refused.
    assert (
        store._all("SELECT id FROM events WHERE space_id = ? AND status = 'refused'", (file_space,))
        == []
    )
    store.close()
