"""A clean run has no refusals: the writes refused in the itsdangerous runs
apply, in their canonical form; words that name no source are still
refused, with a message that says what to use."""

import pytest

from conftest import Agent, ToolFailed, make_client
from conjury.kernel.model import Slot
from conjury.kernel.sources import normalise_source, normalise_value

V1 = {"X-Conjury-Visitor": "visitor-one-0000000"}

ROOT = {"title": "itsdangerous", "reason": "The repo.", "root": True}
SIGNER = {"title": "Signer", "reason": "Where signing happens."}

# From run 1 (event 21): a profile with a date-only as_of.
PROFILE = {
    "short": "Python",
    "summary": "Signs data so it can be trusted again after a round trip.",
    "count": 6,
    "count_unit": "modules",
    "language": "Python",
    "path": "src/itsdangerous/",
    "activity": "3 open issues",
    "as_of": "2026-12-12",
}
# From the night run: a commit, sourced by `@sha`.
CHANGE = {
    "when": "2025-06-14T20:07:37Z",
    "what": "Remove SLSA provenance (#408)",
    "who": "davidism",
    "kind": "commit",
    "sha": "b0410878b9e46bd4c008eeac8cf4ed3d345e69b4",
    "url": "https://github.com/pallets/itsdangerous/commit/b0410878b9e46bd4c008eeac8cf4ed3d345e69b4",
    "as_of": "2026-12-13T00:00:00Z",
}


def cells(agent: Agent, record: int) -> dict:
    return {c["slot"]: c for c in agent.store.record(agent.user, record)["cells"]}


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        ("self", "self"),
        ("github:pallets/itsdangerous#12", "github:pallets/itsdangerous#12"),
        (
            "github:pallets/itsdangerous@b0410878b9e4",
            "github:pallets/itsdangerous/commit/b0410878b9e4",
        ),
        ("https://github.com/pallets/itsdangerous", "github:pallets/itsdangerous"),
        ("github.com/pallets/itsdangerous/", "github:pallets/itsdangerous"),
        ("https://github.com/pallets/itsdangerous.git", "github:pallets/itsdangerous"),
        ("https://github.com/pallets/itsdangerous/issues/12", "github:pallets/itsdangerous#12"),
        ("https://github.com/pallets/itsdangerous/pull/408", "github:pallets/itsdangerous#408"),
        # The ref is kept.
        (
            "https://github.com/pallets/itsdangerous/blob/2.2.x/src/itsdangerous/signer.py",
            "github:pallets/itsdangerous/blob/2.2.x/src/itsdangerous/signer.py",
        ),
        (
            "https://github.com/pallets/itsdangerous/tree/main/tests",
            "github:pallets/itsdangerous/tree/main/tests",
        ),
        # Not clean GitHub: kept as a URL, not guessed.
        ("https://github.com/pallets", "url:https://github.com/pallets"),
        (
            "https://github.com/pallets/itsdangerous/blob/main/README.md#usage",
            "url:https://github.com/pallets/itsdangerous/blob/main/README.md#usage",
        ),
        (
            "https://github.com/pallets/itsdangerous/wiki/Home",
            "url:https://github.com/pallets/itsdangerous/wiki/Home",
        ),
        (
            "https://itsdangerous.palletsprojects.com",
            "url:https://itsdangerous.palletsprojects.com",
        ),
        ("url:https://example.com", "url:https://example.com"),
        # Not a source at all: left for the refusal.
        ("chat", "chat"),
    ],
)
def test_normalise_source(given, stored):
    assert normalise_source(given) == stored


def test_normalise_datetime_values():
    slot = Slot(name="as_of", kind="datetime")
    assert normalise_value(slot, "2026-12-12") == "2026-12-12T00:00:00+00:00"
    assert normalise_value(slot, "2026-12-12T09:30") == "2026-12-12T09:30+00:00"
    assert normalise_value(slot, "2026-12-12 09:30:00") == "2026-12-12T09:30:00+00:00"
    assert normalise_value(slot, "2026-12-12T09:30:00Z") == "2026-12-12T09:30:00Z"
    assert normalise_value(slot, "yesterday") == "yesterday"
    assert normalise_value(Slot(name="t", kind="text"), "2026-12-12") == "2026-12-12"


def test_a_repo_space_starts_as_a_code_repo():
    client, _store = make_client()
    with client:
        made = client.post(
            "/api/spaces",
            json={
                "title": "itsdangerous",
                "brief": "Map it.",
                "repo": "https://github.com/pallets/itsdangerous",
            },
            headers=V1,
        ).json()
        assert made["space"]["kind"] == "code.repo"
        plain = client.post(
            "/api/spaces", json={"title": "notes", "brief": "Notes."}, headers=V1
        ).json()
        assert plain["space"]["kind"] == "core.node"


