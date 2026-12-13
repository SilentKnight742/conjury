"""G3.5 read models: a layer of the map (edges and stubs projected from
connections declared at any depth, cards at every density, fog, the trail),
a layer's canvas, the widget rails, and search. Layers are generic: the
Rust wrapper part is a layer like any other."""

import pytest

from conftest import V1, V2, Space, make_client, op, settings
from conjury import layers
from conjury.agent import Connections, Desk
from conjury.kernel import BadInput


class Lumen:
    """A small lumen, built by the person straight on the kernel."""

    def __init__(self, store):
        self.space = sp = Space(store)
        self.store = store
        sp.apply(op(op="set_node", node=sp.id, kind="code.repo"))
        n = {}

        def node(title, parent, kind, explored="mapped"):
            ev = sp.apply(
                op(
                    op="create_node",
                    parent=parent,
                    title=title,
                    kind=kind,
                    explored=explored,
                )
            )
            n[title] = ev["operations"][0]["id"]
            return n[title]

        node("Python bindings", sp.id, "code.area")
        node("Query layer", sp.id, "code.area", "light")
        node("Storage engine", sp.id, "code.area", "light")
        node("Docs", sp.id, "code.area", "light")
        for part in ("Python API", "Rust wrapper", "Tests", "Build"):
            node(part, n["Python bindings"], "code.part")
        for f in ("connection.rs", "cursor.rs", "types.rs"):
            node(f, n["Rust wrapper"], "code.file", "light")
        node("executor.rs", n["Query layer"], "code.file", "light")
        self.n = n

        def link(kind, a, b, label=None):
            sp.apply(
                op(
                    op="link",
                    kind=kind,
                    label=label,
                    **{"from": {"type": "node", "id": n[a]}},
                    to={"type": "node", "id": n[b]},
                )
            )

        link("code.calls", "Python bindings", "Query layer", "execute(sql)")
        link("code.reads_writes", "Query layer", "Storage engine", "reads / writes pages")
        link("code.calls", "Python API", "Rust wrapper", "calls (PyO3)")
        link("code.checks", "Tests", "Python API")
        link("code.builds", "Build", "Rust wrapper", "compiles (maturin)")
        link("code.calls", "Rust wrapper", "Query layer", "next_rows(n)")
        link("code.creates", "connection.rs", "cursor.rs")
        link("code.uses", "cursor.rs", "types.rs")
        link("code.calls", "cursor.rs", "executor.rs", "Executor::next_rows")
        # Not a connection: never drawn.
        link("code.related", "Docs", "Python bindings")

    def profile(self, title, **cells):
        return self.space.record(self.n[title], shape="code.profile", cells=cells)

    def change(self, title, when, what, who=None):
        cells = {"when": when, "what": what, "as_of": "2026-12-07T10:00:00Z"}
        if who:
            cells["who"] = who
        return self.space.record(self.n[title], shape="code.change", cells=cells)


def by_title(layer, key="children"):
    return {c["title"]: c for c in layer[key]}


def names(layer, edge):
    ids = {c["id"]: c["title"] for c in layer["children"]}
    return ids[edge["from"]], ids[edge["to"]]


def test_the_root_layer_lifts_deep_connections(store):
    lu = Lumen(store)
    root = layers.layer(store, lu.space.user, lu.space.id)
    assert root["trail"] == [{"id": lu.space.id, "title": "lumen", "kind": "code.repo"}]
    assert root["depth"] == 1
    assert list(by_title(root)) == ["Python bindings", "Query layer", "Storage engine", "Docs"]
    edges = {names(root, e): e for e in root["edges"]}
    assert set(edges) == {
        ("Python bindings", "Query layer"),
        ("Query layer", "Storage engine"),
    }
    py_q = edges[("Python bindings", "Query layer")]
    # Three links lift to it (area, part and file level); the highest names it.
    assert (py_q["label"], len(py_q["links"]), py_q["style"]) == ("execute(sql)", 3, "code")
    assert root["stubs"] == []  # nothing leaves the repo
    # Docs is related to Python bindings, but related is not a connection.
    assert not any("Docs" in names(root, e) for e in root["edges"])


