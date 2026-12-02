"""The bad-input sweep: every route, with bad ids, another visitor's ids,
malformed bodies and headers, and junk operations. Never a 500; exact codes."""

import itertools

from conftest import V1, V2, make_client

MISSING = 987654
BAD_IDS = ["0", "-1", str(MISSING), "9223372036854775807", "99999999999999999999", "abc", "1e3"]


def setup(client):
    sid = client.post("/api/spaces", json={"title": "s", "brief": "b"}, headers=V1).json()["space"][
        "id"
    ]
    node = client.post(f"/api/nodes/{sid}/children", json={"title": "n"}, headers=V1).json()["id"]
    rec = client.post(
        f"/api/nodes/{node}/records",
        json={"shape": "core.note", "cells": {"title": "t"}},
        headers=V1,
    ).json()["id"]
    link = client.post(
        "/api/links",
        json={
            "kind": "core.related",
            "from": {"type": "node", "id": node},
            "to": {"type": "record", "id": rec},
        },
        headers=V1,
    ).json()["id"]
    placement = client.put(
        f"/api/nodes/{sid}/placements",
        json={"target": {"type": "node", "id": node}, "x": 0, "y": 0},
        headers=V1,
    ).json()["id"]
    event = client.get(f"/api/spaces/{sid}/events", headers=V1).json()["events"][0]["id"]
    return {
        "space": sid,
        "node": node,
        "record": rec,
        "link": link,
        "placement": placement,
        "event": event,
    }


# (method, path template, the id kind it takes, a valid body)
ROUTES = [
    ("get", "/api/spaces/{id}", "space", None),
    (
        "post",
        "/api/spaces/{id}/apply",
        "space",
        {"operations": [{"op": "rename_node", "node": 1, "title": "x"}]},
    ),
    ("get", "/api/spaces/{id}/events", "space", None),
    ("get", "/api/nodes/{id}", "node", None),
    ("get", "/api/nodes/{id}/tree", "node", None),
    ("post", "/api/nodes/{id}/children", "node", {"title": "c"}),
    ("patch", "/api/nodes/{id}", "node", {"title": "r"}),
    ("post", "/api/nodes/{id}/move", "node", {"parent_id": 1}),
    ("delete", "/api/nodes/{id}", "node", None),
    ("get", "/api/nodes/{id}/records", "node", None),
    ("post", "/api/nodes/{id}/records", "node", {"shape": "core.note", "cells": {"title": "t"}}),
    ("get", "/api/nodes/{id}/events", "node", None),
    (
        "put",
        "/api/nodes/{id}/placements",
        "node",
        {"target": {"type": "node", "id": 1}, "x": 0, "y": 0},
    ),
    ("delete", "/api/placements/{id}", "placement", None),
    ("get", "/api/records/{id}", "record", None),
    ("patch", "/api/records/{id}/cells/title", "record", {"value": "v"}),
    ("delete", "/api/records/{id}", "record", None),
    ("delete", "/api/links/{id}", "link", None),
    ("get", "/api/events/{id}", "event", None),
]

BAD_BODIES = [
    None,
    {},
    [1, 2, 3],
    "plain string",
    {"title": ""},
    {"title": None},
    {"title": "x" * 201},
    {"title": "\x00 null byte and emoji \U0001f600"},
    {"parent_id": "abc"},
    {"parent_id": 0},
    {"parent_id": 2**70},
    {"shape": "Not A Shape"},
    {"shape": "core.note", "cells": {"title": {"nested": [1]}}},
    {"shape": "core.note", "cells": {"Bad Slot": 1}},
    {"value": "x" * 70_000},
    {"target": {"type": "cell", "id": 1}, "x": 0, "y": 0},
    {"target": {"type": "node", "id": 1}, "x": "a", "y": 0},
    {"operations": [{"op": "delete_node", "node": "$nope"}]},
    {"operations": [{"op": "create_node", "parent": "1", "title": "x"}]},
    {"operations": [{"op": "set_cell", "record": 1, "slot": "title", "value": [1] * 10}]},
    {
        "operations": [
            {
                "op": "link",
                "kind": "core.related",
                "from": {"type": "x", "id": 1},
                "to": {"type": "node", "id": 1},
            }
        ]
    },
    {"operations": [{"op": "create_space", "title": "x"}]},
]


def test_other_visitor_gets_404_everywhere():
    client, _ = make_client()
    ids = setup(client)
    for method, path, kind, body in ROUTES:
        r = client.request(method, path.format(id=ids[kind]), json=body, headers=V2)
        assert r.status_code == 404, (method, path, r.status_code, r.text)


def test_missing_ids_are_404_and_bad_ids_422():
    client, _ = make_client()
    setup(client)
    for (method, path, _, body), bad in itertools.product(ROUTES, BAD_IDS):
        r = client.request(method, path.format(id=bad), json=body, headers=V1)
        expected = 404 if bad in (str(MISSING), "9223372036854775807") else 422
        assert r.status_code == expected, (method, path, bad, r.status_code, r.text)


def test_sweep_no_500_on_bad_bodies_and_headers():
    client, _ = make_client()
    ids = setup(client)
    headers = [V1, V2, {}, {"X-Conjury-Visitor": "short"}, {"X-Conjury-Visitor": "x" * 129}]
    for (method, path, kind, _), body in itertools.product(ROUTES, BAD_BODIES):
        for h in headers:
            r = client.request(method, path.format(id=ids[kind]), json=body, headers=h)
            assert r.status_code < 500, (method, path, body, h, r.status_code, r.text)
    for body in BAD_BODIES:
        for path in ("/api/spaces", "/api/links"):
            r = client.post(path, json=body, headers=V1)
            assert r.status_code == 422, (path, body, r.status_code, r.text)


def test_missing_or_malformed_header_is_422():
    client, _ = make_client()
    for h in (
        {},
        {"X-Conjury-Visitor": ""},
        {"X-Conjury-Visitor": "short"},
        {"X-Conjury-Visitor": "x" * 129},
    ):
        assert client.get("/api/spaces", headers=h).status_code == 422


def test_bad_queries_are_422():
    client, _ = make_client()
    ids = setup(client)
    paged = (f"/api/spaces/{ids['space']}/events", f"/api/nodes/{ids['node']}/events")
    for q in ("limit=0", "limit=201", "limit=x", "before=0", "before=abc"):
        for path in paged:
            assert client.get(f"{path}?{q}", headers=V1).status_code == 422, (path, q)
    for q in ("depth=-1", "depth=21", "depth=x"):
        assert client.get(f"/api/nodes/{ids['node']}/tree?{q}", headers=V1).status_code == 422


def test_non_finite_numbers_never_break_a_response():
    # JSON from a client may carry 1e309 (infinity); it is refused, and the
    # refused event can still be read back.
    client, _ = make_client()
    ids = setup(client)
    raw = '{"operations": [{"op": "set_cell", "record": %d, "slot": "title", "value": 1e309}]}'
    r = client.post(
        f"/api/spaces/{ids['space']}/apply",
        content=raw % ids["record"],
        headers={**V1, "content-type": "application/json"},
    )
    assert r.status_code == 422
    event = client.get(f"/api/events/{r.json()['event_id']}", headers=V1)
    assert event.status_code == 200
    assert event.json()["operations"][0].get("value") in (None, "Infinity")
