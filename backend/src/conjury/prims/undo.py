"""In-app undo, through events (decided Dec 17).

Undo takes one applied event back by applying its inverse as a new event
(the log only grows). Not every operation has an inverse yet; those that
don't are named in the refusal. A run is taken back through its action's
declared inverse (`Actions.undo`).
"""

from ..kernel import ops as O
from .base import Core, PrimError, unj
from .viewers import FillLayer, LayerItem, RemoveViewer, SetFocus

UNDOABLE = (
    "create_record",
    "set_cell",
    "link",
    "place",
    "edit_buffer",
    "set_focus",
    "place_viewer",
    "fill_layer",
    "start_run",
)


class Undo:
    def __init__(self, core: Core, buffers, actions):
        self.core = core
        self.store = core.store
        self.buffers = buffers
        self.actions = actions

    def undo(self, user: str, space_id: int, event_id: int) -> dict:
        ev = self.store._one(
            "SELECT * FROM events WHERE id = ? AND space_id = ? AND status = 'applied'",
            (event_id, space_id),
        )
        if ev is None:
            raise PrimError("undo.unknown", f"no applied event {event_id} in this space")
        if not self.store.can(user, "edit", space_id):
            raise PrimError("grant.denied", "you may not edit this space")
        ops = unj(ev["operations"])
        missing = sorted({o["op"] for o in ops if o["op"] not in UNDOABLE})
        if missing:
            raise PrimError("undo.none", f"no undo yet for: {', '.join(missing)}")
        inverse: list = []
        after: list = []
        for o in reversed(ops):
            kind = o["op"]
            if kind == "create_record":
                inverse.append(O.DeleteRecord(op="delete_record", record=o["id"]))
            elif kind == "set_cell":
                inverse.append(
                    O.SetCell(
                        op="set_cell",
                        record=o["record"],
                        slot=o["slot"],
                        value=self._previous_cell(space_id, event_id, o["record"], o["slot"]),
                    )
                )
            elif kind == "link":
                inverse.append(O.Unlink(op="unlink", link=o["id"]))
            elif kind == "place":
                inverse.append(O.Unplace(op="unplace", placement=o["id"]))
            elif kind == "place_viewer":
                inverse.append(RemoveViewer(op="remove_viewer", placement=o["id"]))
            elif kind == "set_focus":
                inverse.append(
                    SetFocus(op="set_focus", anchor=self._previous_focus(space_id, event_id))
                )
            elif kind == "fill_layer":
                items = self._previous_layer(space_id, event_id, o["placement"], o["layer"])
                inverse.append(
                    FillLayer(
                        op="fill_layer",
                        placement=o["placement"],
                        layer=o["layer"],
                        items=[LayerItem.model_validate(i) for i in items],
                    )
                )
            elif kind == "edit_buffer":
                after.append(("change", o["id"]))
            elif kind == "start_run":
                after.append(("run", o["id"]))
        result: dict = {"undone": event_id}
        if inverse:
            event = self.core.apply(user, space_id, inverse, cause=event_id)
            result["event_id"] = event["id"]
        for what, ident in after:
            if what == "change":
                result.setdefault("buffers", []).append(
                    self.buffers.undo(user, space_id, ident)["path"]
                )
            else:
                result.setdefault("runs", []).append(self.actions.undo(user, space_id, ident))
        return result

    def _earlier(self, space_id: int, before: int, needle: str):
        rows = self.store._all(
            "SELECT id, operations FROM events WHERE space_id = ? AND status = 'applied' "
            "AND id < ? "
            "AND operations LIKE ? ORDER BY id DESC",
            (space_id, before, f"%{needle}%"),
        )
        for r in rows:
            yield r["id"], unj(r["operations"])

    def _previous_cell(self, space_id, before, record, slot):
        for _id, ops in self._earlier(space_id, before, ""):
            for o in reversed(ops):
                if o["op"] == "set_cell" and o["record"] == record and o["slot"] == slot:
                    return o.get("value")
                if o["op"] == "create_record" and o.get("id") == record:
                    return (o.get("cells") or {}).get(slot)
        return None

    def _previous_focus(self, space_id, before):
        for _id, ops in self._earlier(space_id, before, "set_focus"):
            for o in reversed(ops):
                if o["op"] == "set_focus":
                    return o.get("anchor")
        return None

    def _previous_layer(self, space_id, before, placement, layer):
        for _id, ops in self._earlier(space_id, before, "fill_layer"):
            for o in reversed(ops):
                if o["op"] == "fill_layer" and o["placement"] == placement and o["layer"] == layer:
                    return o.get("items") or []
        return []