def test_an_area_layer_has_edges_stubs_and_fog(store):
    lu = Lumen(store)
    py = layers.layer(store, lu.space.user, lu.n["Python bindings"])
    assert [t["title"] for t in py["trail"]] == ["lumen", "Python bindings"]
    edges = {names(py, e): e for e in py["edges"]}
    assert set(edges) == {
        ("Python API", "Rust wrapper"),
        ("Tests", "Python API"),
        ("Build", "Rust wrapper"),
    }
    assert edges[("Tests", "Python API")]["style"] == "tooling"
    assert edges[("Build", "Rust wrapper")]["label"] == "compiles (maturin)"
    [stub] = py["stubs"]
    # The frame's own link (execute(sql)) is the root's edge; here the
    # wrapper's link names the stub. The deeper file link lands on it too.
    assert (stub["side"], stub["title"], stub["label"]) == ("out", "Query layer", "next_rows(n)")
    assert stub["explored"] == "light"
    assert stub["via"] == [lu.n["Rust wrapper"]]
    assert {t["title"] for t in stub["targets"]} == {"Query layer", "executor.rs"}
    cards = by_title(py)
    assert cards["Build"]["inside"] == {"count": 0, "label": None}
    assert cards["Rust wrapper"]["inside"] == {"count": 3, "label": "files"}


def test_every_node_with_children_is_a_layer_but_files_are_not(store):
    lu = Lumen(store)
    wrapper = layers.layer(store, lu.space.user, lu.n["Rust wrapper"])
    assert [t["title"] for t in wrapper["trail"]] == ["lumen", "Python bindings", "Rust wrapper"]
    assert wrapper["depth"] == 3
    # Its files are objects on its canvas, not cards on the map.
    assert wrapper["children"] == [] and wrapper["edges"] == []
    with pytest.raises(BadInput):
        layers.layer(store, lu.space.user, lu.n["cursor.rs"])
    with pytest.raises(BadInput):
        layers.canvas(store, lu.space.user, lu.n["cursor.rs"])
    stubs = {(s["side"], s["title"]): s for s in wrapper["stubs"]}
    assert set(stubs) == {("out", "Query layer"), ("in", "Python API"), ("in", "Build")}
    out = stubs[("out", "Query layer")]
    # cursor.rs's own link names it here, over the wrapper's.
    assert (out["label"], out["via"]) == ("Executor::next_rows", [lu.n["cursor.rs"]])
    assert {t["title"] for t in out["targets"]} == {"Query layer", "executor.rs"}
    assert (stubs[("in", "Build")]["style"], stubs[("in", "Build")]["via"]) == ("tooling", [])
    # Stubs come in from callers too.
    query = layers.layer(store, lu.space.user, lu.n["Query layer"])
    ins = {(s["side"], s["title"]) for s in query["stubs"]}
    assert ("in", "Python bindings") in ins