def test_the_refused_writes_of_both_runs_now_apply():
    agent = Agent(kind="code.repo")
    outline = agent.outline([ROOT, SIGNER])
    agent.approve(outline["id"])
    root_item, signer_item = outline["items"]

    # The root row is the space itself: nothing to create, no refusal.
    out = agent.call("create_node", outline_item=root_item["id"])
    assert out["node"] == agent.space.id and out["created"] is False
    # An area sits straight inside the code.repo root.
    signer = agent.call(
        "create_node", outline_item=signer_item["id"], kind="code.area", explored="light"
    )["created"][0]

    profile = agent.call(
        "create_record",
        node=agent.space.id,
        shape="code.profile",
        cells=PROFILE,
        source="https://github.com/pallets/itsdangerous/blob/main/README.md",
    )["created"][0]
    change = agent.call(
        "create_record",
        node=signer,
        shape="code.change",
        cells=CHANGE,
        source="github:pallets/itsdangerous@b0410878b9e46bd4c008eeac8cf4ed3d345e69b4",
    )["created"][0]
    agent.call("set_cell", record=change, slot="as_of", value="2026-12-14", source="self")

    p = cells(agent, profile)
    assert p["as_of"]["value"] == "2026-12-12T00:00:00+00:00"
    assert p["as_of"]["source"] == "github:pallets/itsdangerous/blob/main/README.md"
    c = cells(agent, change)
    assert (
        c["sha"]["source"]
        == "github:pallets/itsdangerous/commit/b0410878b9e46bd4c008eeac8cf4ed3d345e69b4"
    )
    assert c["as_of"]["value"] == "2026-12-14T00:00:00+00:00"

    refused = agent.store.events(
        agent.user, space_id=agent.space.id, include_refused=True, limit=200
    )
    assert [e for e in refused["events"] if e["status"] == "refused"] == []
    # The root row counts as built: nothing waits.
    from conjury import views

    status = views.status(agent.store, agent.desk, agent.connections, agent.user, agent.space.id)
    assert status["outline"]["built"] == status["outline"]["nodes"] == 1
    assert status["outline"]["waiting"] == []


@pytest.mark.parametrize("word", ["chat", "user", "Person"])
def test_words_that_name_no_source_are_refused_with_what_to_use(word):
    agent = Agent(kind="code.repo")
    agent.approve(agent.outline([ROOT])["id"])
    with pytest.raises(ToolFailed) as e:
        agent.call(
            "create_record",
            node=agent.space.id,
            shape="code.profile",
            cells={"short": "x"},
            source=word,
        )
    text = str(e.value)
    assert "is not a source" in text and "'self'" in text and "github:o/r#12" in text


def test_an_unparseable_source_is_refused_with_examples():
    agent = Agent(kind="code.repo")
    agent.approve(agent.outline([ROOT])["id"])
    text = agent.fails(
        "create_record",
        node=agent.space.id,
        shape="code.profile",
        cells={"short": "x"},
        source="README.md",
    )
    assert "source must be" in text and "url:https://" in text


@pytest.mark.parametrize(
    "given",
    [
        "pallets/itsdangerous",
        "github.com/pallets/itsdangerous",
        "https://github.com/pallets/itsdangerous",
        "http://www.github.com/pallets/itsdangerous/",
        "https://github.com/pallets/itsdangerous.git",
        "https://github.com/pallets/itsdangerous/tree/main/src",
    ],
)
def test_the_repo_field_is_stored_canonical(given):
    client, _store = make_client()
    with client:
        made = client.post(
            "/api/spaces", json={"title": "x", "brief": "Map it.", "repo": given}, headers=V1
        ).json()
    repo = next(c["value"] for c in made["brief"]["cells"] if c["slot"] == "repo")
    assert repo == "https://github.com/pallets/itsdangerous"


@pytest.mark.parametrize(
    "given",
    ["itsdangerous", "pallets/its/dangerous", "https://gitlab.com/a/b", "ftp://github.com/a/b"],
)
def test_a_repo_field_that_is_not_github_is_refused(given):
    client, _store = make_client()
    with client:
        r = client.post(
            "/api/spaces", json={"title": "x", "brief": "Map it.", "repo": given}, headers=V1
        )
    assert r.status_code == 422, r.text
    assert "owner/name" in r.text
