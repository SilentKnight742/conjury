"""The bad-input sweep for G2: odd arguments to every MCP tool, and odd
bodies to every new REST route, never crash: tools return an error result,
routes a 4xx."""

import random

from conftest import V1, Agent, make_client

ODD = [
    None,
    0,
    -1,
    2**63,
    1.5,
    float("nan"),
    True,
    "",
    "x" * 5000,
    "$ref",
    "\x00",
    [],
    [1, 2],
    {},
    {"a": {"b": {"c": []}}},
    "<script>",
    "' OR 1=1 --",
]
TOOLS = {
    "get_brief": [],
    "ask_questions": ["questions"],
    "propose_outline": ["kind", "items", "left_out"],
    "wait_for_user": ["timeout_s"],
    "list_shapes": [],
    "create_node": ["outline_item", "title", "parent", "kind", "explored"],
    "set_node": ["node", "kind", "explored"],
    "create_record": ["node", "shape", "cells", "source", "derived_from"],
    "set_cell": ["record", "slot", "value", "source", "derived_from"],
    "link": ["kind", "from_end", "to_end", "source", "label"],
    "create_section": ["node", "title", "sub", "width", "columns", "after"],
    "add_to_canvas": ["section", "items"],
    "place_node_card": ["node", "touches"],
    "show_on_canvas": ["widget", "node", "title", "items", "width", "columns"],
    "add_widget": [
        "title",
        "icon",
        "view",
        "binding",
        "scope",
        "node",
        "layer_kind",
        "resource",
        "overlay",
        "in_reply_to",
    ],
    "remove_widget": ["widget"],
    "query": ["node", "descendants", "shape", "linked_to", "where", "limit", "group_by"],
    "recent_events": ["node", "before", "limit"],
    "post_message": ["node", "text", "source", "kind", "reply_to", "refs", "widget", "gap"],
    "report_gap": ["asked_for", "missing", "node"],
    "request_delete": ["target_type", "target_id", "reason", "source"],
    "propose_task": ["node", "title", "files", "issue", "plan", "reason", "reply_to"],
    "report_change": ["file", "diff", "reason", "step"],
    "report_test_run": ["title", "rows", "ran", "excerpt"],
    "request_scope_change": ["files", "reason"],
    "report_handoff": ["stat", "summary", "branch"],
}


def test_tools_never_crash():
    agent = Agent()
    rng = random.Random(7)
    for name, params in TOOLS.items():
        for _ in range(6):
            args = {p: rng.choice(ODD) for p in params if rng.random() < 0.8}
            if name == "wait_for_user":
                args = {"timeout_s": rng.choice([0, -5, "x", None, 601])}
            result = agent.raw(name, **args)
            text = result.content[0].text if result.content else ""
            assert "internal error" not in text, (name, args, text)
    # The server still answers afterwards.
    assert agent.call("get_brief")["space"]["id"] == agent.space.id


def test_new_routes_never_500():
    client, _ = make_client()
    sid = client.post("/api/spaces", json={"title": "t", "brief": "b"}, headers=V1).json()["space"][
        "id"
    ]
    routes = [
        ("post", f"/api/spaces/{sid}/agents"),
        ("post", "/api/questions/{id}/answer"),
        ("post", "/api/outlines/{id}/approve"),
        ("post", "/api/outlines/{id}/decline"),
        ("post", "/api/nodes/{id}/messages"),
        ("post", "/api/delete-requests/{id}/confirm"),
        ("post", "/api/delete-requests/{id}/decline"),
        ("post", f"/api/spaces/{sid}/query"),
        ("get", "/api/nodes/{id}/attention"),
        ("get", "/api/nodes/{id}/messages"),
        ("get", "/api/spaces/{id}/gaps"),
        ("get", "/api/spaces/{id}/outlines"),
        ("get", "/api/spaces/{id}/questions"),
        ("get", "/api/spaces/{id}/delete-requests"),
        ("get", "/api/spaces/{id}/agent"),
        ("delete", "/api/agents/{id}"),
        # G3.5: the three spaces.
        ("get", "/api/nodes/{id}/layer"),
        ("get", "/api/nodes/{id}/layer/canvas"),
        ("get", "/api/nodes/{id}/layer/widgets"),
        ("post", "/api/nodes/{id}/enter"),
        ("get", "/api/spaces/{id}/search?q=x"),
        ("get", "/api/spaces/{id}/search?q=%25_%27%22&limit=500"),
        ("patch", "/api/placements/{id}"),
        ("patch", "/api/sections/{id}"),
        ("delete", "/api/sections/{id}"),
        # G3.5a-2: seen, the General thread, placing a widget, keeping a section.
        ("post", "/api/nodes/{id}/seen"),
        ("get", "/api/spaces/{id}/thread"),
        ("post", "/api/widgets/{id}/place"),
        ("post", "/api/sections/{id}/keep"),
        ("delete", "/api/widgets/{id}"),
    ]
    rng = random.Random(11)
    for method, path in routes:
        for ident in (sid, 0, -1, 2**63, "x", 999_999):
            url = path.replace("{id}", str(ident))
            for _ in range(3):
                extra = [
                    {"removed": [1], "notes": {"1": "x"}},
                    {"text": "hi"},
                    {"answer": "y"},
                    {"x": 20, "y": 40},
                    {"x": 2**40, "y": "x"},
                ]
                body = rng.choice([*ODD[:-3], *extra, {"node": sid}])
                kw = {"headers": V1}
                if method in ("post", "patch"):
                    try:
                        kw["json"] = body
                    except ValueError:
                        continue
                try:
                    r = getattr(client, method)(url, **kw)
                except ValueError:  # NaN cannot be sent as JSON
                    continue
                assert r.status_code < 500, (method, url, body, r.text)