def test_cards_show_profile_activity_signals_and_pulse(store):
    lu = Lumen(store)
    lu.profile(
        "Python bindings",
        short="Python",
        summary="PyO3 wrapper",
        count=23,
        count_unit="files",
        activity=",".join(["0"] * 27 + ["1", "2", "3"]),
        as_of="2026-12-07T09:00:00Z",
    )
    lu.profile("cursor.rs", changed=True, change_note="cursor.rs")
    lu.profile("Query layer", activity="1,x,2")  # unreadable: no bars
    lu.change("cursor.rs", "2026-12-06T10:00:00Z", "@tkade changed cursor.rs", "@tkade")
    lu.change("Python API", "2026-12-04T10:00:00Z", "PR #402 merged", "@jlin")
    lu.change("Tests", "2026-12-01T10:00:00Z", "tests added", "@tkade")
    lu.change("Build", "2026-11-20T10:00:00Z", "old", "@mira")
    root = layers.layer(store, lu.space.user, lu.space.id)
    py = by_title(root)["Python bindings"]
    assert (py["short"], py["count"], py["count_unit"]) == ("Python", 23, "files")
    assert py["summary"]["value"] == "PyO3 wrapper" and py["summary"]["mark"] == "none"
    assert len(py["activity"]) == 30 and py["commits_30d"] == 6
    assert py["as_of"] == "2026-12-07T09:00:00+00:00"
    # Attention rolls up from cursor.rs.
    assert py["signal"] == "changed"
    assert py["badges"][0]["label"] == "changed · cursor.rs"
    # The pulse: the latest three changes in the subtree, and the people.
    assert [i["what"]["value"] for i in py["pulse"]["items"]] == [
        "@tkade changed cursor.rs",
        "PR #402 merged",
        "tests added",
    ]
    assert py["pulse"]["people"][0] == "@tkade"
    assert set(py["pulse"]["people"]) == {"@tkade", "@jlin", "@mira"}
    q = by_title(root)["Query layer"]
    assert q["activity"] is None and q["signal"] is None
    # Without a profile, the count is what is mapped inside.
    docs = by_title(root)["Docs"]
    assert (docs["count"], docs["short"], docs["pulse"]["items"]) == (0, "Docs", [])


def test_the_canvas_has_a_landing_card_sections_and_node_cards(store):
    lu = Lumen(store)
    sp, py = lu.space, lu.n["Python bindings"]
    lu.profile(
        "Python bindings",
        summary="Lets Python programs use lumen.",
        purpose="Lets Python programs use lumen: import lumen, open a file, run SQL.",
        core_idea="It follows PEP 249.",
    )
    files = sp.apply(
        op(op="create_section", canvas=py, title="Files", sub="Files widget · 3 files")
    )["operations"][0]["id"]
    notes = sp.apply(op(op="create_section", canvas=py, title="Notes", after=files))["operations"][
        0
    ]["id"]
    note = sp.record(py, shape="code.note", cells={"title": "check size=0"})
    sp.apply(
        op(op="place", canvas=py, target={"type": "record", "id": note}, section_id=notes),
        op(op="place_node_card", canvas=py, node=lu.n["Rust wrapper"], touches=[files]),
        op(op="move_section", section=notes, w=900, h=300),
    )
    canvas = layers.canvas(store, sp.user, py)
    landing = canvas["landing"]
    assert landing["path"] == ["lumen", "Python bindings"]
    assert landing["purpose"]["value"].startswith("Lets Python programs use lumen:")
    assert landing["core_idea"]["value"] == "It follows PEP 249."
    assert landing["index"] == [
        {"section": files, "title": "Files", "count": 0},
        {"section": notes, "title": "Notes", "count": 1},
    ]
    assert [p["title"] for p in landing["parts"]] == [
        "Python API",
        "Rust wrapper",
        "Tests",
        "Build",
    ]
    assert landing["cta"] is None and landing["empty"] is False
    by_id = {s["id"]: s for s in canvas["sections"]}
    assert (by_id[notes]["after"], by_id[notes]["w"], by_id[notes]["h"]) == (files, 900, 300)
    [obj] = by_id[notes]["objects"]
    assert (obj["block"], obj["fields"]["title"]["value"], obj["fresh"]) == (
        "note",
        "check size=0",
        None,  # the person placed it
    )
    cards = {c["title"]: c for c in canvas["nodes"]}
    assert cards["Rust wrapper"]["touches"] == [files]
    assert cards["Rust wrapper"]["contents"] == ["connection.rs", "cursor.rs", "types.rs"]
    assert cards["Tests"]["touches"] == []
    # A layer not read yet is fog, and offers to read it.
    query = layers.canvas(store, sp.user, lu.n["Query layer"])
    assert [s["title"] for s in query["sections"]] == ["How a call travels", "Files"]
    assert all(s["fog"] for s in query["sections"])
    assert {o["block"] for s in query["sections"] for o in s["objects"]} == {"fog"}
    assert query["landing"]["cta"]["kind"] == "read"
    # Fog file cards carry the names the profile lists.
    assert layers._fog_names("src/itsdangerous/serializer.py, _json.py") == [
        "serializer.py",
        "_json.py",
    ]
    assert layers._fog_names("src/itsdangerous/") == []
    named = layers._fog(2, "files", ["serializer.py", "_json.py"])[1]
    assert [o["fields"]["name"]["value"] for o in named["objects"]] == ["serializer.py", "_json.py"]
    assert named["sub"] == "2 files · names only"
    # Once the agent puts a section on a light layer, the fog goes.
    sp.apply(op(op="create_section", canvas=lu.n["Query layer"], title="Planner"))
    query = layers.canvas(store, sp.user, lu.n["Query layer"])
    assert [s["title"] for s in query["sections"]] == ["Planner"]
    # An empty layer says so.
    empty = layers.canvas(store, sp.user, lu.n["Tests"])
    assert empty["landing"]["empty"] and empty["landing"]["cta"]["kind"] == "ask"


