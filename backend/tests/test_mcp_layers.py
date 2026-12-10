"""G3.5 through the MCP tools: entering a node lets the agent map its next
layer lightly (and nothing deeper or sideways), the canvas is laid out by
Conjury and never moved by the agent, and asked widgets (fixed icons,
scopes, overlays, temporary sections) need an approved outline."""

from conftest import Agent
from conjury import layers

ROOT = {"title": "lumen", "reason": "What lumen is.", "root": True}
PY = {"title": "Python bindings", "reason": "You know Python."}
QUERY = {"title": "Query layer", "reason": "Where Python calls go."}


def mapped(agent: Agent) -> dict:
    """An approved outline (root row + two areas), built with kinds."""
    outline = agent.outline([ROOT, PY, QUERY])
    agent.approve(outline["id"])
    agent.call("set_node", node=agent.space.id, kind="code.repo")
    nodes = {}
    for item in outline["items"]:
        if item["root"]:
            continue
        out = agent.call("create_node", outline_item=item["id"], kind="code.area", explored="light")
        nodes[item["title"]] = out["created"][0]
    return nodes


def entered(agent: Agent, node: int) -> dict:
    agent.desk.enter(agent.user, node)
    items = agent.call("wait_for_user", timeout_s=1)["items"]
    return next(i for i in items if i["type"] == "entered")


