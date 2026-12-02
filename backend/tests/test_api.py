"""The REST API: one happy path per endpoint, and the exact status codes for
refusals (422 with code and event id) versus parse errors (422, no event)."""

from conftest import V1, V2, make_client


def setup():
    client, store = make_client()
    space = client.post(
        "/api/spaces",
        json={"title": "lumen", "brief": "First contribution.", "repo": "https://github.com/l/l"},
        headers=V1,
    ).json()
    return client, store, space


def test_spaces():
    client, _, space = setup()
    assert space["space"]["title"] == "lumen"
    brief = {c["slot"]: c["value"] for c in space["brief"]["cells"]}
    assert brief == {"text": "First contribution.", "repo": "https://github.com/l/l"}
    assert space["event"]["operations"][0]["op"] == "create_space"
    sid = space["space"]["id"]
    assert [s["id"] for s in client.get("/api/spaces", headers=V1).json()] == [sid]
    assert client.get("/api/spaces", headers=V2).json() == []
    got = client.get(f"/api/spaces/{sid}", headers=V1).json()
    assert got["counts"] == {"nodes": 1, "records": 1, "links": 0, "events": 1}
    assert client.get(f"/api/spaces/{sid}", headers=V2).status_code == 404


def test_bad_brief_is_a_plain_422():
    client, store, _ = setup()
    r = client.post(
        "/api/spaces", json={"title": "x", "brief": "b", "repo": "not a url"}, headers=V1
    )
    assert r.status_code == 422
    assert "event_id" not in r.json()
    assert len(store.all_events()) == 1


def test_nodes_records_links_and_placements():
    client, _, space = setup()
    sid = space["space"]["id"]
    a = client.post(
        f"/api/nodes/{sid}/children",
        json={"title": "Python bindings", "x": 20, "y": 40},
        headers=V1,
    ).json()["id"]
    b = client.post(f"/api/nodes/{a}/children", json={"title": "cursor.rs"}, headers=V1).json()[
        "id"
    ]
    node = client.get(f"/api/nodes/{sid}", headers=V1).json()
    assert [c["id"] for c in node["children"]] == [a]
    assert node["placements"][0]["target"] == {"type": "node", "id": a}
    assert client.patch(f"/api/nodes/{b}", json={"title": "cursor"}, headers=V1).status_code == 200
    tree = client.get(f"/api/nodes/{sid}/tree?depth=5", headers=V1).json()
    assert tree["children"][0]["children"][0]["title"] == "cursor"

    rec = client.post(
        f"/api/nodes/{b}/records",
        json={"shape": "core.note", "cells": {"title": "fetchmany"}, "source": "github:l/l#431"},
        headers=V1,
    )
    assert rec.status_code == 201
    rid = rec.json()["id"]
    assert rec.json()["record"]["cells"][0]["mark"] == "outside"
    assert [
        r["id"] for r in client.get(f"/api/nodes/{b}/records?shape=core.note", headers=V1).json()
    ] == [rid]
    cell = client.patch(
        f"/api/records/{rid}/cells/body", json={"value": "size is never read"}, headers=V1
    )
    assert cell.status_code == 200
    link = client.post(
        "/api/links",
        json={
            "kind": "core.references",
            "from": {"type": "record", "id": rid},
            "to": {"type": "node", "id": a},
        },
        headers=V1,
    )
    assert link.status_code == 201
    assert (
        client.get(f"/api/records/{rid}", headers=V1).json()["links"][0]["id"] == link.json()["id"]
    )
    placed = client.put(
        f"/api/nodes/{b}/placements",
        json={"target": {"type": "record", "id": rid}, "x": 0, "y": 0},
        headers=V1,
    ).json()["id"]
    assert client.delete(f"/api/placements/{placed}", headers=V1).status_code == 200
    assert client.delete(f"/api/links/{link.json()['id']}", headers=V1).status_code == 200
    c = client.post(f"/api/nodes/{sid}/children", json={"title": "C"}, headers=V1).json()["id"]
    assert client.post(f"/api/nodes/{b}/move", json={"parent_id": c}, headers=V1).status_code == 200
    assert client.delete(f"/api/records/{rid}", headers=V1).status_code == 200
    assert client.delete(f"/api/nodes/{c}", headers=V1).status_code == 200
    assert client.get(f"/api/nodes/{b}", headers=V1).status_code == 404


def test_apply_and_events():
    client, _, space = setup()
    sid = space["space"]["id"]
    ok = client.post(
        f"/api/spaces/{sid}/apply",
        json={
            "operations": [
                {"op": "create_node", "ref": "a", "parent": sid, "title": "A"},
                {
                    "op": "create_record",
                    "node": "$a",
                    "shape": "core.note",
                    "cells": {"title": "n"},
                },
            ]
        },
        headers=V1,
    )
    assert ok.status_code == 201
    a = ok.json()["operations"][0]["id"]
    refused = client.post(
        f"/api/spaces/{sid}/apply",
        json={
            "operations": [
                {"op": "move_node", "node": a, "parent": a},
            ]
        },
        headers=V1,
    )
    assert refused.status_code == 422
    body = refused.json()
    assert (body["code"], body["index"]) == ("node.cycle", 0)
    event = client.get(f"/api/events/{body['event_id']}", headers=V1).json()
    assert event["status"] == "refused"
    # A parse error: 422 without an event.
    parse = client.post(
        f"/api/spaces/{sid}/apply", json={"operations": [{"op": "nope"}]}, headers=V1
    )
    assert parse.status_code == 422
    assert "event_id" not in parse.json()
    changed = client.get(f"/api/spaces/{sid}/events", headers=V1).json()["events"]
    assert [e["status"] for e in changed] == ["applied", "applied"]
    inspector = client.get(f"/api/spaces/{sid}/events?include_refused=true", headers=V1).json()
    assert len(inspector["events"]) == 3
    by_node = client.get(f"/api/nodes/{a}/events", headers=V1).json()["events"]
    assert len(by_node) == 1
    assert client.get(f"/api/events/{body['event_id']}", headers=V2).status_code == 404


def test_blocks():
    client, _, _ = setup()
    keys = [s["key"] for s in client.get("/api/shapes").json()]
    assert {"core.brief", "core.note", "t.all"} <= set(keys)
    kinds = [k["key"] for k in client.get("/api/link-kinds").json()]
    assert {"core.related", "core.references"} <= set(kinds)
    assert client.get("/api/health").json() == {"ok": True}