def test_what_the_agent_adds_is_fresh_until_seen(store):
    from conftest import Agent

    agent = Agent(store)
    sp = agent.space
    s = sp.apply(op(op="create_section", canvas=sp.id, title="Notes"))["operations"][0]["id"]
    r = sp.record(sp.id, shape="code.note", cells={"title": "x"})
    sp.apply(
        op(op="place", canvas=sp.id, target={"type": "record", "id": r}, section_id=s),
        actor=agent.actor,
    )
    [obj] = layers.canvas(store, sp.user, sp.id)["sections"][0]["objects"]
    assert obj["fresh"] is not None
    layers.mark_seen(store, sp.user, sp.id)
    [obj] = layers.canvas(store, sp.user, sp.id)["sections"][0]["objects"]
    assert obj["fresh"] is None


def issues_widget(lu, **kw):
    sp = lu.space
    i431 = sp.record(
        lu.n["Python bindings"],
        shape="code.issue",
        cells={"number": 431, "title": "fetchmany ignores size"},
    )
    i440 = sp.record(
        lu.n["Python bindings"], shape="code.issue", cells={"number": 440, "title": "stub"}
    )
    for issue, f in ((i431, "cursor.rs"), (i440, "types.rs")):
        sp.apply(
            op(
                op="link",
                kind="code.touches",
                **{"from": {"type": "record", "id": issue}},
                to={"type": "node", "id": lu.n[f]},
            )
        )
    ev = sp.apply(
        op(
            op="create_widget",
            node=sp.id,
            view="list",
            title="Issues",
            icon="issues",
            badge="count",
            binding={
                "query": {"node": sp.id, "descendants": True, "shape": "code.issue"},
            },
            overlay={"link_kind": "code.touches", "tag": "#{number}", "badge": "{n} issues"},
            **kw,
        )
    )
    return ev["operations"][0]["id"], i431


def test_asked_widgets_tag_the_map_and_canvas(store):
    lu = Lumen(store)
    w, i431 = issues_widget(lu, scope="universal")
    root = by_title(layers.layer(store, lu.space.user, lu.space.id))
    assert {"label": "2 issues", "tone": "asked", "widget": w} in root["Python bindings"]["badges"]
    assert not any(b["tone"] == "asked" for b in root["Docs"]["badges"])
    # On the Rust wrapper's canvas, the cursor.rs tile carries #431.
    sp = lu.space
    s = sp.apply(op(op="create_section", canvas=lu.n["Rust wrapper"], title="Files"))["operations"][
        0
    ]["id"]
    sp.apply(
        op(
            op="place",
            canvas=lu.n["Rust wrapper"],
            target={"type": "node", "id": lu.n["cursor.rs"]},
            section_id=s,
            view="file",
        ),
        op(
            op="place",
            canvas=lu.n["Rust wrapper"],
            target={"type": "node", "id": lu.n["connection.rs"]},
            section_id=s,
            view="file",
        ),
    )
    canvas = layers.canvas(store, sp.user, lu.n["Rust wrapper"])
    [section] = canvas["sections"]
    objs = {o["node"]["title"]: o for o in section["objects"]}
    assert [t["tag"] for t in objs["cursor.rs"]["tags"]] == ["#431"]
    assert objs["cursor.rs"]["tags"][0]["record"] == i431
    assert objs["cursor.rs"]["tags"][0]["tainted"] is False  # the person typed it
    assert objs["connection.rs"]["tags"] == []
    assert canvas["focus"] is None
    # Removing the widget removes what it drew.
    sp.apply(op(op="delete_widget", widget=w))
    root = by_title(layers.layer(store, sp.user, sp.id))
    assert not any(b["tone"] == "asked" for b in root["Python bindings"]["badges"])
    canvas = layers.canvas(store, sp.user, lu.n["Rust wrapper"])
    assert all(o["tags"] == [] for o in canvas["sections"][0]["objects"])


