"""Cell kinds and shape validation: every kind accepts and rejects the right
values, required and unknown slots, pinned shape versions, the 64 KB code cap."""

import pytest

from conftest import op
from conjury.kernel import Refused

GOOD = {
    "title": "fetchmany ignores size",
    "count": 3,
    "when": "2026-12-01",
    "at": "2026-12-01T14:02:00Z",
    "took": 217.5,
    "done": False,
    "status": "open",
    "link": "https://github.com/lumen-db/lumen/issues/431",
    "mail": "jlin@example.com",
    "snippet": "let n = self.arraysize;",
    "nothing": None,
}


def create(space, cells, shape="t.all"):
    node = space.node()
    return space.record(node, shape=shape, cells=cells)


def refusal(space, cells, shape="t.all"):
    with pytest.raises(Refused) as caught:
        create(space, cells, shape)
    return caught.value.event["refusal"]["code"]


def test_every_kind_accepts_a_good_value(space):
    rid = create(space, GOOD)
    cells = {c["slot"]: c for c in space.store.record(space.user, rid)["cells"]}
    assert cells["at"]["value"] == "2026-12-01T14:02:00+00:00"  # normalised
    assert cells["count"]["kind"] == "number"
    assert cells["nothing"]["value"] is None
    assert [c["slot"] for c in space.store.record(space.user, rid)["cells"]] == list(GOOD)


@pytest.mark.parametrize(
    ("slot", "value", "code"),
    [
        ("title", "", "cell.required"),
        ("title", "   ", "cell.required"),
        ("title", None, "cell.required"),
        ("title", "x" * 51, "cell.too_long"),
        ("title", 5, "cell.kind"),
        ("count", True, "cell.kind"),
        ("count", "3", "cell.kind"),
        ("count", -1, "cell.range"),
        ("count", 101, "cell.range"),
        ("count", float("inf"), "cell.kind"),
        ("when", "2026-13-01", "cell.kind"),
        ("when", "20261201", "cell.kind"),
        ("at", "2026-12-01T14:02:00", "cell.kind"),  # no time zone
        ("took", -3, "cell.range"),
        ("done", 0, "cell.kind"),
        ("done", "true", "cell.kind"),
        ("status", "wontfix", "cell.choice"),
        ("link", "ftp://example.com", "cell.kind"),
        ("link", "javascript:alert(1)", "cell.kind"),
        ("mail", "not-an-email", "cell.kind"),
        ("nothing", "x", "cell.kind"),
        ("snippet", ["a", "list"], "cell.kind"),
        ("snippet", {"a": 1}, "cell.kind"),
    ],
)
def test_bad_values_are_refused(space, slot, value, code):
    assert refusal(space, {**GOOD, slot: value}) == code


def test_code_cells_are_capped_at_64_kb(space):
    create(space, {**GOOD, "snippet": "x" * (64 * 1024)})
    assert refusal(space, {**GOOD, "snippet": "x" * (64 * 1024 + 1)}) == "cell.too_long"
    # The cap counts bytes, not characters.
    assert refusal(space, {**GOOD, "snippet": "é" * (32 * 1024 + 1)}) == "cell.too_long"


def test_unknown_slots_and_shapes_are_refused(space):
    assert refusal(space, {**GOOD, "colour": "red"}) == "cell.unknown"
    assert refusal(space, {"title": "x"}, shape="t.nope") == "shape.unknown"
    assert refusal(space, {"title": "x"}, shape="t.issue@9") == "shape.unknown"


def test_records_pin_their_shape_version(space):
    latest = create(space, {"title": "x", "number": 431}, shape="t.issue")
    pinned = create(space, {"title": "y"}, shape="t.issue@1")
    store = space.store
    assert store.record(space.user, latest)["shape_ref"] == "t.issue@2"
    assert store.record(space.user, pinned)["shape_ref"] == "t.issue@1"
    # v1 has no `number` slot.
    with pytest.raises(Refused) as caught:
        space.apply(op(op="set_cell", record=pinned, slot="number", value=1))
    assert caught.value.event["refusal"]["code"] == "cell.unknown"


def test_set_cell_validates_and_null_clears(space):
    rid = create(space, GOOD)
    space.apply(op(op="set_cell", record=rid, slot="count", value=7))
    space.apply(op(op="set_cell", record=rid, slot="count", value=None))
    cells = {c["slot"]: c["value"] for c in space.store.record(space.user, rid)["cells"]}
    assert cells["count"] is None
    with pytest.raises(Refused):
        space.apply(op(op="set_cell", record=rid, slot="title", value=None))


def test_shapes_cannot_be_redefined_under_the_same_version(store):
    with pytest.raises(ValueError, match="already registered"):
        store.register_shape("t", "issue", [{"name": "other", "kind": "text"}])
    with pytest.raises(ValueError):
        store.register_shape("t", "bad", [{"name": "s", "kind": "choice"}])
    with pytest.raises(ValueError):
        store.register_shape("t", "dup", [{"name": "a", "kind": "text"}] * 2)