def test_entering_a_node_lets_the_agent_map_its_next_layer(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    # Before the person goes in, its children are not allowed.
    text = agent.fails("create_node", parent=py, title="Rust wrapper", kind="code.part")
    assert "outline.approved_only" in text
    item = entered(agent, py)
    assert (item["node"], item["node_title"], item["explored"]) == (py, "Python bindings", "light")
    assert item["children"] == 0
    assert agent.call("get_brief")["entered"][0]["node"] == py
    # Now its direct children, their profile and connections, and its canvas.
    wrapper = agent.call(
        "create_node", parent=py, title="Rust wrapper", kind="code.part", explored="light"
    )["created"][0]
    api = agent.call("create_node", parent=py, title="Python API", kind="code.part")["created"][0]
    agent.call(
        "create_record",
        node=wrapper,
        shape="code.profile",
        cells={"short": "Rust", "count": 3, "count_unit": "files", "as_of": "2026-12-07T10:00Z"},
        source="github:lumen-db/lumen/bindings/python/src",
    )
    agent.call(
        "link",
        kind="code.calls",
        label="calls (PyO3)",
        from_end={"type": "node", "id": api},
        to_end={"type": "node", "id": wrapper},
        source="github:lumen-db/lumen/bindings/python",
    )
    s = agent.call("create_section", node=py, title="Files")["created"][0]
    agent.call("place_node_card", node=wrapper, touches=[s])
    agent.call("set_node", node=py, explored="mapped")
    layer = layers.layer(agent.store, agent.user, py)
    assert layer["node"]["explored"] == "mapped"
    assert {c["title"] for c in layer["children"]} == {"Rust wrapper", "Python API"}
    assert layer["edges"][0]["label"] == "calls (PyO3)"
    # The why is recorded: each child links to the visit.
    row = agent.store._one(
        "SELECT to_id FROM links WHERE kind = 'core.mapped' AND from_id = ?", (wrapper,)
    )
    assert row["to_id"] == agent.call("get_brief")["entered"][0]["visit"]


def test_deeper_or_sideways_needs_an_outline_addition(agent):
    nodes = mapped(agent)
    py, query = nodes["Python bindings"], nodes["Query layer"]
    entered(agent, py)
    wrapper = agent.call("create_node", parent=py, title="Rust wrapper", kind="code.part")[
        "created"
    ][0]
    # Deeper: a child of the mapped child (not entered).
    text = agent.fails("create_node", parent=wrapper, title="cursor.rs", kind="code.file")
    assert "create node 'cursor.rs': not in the outline you approved" in text
    # Sideways: a sibling of the entered node, or a child of a node not entered.
    assert "outline.approved_only" in agent.fails(
        "create_node", parent=agent.space.id, title="Node bindings", kind="code.area"
    )
    assert "outline.approved_only" in agent.fails(
        "create_node", parent=query, title="executor.rs", kind="code.file"
    )
    # The refused attempts are recorded.
    refused = agent.store._all("SELECT refusal FROM events WHERE status = 'refused'")
    assert len(refused) >= 3
    # The outline path still works for deeper nodes.
    outline = agent.outline(
        [{"title": "cursor.rs", "reason": "The bug is here.", "parent_node": wrapper}],
        kind="addition",
    )
    agent.approve(outline["id"])
    out = agent.call("create_node", outline_item=outline["items"][0]["id"], kind="code.file")
    assert agent.store.node(agent.user, out["created"][0])["node"]["parent_id"] == wrapper
    # Entering again is not a new go-ahead (no new item).
    agent.call("wait_for_user", timeout_s=1)  # the addition's approval
    agent.desk.enter(agent.user, py)
    assert agent.call("wait_for_user", timeout_s=1)["items"] == []


def test_the_reserved_mapped_link_cannot_be_written(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    entered(agent, py)
    visit = agent.call("get_brief")["entered"][0]["visit"]
    text = agent.fails(
        "link",
        kind="core.mapped",
        from_end={"type": "node", "id": nodes["Query layer"]},
        to_end={"type": "record", "id": visit},
        source="self",
    )
    assert "link.reserved" in text
    # A visit is the person's; the agent cannot fake one.
    assert "shape.reserved" in agent.fails(
        "create_record", node=py, shape="core.visit", cells={"node": py}, source="self"
    )


def test_the_canvas_is_intent_and_never_moved_by_the_agent(agent):
    nodes = mapped(agent)
    root = agent.space.id
    a = agent.call(
        "create_section",
        node=root,
        title="Files at the top",
        sub="Files widget",
        width=1100,
        columns=3,
    )["created"][0]
    b = agent.call("create_section", node=root, title="Build and run", after=a)["created"][0]
    rows = {r["id"]: dict(r) for r in agent.store._all("SELECT * FROM sections")}
    assert (rows[a]["width"], rows[a]["columns"], rows[a]["sub"]) == (1100, 3, "Files widget")
    assert rows[b]["after_id"] == a and rows[b]["x"] is None
    guide = agent.call(
        "create_record",
        node=root,
        shape="code.guide",
        cells={"title": "Run the tests", "kind": "command", "detail": "make test"},
        source="github:lumen-db/lumen/Makefile",
    )["created"][0]
    out = agent.call(
        "add_to_canvas", section=b, items=[{"target": {"type": "record", "id": guide}}]
    )
    placed = agent.store._one("SELECT * FROM placements WHERE id = ?", (out["created"][0],))
    assert (placed["view"], placed["made_by"]) == ("command", None)
    # Blocks are checked: unknown, wrong target, missing footer.
    person = agent.call(
        "create_record",
        node=root,
        shape="code.person",
        cells={"handle": "@tkade", "role": "Lead"},
        source="github:lumen-db/lumen/CODEOWNERS",
    )["created"][0]
    item = {"target": {"type": "record", "id": person}}
    assert "block.footer" in agent.fails("add_to_canvas", section=a, items=[item])
    assert "block.unknown" in agent.fails(
        "add_to_canvas", section=a, items=[{**item, "block": "gantt"}]
    )
    out = agent.call(
        "add_to_canvas", section=a, items=[{**item, "made_by": "Overview · CODEOWNERS"}]
    )
    # (The agent never moves or sizes: there is no tool for it.)
    # A node card sits on its parent's canvas.
    py = nodes["Python bindings"]
    agent.call("place_node_card", node=py, touches=[a, b])
    canvas = layers.canvas(agent.store, agent.user, root)
    card = next(n for n in canvas["nodes"] if n["id"] == py)
    assert card["touches"] == [a, b]
    assert "node_card.root" in agent.fails("place_node_card", node=root)
    # The canvas tools are gated like everything else: not in a node not built.
    other = agent.space.node("Made by the person")
    assert "outline.approved_only" in agent.fails("create_section", node=other, title="x")
    # Bad targets: cells and unknown sections.
    assert "canvas.target" in agent.fails(
        "add_to_canvas",
        section=b,
        items=[{"target": {"type": "cell", "id": guide, "slot": "title"}}],
    )
    assert "section.unknown" in agent.fails(
        "add_to_canvas", section=99999, items=[{"target": {"type": "record", "id": guide}}]
    )


def ask(agent: Agent, text="I want to contribute") -> int:
    return agent.desk.send_message(agent.user, agent.space.id, text)["message_id"]


ISSUES = {
    "title": "Issues",
    "icon": "issues",
    "view": "list",
    "badge": "count",
}


def test_add_widget_needs_an_approved_outline_and_a_fixed_icon(agent):
    agent.connections.touch(agent.conn)
    binding = {"query": {"node": agent.space.id}}
    assert "outline.approved_only" in agent.fails("add_widget", binding=binding, **ISSUES)
    mapped(agent)
    for icon in (
        "https://evil.example/icon.png",
        "data:image/svg+xml,<svg/>",
        "<svg onload=alert(1)></svg>",
        "rocket",
        "",
    ):
        text = agent.fails("add_widget", binding=binding, **{**ISSUES, "icon": icon})
        assert "invalid input" in text or "validation error" in text, icon
    msg = ask(agent)
    out = agent.call("add_widget", binding=binding, in_reply_to=msg, **ISSUES)
    w = out["created"][0]
    stored = agent.store._one("SELECT * FROM widgets WHERE id = ?", (w,))
    assert (stored["icon"], stored["scope"], stored["asked_in"], stored["node_id"]) == (
        "issues",
        "universal",
        msg,
        agent.space.id,
    )
    right = layers.widgets(agent.store, agent.desk, agent.user, agent.space.id)["right"]
    assert right[0]["asked_in"]["text"]["value"] == "I want to contribute"
    # in_reply_to is the person's own message, not the agent's.
    reply = agent.call("post_message", node=agent.space.id, text="On it.", source="self")
    assert "widget.asked_in" in agent.fails(
        "add_widget", binding=binding, in_reply_to=reply["message_id"], **ISSUES
    )
    # A layer widget names its node; a resource widget names its resource.
    assert "widget.node" in agent.fails("add_widget", binding=binding, scope="layer", **ISSUES)
    assert "widget.resource" in agent.fails(
        "add_widget", binding=binding, scope="resource", **ISSUES
    )
    assert "validation error" in agent.fails("add_widget", binding=binding, scope="task", **ISSUES)


def test_show_on_canvas_and_remove_widget(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    w = agent.call("add_widget", binding={"query": {"node": py}}, **ISSUES)["created"][0]
    note = agent.call(
        "create_record", node=py, shape="code.note", cells={"title": "Call path"}, source="self"
    )["created"][0]
    # A temporary section: in focus.
    agent.call("create_section", node=py, title="Python API")
    out = agent.call(
        "show_on_canvas",
        widget=w,
        node=py,
        title="Call path: fetchmany",
        items=[{"target": {"type": "record", "id": note}}],
    )
    canvas = layers.canvas(agent.store, agent.user, py)
    temp = next(s for s in canvas["sections"] if s["temporary"])
    keep = next(s for s in canvas["sections"] if not s["temporary"] and not s["fog"])
    assert canvas["focus"] == temp["id"] and temp["widget"] == w
    assert (temp["width"], temp["columns"]) == (860, 1) and not keep["temporary"]
    assert out["created"][0] == temp["id"]
    # The agent may clear its own temporary section's contents only by removing the widget.
    agent.call("remove_widget", widget=w)
    canvas = layers.canvas(agent.store, agent.user, py)
    assert [s["title"] for s in canvas["sections"] if not s["fog"]] == ["Python API"]
    assert canvas["focus"] is None
    assert "widget.unknown" in agent.fails("remove_widget", widget=w)


def test_resource_widget_lives_with_its_resource(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    rec = agent.call(
        "create_record", node=py, shape="core.note", cells={"title": "x"}, source="self"
    )["created"][0]
    out = agent.call(
        "add_widget",
        binding={"records": [rec]},
        scope="resource",
        resource={"type": "record", "id": rec},
        **{**ISSUES, "title": "About this note", "icon": "note"},
    )
    stored = agent.store._one("SELECT * FROM widgets WHERE id = ?", (out["created"][0],))
    assert (stored["node_id"], stored["resource_type"], stored["resource_id"]) == (
        py,
        "record",
        rec,
    )


def test_the_general_thread_refers_to_canvas_objects(agent):
    nodes = mapped(agent)
    py = nodes["Python bindings"]
    s = agent.call("create_section", node=py, title="Notes")["created"][0]
    note = agent.call(
        "create_record",
        node=py,
        shape="code.note",
        cells={"title": "<img src=x onerror=alert(1)>"},
        source="self",
    )["created"][0]
    placed = agent.call(
        "add_to_canvas", section=s, items=[{"target": {"type": "record", "id": note}}]
    )["created"][0]
    msg = ask(agent, "where do rows come from?")
    w = agent.call("add_widget", binding={"records": [note]}, **ISSUES)["created"][0]
    reply = agent.call(
        "post_message",
        node=py,
        text="From the cursor.",
        source="self",
        reply_to=msg,
        refs=[placed, placed],
        widget=w,
    )
    assert "message.refs" in agent.fails(
        "post_message", node=py, text="x", source="self", refs=[999999]
    )
    out = layers.thread(agent.store, agent.user, agent.space.id)
    assert out["thread"]["title"] == "General"
    last = out["messages"][-1]
    assert last["id"] == reply["message_id"] and last["layer"]["title"] == "Python bindings"
    [ref] = last["refs"]
    assert (ref["n"], ref["canvas"]["id"], ref["section"]) == (1, py, "Notes")
    assert ref["object"]["block"] == "note"
    assert ref["object"]["fields"]["title"]["value"] == "<img src=x onerror=alert(1)>"
    assert last["card"]["type"] == "widget" and last["card"]["id"] == w
    # The person attaches objects too.
    sent = agent.desk.send_message(agent.user, py, "and this one?", [placed])
    mine = layers.thread(agent.store, agent.user, agent.space.id)["messages"][-1]
    assert mine["id"] == sent["message_id"] and mine["refs"][0]["object"]["id"] == placed


def test_the_person_places_a_widget_and_keeps_a_temporary_section(agent):
    from conjury.kernel import ops as O

    nodes = mapped(agent)
    py = nodes["Python bindings"]
    issues = [
        agent.call(
            "create_record",
            node=py,
            shape="code.issue",
            cells={"number": n, "title": f"issue {n}", "labels": labels},
            source=f"github:lumen-db/lumen#{n}",
        )["created"][0]
        for n, labels in ((431, "good first issue, python"), (440, "python"), (452, "docs"))
    ]
    w = agent.call(
        "add_widget",
        binding={"records": issues},
        config={"filter": "labels", "made_from": ["GitHub issues", "list"]},
        **ISSUES,
    )["created"][0]
    ev = layers.place_widget(agent.store, agent.user, w, agent.space.id, None, "python")
    section = ev["operations"][0]
    assert (section["title"], section["sub"]) == ("python", "placed from Issues · 2")
    rail = layers.widgets(agent.store, agent.desk, agent.user, agent.space.id)["right"][0]
    assert rail["placed"]["section"] == section["id"]
    assert rail["asked_at"] == "lumen"
    assert rail["config"]["made_from"] == ["GitHub issues", "list"]
    canvas = layers.canvas(agent.store, agent.user, agent.space.id)
    placed = next(s for s in canvas["sections"] if s["id"] == section["id"])
    assert [o["made_by"] for o in placed["objects"]] == ["Issues widget", "Issues widget"]
    # Keep on canvas: a temporary section becomes lasting.
    tmp = agent.call(
        "show_on_canvas",
        widget=w,
        node=py,
        title="Call path",
        items=[{"target": {"type": "record", "id": issues[0]}, "made_by": "Issues widget"}],
    )["created"][0]
    agent.space.apply(O.MoveSection(op="move_section", section=tmp, keep=True))
    row = agent.store._one("SELECT temporary, widget_id FROM sections WHERE id = ?", (tmp,))
    assert (row["temporary"], row["widget_id"]) == (0, w)
    # Removing the widget removes what it placed.
    agent.call("remove_widget", widget=w)
    assert agent.store._all("SELECT id FROM sections WHERE widget_id = ?", (w,)) == []