def desk_for(store):
    cfg = settings()
    return Desk(store, Connections(store, cfg), cfg)


def test_the_rails_follow_the_layer(store):
    lu = Lumen(store)
    desk = desk_for(store)
    sp = lu.space
    w, _ = issues_widget(lu, scope="universal")
    # A layer widget inside Python bindings, only in file layers.
    sp.apply(
        op(
            op="create_widget",
            node=lu.n["Python bindings"],
            view="list",
            title="Hot files",
            icon="flag",
            binding={"records": [sp.record(lu.n["Python bindings"])]},
            layer_kind="code.file",
        ),
        op(
            op="create_widget",
            node=lu.n["Tests"],
            view="list",
            title="Test runs",
            icon="tests",
            binding={"query": {"node": lu.n["Tests"]}},
            scope="resource",
            resource={"type": "node", "id": lu.n["Tests"]},
        ),
    )
    root = layers.widgets(store, desk, sp.user, sp.id)
    assert [t["block"] for t in root["left"][0]["widgets"]] == ["overview"]
    assert [t["block"] for t in root["left"][1]["widgets"]] == ["search", "navigator", "activity"]
    assert [r["title"] for r in root["right"]] == ["Issues"]
    assert root["right"][0]["badge"] == {"type": "count", "n": 2}
    assert root["right"][0]["icon"] == "issues"
    area = layers.widgets(store, desk, sp.user, lu.n["Python bindings"])
    assert [t["block"] for t in area["left"][0]["widgets"]] == ["area_guide", "call_path"]
    # Selecting Tests (a child of the area) brings its resource widget.
    assert [r["title"] for r in area["right"]] == ["Issues", "Test runs"]
    cursor = layers.widgets(store, desk, sp.user, lu.n["cursor.rs"])
    assert [t["block"] for t in cursor["left"][0]["widgets"]] == [
        "file_view",
        "explain",
        "history",
    ]
    assert [r["title"] for r in cursor["right"]] == ["Issues", "Hot files"]
    # Outside Python bindings the layer widget is gone.
    exe = layers.widgets(store, desk, sp.user, lu.n["executor.rs"])
    assert [r["title"] for r in exe["right"]] == ["Issues"]
    assert w == exe["right"][0]["id"]


def test_search_finds_nodes_and_records(store):
    lu = Lumen(store)
    lu.space.record(
        lu.n["cursor.rs"],
        shape="code.code_reference",
        cells={"path": "bindings/python/src/cursor.rs", "name": "cursor.rs"},
    )
    lu.space.record(lu.n["Docs"], cells={"title": "100%_done notes"})
    hits = layers.search(store, lu.space.user, lu.space.id, "CURSOR")["hits"]
    assert [(h["type"], h["title"]) for h in hits] == [
        ("node", "cursor.rs"),
        ("record", "cursor.rs"),
    ]
    assert [t["title"] for t in hits[0]["trail"]] == [
        "lumen",
        "Python bindings",
        "Rust wrapper",
        "cursor.rs",
    ]
    # LIKE wildcards are literal.
    assert [h["title"] for h in layers.search(store, lu.space.user, lu.space.id, "%_")["hits"]] == [
        "100%_done notes"
    ]
    assert layers.search(store, lu.space.user, lu.space.id, "  ")["hits"] == []
    assert layers.search(store, lu.space.user, lu.space.id, "e", limit=2)["hits"][1:] != []


