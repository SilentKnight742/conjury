"""Approving an outline over HTTP, as the app does: removed items and notes.
Notes are keyed by outline item id, and JSON object keys are always strings,
so the route must accept "12" as item 12 (it refused every note before)."""

from conftest import V1, Agent, make_client


def test_approve_with_a_removed_item_and_a_note_over_http():
    client, store = make_client()
    agent = Agent(store=store)  # visitor V1 owns the space
    outline = agent.outline(
        [
            {"title": "itsdangerous", "reason": "What it is.", "root": True},
            {"title": "Serializer", "reason": "Dumps and loads."},
            {"title": "Timed", "reason": "Expiring signatures."},
        ]
    )
    ids = {i["title"]: i["id"] for i in outline["items"]}
    body = {
        "removed": [ids["Timed"]],
        # As the browser sends it: the key is a string.
        "notes": {str(ids["Serializer"]): "Show the round trip."},
    }
    r = client.post(f"/api/outlines/{outline['id']}/approve", json=body, headers=V1)
    assert r.status_code == 200, r.text

    got = next(
        o for o in agent.desk.outlines(agent.user, agent.space.id) if o["id"] == outline["id"]
    )
    assert got["status"] == "approved"
    items = {i["title"]: i for i in got["items"]}
    assert items["Timed"]["status"] == "removed"
    assert (items["Serializer"]["status"], items["Serializer"]["note"]) == (
        "approved",
        "Show the round trip.",
    )
    # The agent hears the decision, note included, and may build only what stayed.
    decision = next(
        i
        for i in agent.call("wait_for_user", timeout_s=1)["items"]
        if i["type"] == "outline_decision"
    )
    notes = {i["title"]: i["note"] for i in decision["outline"]["items"]}
    assert notes["Serializer"] == "Show the round trip."
    assert "outline.approved_only" in agent.fails("create_node", outline_item=ids["Timed"])


def test_approve_refuses_bad_note_keys_without_a_500():
    client, store = make_client()
    agent = Agent(store=store)
    outline = agent.outline([{"title": "A", "reason": "r"}])
    url = f"/api/outlines/{outline['id']}/approve"
    for notes in ({"x": "n"}, {"0": "n"}, {"-3": "n"}):
        assert client.post(url, json={"notes": notes}, headers=V1).status_code == 422
    # An id that is not one of this outline's items: refused, nothing approved.
    assert client.post(url, json={"notes": {"999999": "n"}}, headers=V1).status_code == 409
    got = next(
        o for o in agent.desk.outlines(agent.user, agent.space.id) if o["id"] == outline["id"]
    )
    assert got["status"] == "proposed"
