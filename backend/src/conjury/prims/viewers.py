"""Viewers (block 10), the shared canvas focus and layers.

A viewer is code in the app (an editor, a log, a test runner, a diff, a
diagram); agents place and fill them but never define one. Its contract:

- subject: what it shows (an anchor);
- layers: named slots an agent fills with items; it cannot add a layer;
- reports: what it tells Conjury (selected, opened, edit_made, action_asked);
- actions: the ones it may call (the editor saves, the test runner runs);
- its own state per placement (scroll, selection, folds), not evented;
- sizes: compact and full, and a minimum.

A layer item is the shared form: anchor, kind, tone (neutral, good, bad,
attention, agent) and a short label. Some layers are filled by Conjury from
other primitives (an editor's proposed edits, a test runner's results).
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..kernel.store import Refusal, _Run
from .base import Core, OpModel, PrimError, actor_kind, j, unj
from .code import check_anchor, refuse_anchor

TONES = ("neutral", "good", "bad", "attention", "agent")
REPORTS = ("selected", "opened", "edit_made", "action_asked")
MAX_ITEMS = 500


@dataclass(frozen=True)
class Viewer:
    name: str
    description: str
    subjects: tuple[str, ...]
    layers: tuple[str, ...]
    reports: tuple[str, ...]
    actions: tuple[str, ...]
    compact: tuple[int, int]
    full: tuple[int, int]
    minimum: tuple[int, int]
    # Layers Conjury fills itself (read-only to agents).
    computed: tuple[str, ...] = field(default=())

    def public(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "subjects": list(self.subjects),
            "layers": list(self.layers),
            "computed_layers": list(self.computed),
            "reports": list(self.reports),
            "actions": list(self.actions),
            "sizes": {
                "compact": {"w": self.compact[0], "h": self.compact[1]},
                "full": {"w": self.full[0], "h": self.full[1]},
                "minimum": {"w": self.minimum[0], "h": self.minimum[1]},
            },
        }


STARTERS = (
    Viewer(
        "editor",
        "A code editor (Monaco) on one file.",
        ("file", "code", "lines"),
        ("problems", "notes", "coverage"),
        REPORTS,
        ("save", "run_tests"),
        (480, 320),
        (960, 720),
        (320, 200),
        computed=("proposed_edits",),
    ),
    Viewer(
        "log",
        "A run's output as it grows.",
        ("run",),
        ("marks",),
        ("selected", "action_asked"),
        ("cancel",),
        (420, 220),
        (900, 600),
        (280, 160),
        computed=("output",),
    ),
    Viewer(
        "test_runner",
        "Tests and their last results.",
        ("space", "file", "code"),
        ("notes",),
        ("selected", "action_asked"),
        ("run_tests",),
        (360, 240),
        (760, 600),
        (240, 160),
        computed=("results",),
    ),
    Viewer(
        "diff",
        "A proposed change next to the code it replaces.",
        ("file", "code"),
        ("notes",),
        ("selected", "action_asked"),
        ("keep_edit", "decline_edit"),
        (480, 320),
        (960, 720),
        (320, 200),
        computed=("proposed_edits",),
    ),
    Viewer(
        "diagram",
        "Functions and their calls, around one anchor.",
        ("code", "file", "node", "space"),
        ("highlights", "notes"),
        ("selected", "opened"),
        ("explain",),
        (420, 300),
        (960, 720),
        (280, 200),
        computed=("calls",),
    ),
)


class LayerItem(BaseModel):
    anchor: dict
    kind: str = Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")
    tone: Literal["neutral", "good", "bad", "attention", "agent"] = "neutral"
    label: str = Field(default="", max_length=120)
    hash: str | None = Field(default=None, max_length=64)


class PlaceViewer(OpModel):
    op: Literal["place_viewer"]
    viewer: str = Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")
    subject: dict
    size: Literal["compact", "full"] = "compact"
    x: float = Field(default=0, ge=-1e6, le=1e6)
    y: float = Field(default=0, ge=-1e6, le=1e6)
    w: float | None = Field(default=None, ge=1, le=10_000)
    h: float | None = Field(default=None, ge=1, le=10_000)
    widget: int | None = None


class MoveViewer(OpModel):
    op: Literal["move_viewer"]
    placement: int
    size: Literal["compact", "full"] | None = None
    x: float | None = Field(default=None, ge=-1e6, le=1e6)
    y: float | None = Field(default=None, ge=-1e6, le=1e6)
    w: float | None = Field(default=None, ge=1, le=10_000)
    h: float | None = Field(default=None, ge=1, le=10_000)


class RemoveViewer(OpModel):
    op: Literal["remove_viewer"]
    placement: int


class FillLayer(OpModel):
    op: Literal["fill_layer"]
    placement: int
    layer: str = Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")
    items: list[LayerItem] = Field(max_length=MAX_ITEMS)


class SetFocus(OpModel):
    op: Literal["set_focus"]
    anchor: dict | None


class Viewers:
    def __init__(self, core: Core, code, buffers, actions, knowledge):
        self.core = core
        self.store = core.store
        self.code = code
        self.buffers = buffers
        self.actions = actions
        self.knowledge = knowledge
        self.registry = {v.name: v for v in STARTERS}
        # fn(space_id, actor, kind, payload) for every report (widget rules).
        self.on_report: list = []
        core.op("place_viewer", PlaceViewer)(self._op_place)
        core.op("move_viewer", MoveViewer)(self._op_move)
        core.op("remove_viewer", RemoveViewer)(self._op_remove)
        core.op("fill_layer", FillLayer)(self._op_fill)
        core.op("set_focus", SetFocus)(self._op_focus)

    def catalog(self) -> list[dict]:
        return [v.public() for v in self.registry.values()]

    def _viewer(self, name: str) -> Viewer:
        v = self.registry.get(name)
        if v is None:
            raise Refusal(
                "viewer.unknown", f"no viewer {name}; viewers: {', '.join(self.registry)}"
            )
        return v

    def _placement(self, run: _Run, ident: int):
        row = self.store._one(
            "SELECT * FROM prim_viewers WHERE id = ? AND space_id = ?", (ident, run.space_id)
        )
        if row is None:
            raise Refusal("viewer.placement", f"no viewer placement {ident} in this space")
        return row

    # ---------- operations ----------

    def _op_place(self, run: _Run, op: PlaceViewer):
        self.core.may_write(run)
        v = self._viewer(op.viewer)
        subject = refuse_anchor(op.subject)
        if subject["type"] not in v.subjects:
            raise Refusal(
                "viewer.subject", f"{v.name} shows {', '.join(v.subjects)}, not {subject['type']}"
            )
        dw, dh = v.compact if op.size == "compact" else v.full
        w, h = op.w or dw, op.h or dh
        if w < v.minimum[0] or h < v.minimum[1]:
            raise Refusal("viewer.size", f"{v.name} is at least {v.minimum[0]}x{v.minimum[1]}")
        ident = self.store._insert(
            run,
            "prim_viewers",
            {
                "space_id": run.space_id,
                "viewer": v.name,
                "subject": j(subject),
                "size": op.size,
                "x": op.x,
                "y": op.y,
                "w": w,
                "h": h,
                "widget": op.widget,
                "event_id": run.event_id,
            },
        )
        self.core.done(run, op, ident)

    def _op_move(self, run: _Run, op: MoveViewer):
        self.core.may_write(run)
        row = self._placement(run, op.placement)
        v = self._viewer(row["viewer"])
        size = op.size or row["size"]
        w = (
            op.w
            if op.w is not None
            else (row["w"] if op.size is None else (v.compact if size == "compact" else v.full)[0])
        )
        h = (
            op.h
            if op.h is not None
            else (row["h"] if op.size is None else (v.compact if size == "compact" else v.full)[1])
        )
        if w < v.minimum[0] or h < v.minimum[1]:
            raise Refusal("viewer.size", f"{v.name} is at least {v.minimum[0]}x{v.minimum[1]}")
        self.store._x(
            "UPDATE prim_viewers SET size = ?, x = ?, y = ?, w = ?, h = ?, event_id = ? "
            "WHERE id = ?",
            (
                size,
                op.x if op.x is not None else row["x"],
                op.y if op.y is not None else row["y"],
                w,
                h,
                run.event_id,
                row["id"],
            ),
        )
        self.core.done(run, op)

    def _op_remove(self, run: _Run, op: RemoveViewer):
        self.core.may_write(run)
        row = self._placement(run, op.placement)
        self.store._x("DELETE FROM prim_layers WHERE placement_id = ?", (row["id"],))
        self.store._x("DELETE FROM prim_viewers WHERE id = ?", (row["id"],))
        self.core.done(run, op)

    def _op_fill(self, run: _Run, op: FillLayer):
        self.core.may_write(run)
        row = self._placement(run, op.placement)
        v = self._viewer(row["viewer"])
        if op.layer not in v.layers:
            raise Refusal(
                "viewer.layer",
                f"{v.name} has layers {', '.join(v.layers)}; a viewer's layers are fixed",
            )
        items = []
        for item in op.items:
            data = item.model_dump(exclude_none=True)
            data["anchor"] = refuse_anchor(item.anchor)
            items.append(data)
        self.store._x(
            "DELETE FROM prim_layers WHERE placement_id = ? AND layer = ?", (row["id"], op.layer)
        )
        if items:
            self.store._x(
                """INSERT INTO prim_layers (placement_id, layer, items, actor, event_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (row["id"], op.layer, j(items), run.actor, run.event_id),
            )
        self.core.done(run, op)

    def _op_focus(self, run: _Run, op: SetFocus):
        self.core.may_write(run)
        self.store._x("DELETE FROM prim_focus WHERE space_id = ?", (run.space_id,))
        if op.anchor is not None:
            anchor = refuse_anchor(op.anchor)
            self.store._x(
                "INSERT INTO prim_focus (space_id, anchor, actor, event_id) VALUES (?, ?, ?, ?)",
                (run.space_id, j(anchor), run.actor, run.event_id),
            )
        self.core.done(run, op)

    # ---------- reads ----------

    def focus(self, space_id: int) -> dict | None:
        row = self.store._one("SELECT * FROM prim_focus WHERE space_id = ?", (space_id,))
        if row is None:
            return None
        return {"anchor": unj(row["anchor"]), "source": self.core.source(row["actor"]).public()}

    def placements(self, space_id: int) -> list[dict]:
        rows = self.store._all(
            "SELECT * FROM prim_viewers WHERE space_id = ? ORDER BY id", (space_id,)
        )
        return [self._placement_dict(r, full=False) for r in rows]

    def placement(self, space_id: int, ident: int) -> dict:
        row = self.store._one(
            "SELECT * FROM prim_viewers WHERE id = ? AND space_id = ?", (ident, space_id)
        )
        if row is None:
            raise PrimError("viewer.placement", f"no viewer placement {ident}")
        return self._placement_dict(row, full=True)

    def _placement_dict(self, row, full: bool) -> dict:
        out: dict[str, Any] = {
            "id": row["id"],
            "viewer": row["viewer"],
            "subject": unj(row["subject"]),
            "size": row["size"],
            "x": row["x"],
            "y": row["y"],
            "w": row["w"],
            "h": row["h"],
            "widget": row["widget"],
        }
        if not full:
            return out
        layers: dict[str, list] = {}
        for lr in self.store._all("SELECT * FROM prim_layers WHERE placement_id = ?", (row["id"],)):
            src = self.core.source(lr["actor"]).public()
            items = unj(lr["items"])
            for it in items:
                it["source"] = src
                cur = self.code.current_hash(row["space_id"], it["anchor"])
                it["stale"] = bool(it.get("hash") and cur and cur != it["hash"])
            layers[lr["layer"]] = items
        layers.update(self._computed(row["space_id"], row["viewer"], out["subject"]))
        out["layers"] = layers
        state = self.store._one(
            "SELECT state FROM prim_viewer_state WHERE placement_id = ?", (row["id"],)
        )
        out["state"] = unj(state["state"]) if state else {}
        out["contract"] = self.registry[row["viewer"]].public()
        return out

    def _computed(self, space_id: int, viewer: str, subject: dict) -> dict:
        out: dict[str, Any] = {}
        path = subject.get("path")
        if subject["type"] == "code":
            a = self.code.anchor(space_id, subject["id"])
            path = a["path"] if a else None
        if viewer in ("editor", "diff") and path:
            out["proposed_edits"] = [
                {
                    "anchor": {"type": "code", "id": e["anchor"]}
                    if e["anchor"]
                    else {"type": "file", "path": e["path"]},
                    "kind": "proposed_edit",
                    "tone": "agent",
                    "label": e["reason"][:120],
                    "edit": e["id"],
                    "old": e["old"],
                    "new": e["new"],
                    "source": e["source"],
                }
                for e in self.buffers.edits(space_id, path=path)
            ]
        if viewer == "log" and subject["type"] == "run":
            out["output"] = self.actions.output(space_id, subject["id"], 0, 200)
        if viewer == "test_runner":
            runs = self.actions.runs(space_id, action="run_tests", limit=1)
            results = (runs[0]["result"] or {}) if runs else {}
            tests = results.get("tests", [])
            if path:
                tests = [t for t in tests if t["file"] == path]
            out["results"] = {
                "run": runs[0]["id"] if runs else None,
                "status": runs[0]["status"] if runs else None,
                "counts": results.get("counts", {}),
                "tests": tests[:500],
            }
        if viewer == "diagram" and subject["type"] == "code":
            out["calls"] = {
                "calls": self.code.callees(space_id, subject["id"]),
                "called_by": self.code.callers(space_id, subject["id"]),
            }
        return out

    # ---------- writes ----------

    def place(
        self,
        actor,
        space_id,
        viewer,
        subject,
        size="compact",
        x=0,
        y=0,
        w=None,
        h=None,
        widget=None,
        **kw,
    ):
        event = self.core.apply(
            actor,
            space_id,
            [
                PlaceViewer(
                    op="place_viewer",
                    viewer=viewer,
                    subject=check_anchor(subject),
                    size=size,
                    x=x,
                    y=y,
                    w=w,
                    h=h,
                    widget=widget,
                )
            ],
            **kw,
        )
        return self.placement(space_id, event["operations"][0]["id"])

    def fill(self, actor, space_id, placement, layer, items, **kw) -> dict:
        prepared = []
        for it in items:
            if not isinstance(it, dict):
                raise PrimError("layer.item", "each item is {anchor, kind, tone, label}")
            anchor = check_anchor(it.get("anchor"))
            prepared.append(
                LayerItem(
                    anchor=anchor,
                    kind=it.get("kind", "note"),
                    tone=it.get("tone", "agent" if actor_kind(actor) == "agent" else "neutral"),
                    label=it.get("label", ""),
                    hash=self.code.current_hash(space_id, anchor),
                )
            )
        self.core.apply(
            actor,
            space_id,
            [FillLayer(op="fill_layer", placement=placement, layer=layer, items=prepared)],
            **kw,
        )
        return self.placement(space_id, placement)

    def set_focus(self, actor, space_id, anchor, **kw) -> dict | None:
        self.core.apply(
            actor,
            space_id,
            [SetFocus(op="set_focus", anchor=check_anchor(anchor) if anchor is not None else None)],
            **kw,
        )
        return self.focus(space_id)

    def save_state(self, user: str, space_id: int, placement: int, state: dict) -> dict:
        self.placement(space_id, placement)
        if not self.store.can(user, "view", space_id):
            raise PrimError("grant.denied", "not your space")
        text = j(state)
        if len(text) > 16_000:
            raise PrimError("viewer.state", "a viewer's state is at most 16 KB")
        with self.store.atomic():
            self.store._x(
                """INSERT INTO prim_viewer_state (placement_id, state, updated_at) VALUES (?, ?, ?)
                   ON CONFLICT (placement_id) DO UPDATE SET state = excluded.state,
                   updated_at = excluded.updated_at""",
                (placement, text, self.store._clock()),
            )
        return state

    def report(
        self, user: str, space_id: int, placement: int, kind: str, payload: dict | None = None
    ):
        """A viewer tells Conjury something happened. `selected` moves the
        shared focus; `action_asked` calls one of the viewer's actions (as the
        person); every report can fire widget rules."""
        p = self.placement(space_id, placement)
        v = self.registry[p["viewer"]]
        if kind not in v.reports:
            raise PrimError("viewer.report", f"{v.name} reports {', '.join(v.reports)}")
        payload = payload or {}
        out: dict[str, Any] = {"kind": kind}
        if kind == "selected" and payload.get("anchor") is not None:
            out["focus"] = self.set_focus(user, space_id, payload["anchor"])
        if kind == "action_asked":
            action = payload.get("action")
            if action not in v.actions:
                raise PrimError("viewer.action", f"{v.name} may call {', '.join(v.actions)}")
            out["result"] = self._viewer_action(user, space_id, p, action, payload)
        for fn in list(self.on_report):
            fn(space_id, user, kind, {**payload, "placement": placement, "viewer": v.name})
        return out

    def _viewer_action(self, user, space_id, p, action, payload):
        subject = p["subject"]
        if action == "save":
            path = subject.get("path")
            if subject["type"] == "code":
                a = self.code.anchor(space_id, subject["id"])
                path = a["path"] if a else None
            if not path:
                raise PrimError("viewer.action", "this editor has no file to save")
            return self.buffers.save(user, space_id, path, force=bool(payload.get("force")))
        if action in ("keep_edit", "decline_edit"):
            return self.buffers.decide(user, space_id, int(payload["edit"]), action == "keep_edit")
        if action == "cancel":
            return self.actions.cancel(user, space_id, subject["id"])
        inputs = payload.get("inputs") or {}
        return self.actions.call(
            user, space_id, action, inputs, confirmed=bool(payload.get("confirmed"))
        )