def test_rest_routes_check_visibility():
    client, _ = make_client()
    sid = client.post(
        "/api/spaces", json={"title": "lumen", "brief": "Map it."}, headers=V1
    ).json()["space"]["id"]
    area = client.post(
        f"/api/nodes/{sid}/children", json={"title": "Docs", "kind": "code.area"}, headers=V1
    )
    assert area.status_code == 422  # the root is a core.node: no area under it
    child = client.post(f"/api/nodes/{sid}/children", json={"title": "Docs"}, headers=V1).json()
    for path in (
        f"/api/nodes/{sid}/layer",
        f"/api/nodes/{sid}/layer/canvas",
        f"/api/nodes/{sid}/layer/widgets",
        f"/api/spaces/{sid}/search?q=doc",
    ):
        assert client.get(path, headers=V1).status_code == 200, path
        assert client.get(path, headers=V2).status_code == 404, path
    assert client.post(f"/api/nodes/{child['id']}/enter", headers=V2).status_code == 404
    first = client.post(f"/api/nodes/{child['id']}/enter", headers=V1).json()
    again = client.post(f"/api/nodes/{child['id']}/enter", headers=V1).json()
    assert (first["first"], again["first"], again["visit"]) == (True, False, first["visit"])
    assert client.get("/api/node-kinds").json()[0]["key"] == "code.area"
    assert client.post(f"/api/nodes/{sid}/seen", headers=V1).status_code == 200
    assert client.post(f"/api/nodes/{sid}/seen", headers=V2).status_code == 404


def test_the_person_moves_and_sizes_sections_over_rest():
    client, _ = make_client()
    sid = client.post(
        "/api/spaces", json={"title": "lumen", "brief": "Map it."}, headers=V1
    ).json()["space"]["id"]
    ev = client.post(
        f"/api/spaces/{sid}/apply",
        json={"operations": [{"op": "create_section", "canvas": sid, "title": "Notes"}]},
        headers=V1,
    ).json()
    section = ev["event"]["operations"][0]["id"] if "event" in ev else ev["operations"][0]["id"]
    url = f"/api/sections/{section}"
    assert client.patch(url, json={"x": 400, "y": 80}, headers=V1).status_code == 200
    assert client.patch(url, json={"w": 900, "h": 300}, headers=V1).status_code == 200
    got = client.get(f"/api/nodes/{sid}/layer/canvas", headers=V1).json()["sections"][0]
    assert (got["x"], got["y"], got["w"], got["h"]) == (400, 80, 900, 300)
    assert client.patch(url, json={"grow": True}, headers=V1).status_code == 200
    got = client.get(f"/api/nodes/{sid}/layer/canvas", headers=V1).json()["sections"][0]
    assert (got["w"], got["h"]) == (None, None)
    for bad in ({}, {"x": 1}, {"w": 10, "h": 10}, {"grow": True, "w": 900, "h": 300}, {"x": "a"}):
        assert client.patch(url, json=bad, headers=V1).status_code in (400, 422), bad
    assert client.patch(url, json={"x": 1, "y": 1}, headers=V2).status_code == 404


def test_a_record_above_the_layer_is_its_own_stub(store):
    lu = Lumen(store)
    sp = lu.space
    program = sp.record(sp.id, shape="code.outside", cells={"title": "a program using lumen"})
    sp.apply(
        op(
            op="link",
            kind="code.calls",
            label="import lumen",
            **{"from": {"type": "record", "id": program}},
            to={"type": "node", "id": lu.n["Python API"]},
        )
    )
    py = layers.layer(store, sp.user, lu.n["Python bindings"])
    stub = next(s for s in py["stubs"] if s["side"] == "in")
    assert (stub["record"], stub["node"], stub["title"], stub["label"]) == (
        program,
        None,
        "a program using lumen",
        "import lumen",
    )
    assert stub["via"] == [lu.n["Python API"]]
    # At the root it is the frame's own link: no edge, no stub.
    root = layers.layer(store, sp.user, sp.id)
    assert root["stubs"] == []
