"""Attention v1: rules over record cells give a node signals by severity;
counts roll up to parents; labels flag tainted values; quiet when healthy."""

import pytest

from conjury.attention import Rule, node_attention, register_rules
from conjury.kernel.store import NotFound

RULES = [
    Rule("t.replied", "t.all", "status", "eq", "needs_you", "{title} replied", value="open"),
    Rule("t.taken", "t.all", "count", "gt", "watch", "{title}: PR opened", value=0),
    Rule("t.recent", "t.all", "at", "within_hours", "changed", "{title} changed", value=24),
    Rule("t.done", "t.all", "done", "truthy", "act_now", "{title} done"),
]


@pytest.fixture
def rules(store):
    register_rules(store, RULES)
    return store


def test_signals_by_rule_and_severity(rules, space):
    n = space.node("My issue")
    space.record(n, shape="t.all", cells={"title": "#431", "status": "open", "count": 2})
    att = node_attention(space.store, space.user, n)
    assert [(s["rule"], s["severity"]) for s in att["signals"]] == [
        ("t.replied", "needs_you"),
        ("t.taken", "watch"),
    ]
    assert att["signals"][0]["label"] == "#431 replied"
    assert att["top"] == "needs_you"


def test_rollup_to_parents_and_quiet_nodes(rules, space):
    a = space.node("Candidate issues")
    b = space.node("Deep", parent=a)
    quiet = space.node("Getting started")
    space.record(b, shape="t.all", cells={"title": "#377", "done": True})
    space.record(a, shape="t.all", cells={"title": "#388", "count": 1})
    root = node_attention(space.store, space.user, space.id)
    assert root["signals"] == []
    assert (root["rollup"]["act_now"], root["rollup"]["watch"], root["top"]) == (1, 1, "act_now")
    kids = {c["title"]: c for c in root["children"]}
    assert kids["Candidate issues"]["top"] == "act_now"
    assert kids["Getting started"]["top"] is None
    assert node_attention(space.store, space.user, quiet)["signals"] == []


def test_within_hours_uses_the_clock(rules, space):
    n = space.node()
    now = space.store._clock()
    from datetime import UTC, datetime

    def iso(ms):
        return datetime.fromtimestamp(ms / 1000, UTC).isoformat()

    space.record(n, shape="t.all", cells={"title": "fresh", "at": iso(now - 3_600_000)})
    space.record(n, shape="t.all", cells={"title": "old", "at": iso(now - 48 * 3_600_000)})
    labels = [s["label"] for s in node_attention(space.store, space.user, n)["signals"]]
    assert labels == ["fresh changed"]


def test_tainted_labels_are_flagged_and_permissions_apply(rules, space, store):
    from conftest import Space

    n = space.node()
    space.record(
        n, shape="t.all", cells={"title": "from GitHub", "status": "open"}, source="github:x"
    )
    assert node_attention(space.store, space.user, n)["signals"][0]["tainted"] is True
    other = Space(store, "visitor-two-0000000")
    with pytest.raises(NotFound):
        node_attention(store, other.user, n)


def test_duplicate_rule_ids_are_refused(rules):
    with pytest.raises(ValueError):
        register_rules(rules, RULES[:1])


def test_attention_route(client):
    from conftest import V1

    sid = client.post("/api/spaces", json={"title": "t", "brief": "b"}, headers=V1).json()["space"][
        "id"
    ]
    body = client.get(f"/api/nodes/{sid}/attention", headers=V1).json()
    assert body["top"] is None and body["signals"] == []
