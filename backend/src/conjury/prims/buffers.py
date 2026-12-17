"""Editing and saving.

An open file is a buffer. The person's typing and an agent's edits both
land as operations (`edit_buffer`) with their source, one change per pause:
the editor sends what changed after the person stops typing.

Saving (decided Dec 17): the person's typing autosaves to disk after a
short pause (a workspace setting switches that off). An agent's edit is a
proposed change until the person keeps it, or is kept at once where a
grant allows (`keep_edit` at level allowed). If the person edited the same
function in the last few seconds, the agent's edit stays proposed whatever
the grant. Every change is in the buffer's history and can be undone; the
person's own git commits are the safety net beyond that.

The buffer text itself is a cache of disk plus changes (not evented); the
changes and proposed edits are evented.
"""

from typing import Any, Literal

from pydantic import Field

from ..kernel.store import Refusal, _Run
from .base import Core, OpModel, PrimError, actor_kind, content_hash, unj
from .code import CodeIndex, Workspace, check_anchor

MAX_EDIT = 1_000_000
# A person's edit to a function this recently makes an agent's edit to it a proposal.
CONCURRENT_MS = 10_000


class EditBuffer(OpModel):
    op: Literal["edit_buffer"]
    path: str = Field(min_length=1, max_length=500)
    start: int = Field(ge=0)
    old: str = Field(max_length=MAX_EDIT)
    new: str = Field(max_length=MAX_EDIT)
    edit: int | None = None  # the proposed edit this keeps


class ProposeEdit(OpModel):
    op: Literal["propose_edit"]
    path: str = Field(min_length=1, max_length=500)
    anchor: str | None = Field(default=None, max_length=600)
    old: str = Field(max_length=MAX_EDIT)
    new: str = Field(max_length=MAX_EDIT)
    reason: str = Field(min_length=1, max_length=500)


class DecideEdit(OpModel):
    op: Literal["decide_edit"]
    edit: int
    status: Literal["kept", "declined", "withdrawn", "outdated"]
    auto: bool = False


def span_diff(old: str, new: str) -> tuple[int, str, str]:
    """The one span that changed: (start, removed, inserted)."""
    if old == new:
        return 0, "", ""
    n = min(len(old), len(new))
    a = 0
    while a < n and old[a] == new[a]:
        a += 1
    b = 0
    while b < n - a and old[len(old) - 1 - b] == new[len(new) - 1 - b]:
        b += 1
    return a, old[a : len(old) - b], new[a : len(new) - b]


class Buffers:
    def __init__(self, core: Core, workspace: Workspace, code: CodeIndex):
        self.core = core
        self.store = core.store
        self.ws = workspace
        self.code = code
        core.op("edit_buffer", EditBuffer)(self._op_edit_buffer)
        core.op("propose_edit", ProposeEdit)(self._op_propose_edit)
        core.op("decide_edit", DecideEdit)(self._op_decide_edit)

    # ---------- buffers ----------

    def _row(self, space_id: int, path: str):
        return self.store._one(
            "SELECT * FROM prim_buffers WHERE space_id = ? AND path = ?", (space_id, path)
        )

    def _norm(self, space_id: int, path: str) -> str:
        return self.ws.rel(space_id, self.ws.resolve(space_id, path, must_exist=False))

    def open(self, space_id: int, path: str) -> dict:
        """The buffer for a file, loading it from disk when it is not open or
        is clean and the disk changed."""
        path = self._norm(space_id, path)
        row = self._row(space_id, path)
        try:
            disk = self.ws.read(space_id, path)
        except PrimError as e:
            if e.code != "path.missing" or row is None:
                raise
            disk = None
        now = self.store._clock()
        with self.store.atomic():
            if row is None:
                if disk is None:
                    raise PrimError("path.missing", f"{path} does not exist")
                self.store._x(
                    """INSERT INTO prim_buffers (space_id, path, text, disk_hash, dirty, version,
                                                 updated_at) VALUES (?, ?, ?, ?, 0, 1, ?)""",
                    (space_id, path, disk, content_hash(disk), now),
                )
            elif not row["dirty"] and disk is not None and content_hash(disk) != row["disk_hash"]:
                self.store._x(
                    "UPDATE prim_buffers SET text = ?, disk_hash = ?, version = version + 1, "
                    "updated_at = ? WHERE id = ?",
                    (disk, content_hash(disk), now, row["id"]),
                )
        return self.buffer(space_id, path)

    def buffer(self, space_id: int, path: str) -> dict:
        row = self._row(space_id, path)
        if row is None:
            raise PrimError("buffer.closed", f"{path} is not open")
        disk_changed = False
        try:
            disk_changed = content_hash(self.ws.read(space_id, path)) != row["disk_hash"]
        except PrimError:
            disk_changed = True
        return {
            "id": row["id"],
            "path": row["path"],
            "text": row["text"],
            "version": row["version"],
            "dirty": bool(row["dirty"]),
            "disk_changed": disk_changed,
            "autosave": (self.ws.info(space_id) or {}).get("autosave", True),
        }

    def _op_edit_buffer(self, run: _Run, op: EditBuffer):
        self.core.may_write(run)
        row = self._row(run.space_id, op.path)
        if op.edit is not None:
            edit = self.store._one(
                "SELECT * FROM prim_edits WHERE id = ? AND space_id = ?", (op.edit, run.space_id)
            )
            if edit is None or edit["path"] != op.path:
                raise Refusal("edit.unknown", f"no proposed edit {op.edit} for {op.path}")
        elif actor_kind(run.actor) == "agent":
            raise Refusal("edit.propose", "an agent's edit is proposed first (propose_edit)")
        if row is not None:
            text = row["text"]
            if text[op.start : op.start + len(op.old)] != op.old:
                raise Refusal("buffer.changed", "the buffer changed under this edit; reload it")
            text = text[: op.start] + op.new + text[op.start + len(op.old) :]
            self.store._x(
                "UPDATE prim_buffers SET text = ?, dirty = 1, version = version + 1, "
                "updated_at = ? "
                "WHERE id = ?",
                (text, run.now, row["id"]),
            )
            buffer_id = row["id"]
        else:
            buffer_id = 0  # replay without the cache: the change is still recorded
        ident = self.store._insert(
            run,
            "prim_buffer_changes",
            {
                "buffer_id": buffer_id,
                "event_id": run.event_id,
                "actor": run.actor,
                "start": op.start,
                "old": op.old,
                "new": op.new,
                "at": run.now,
            },
        )
        run.touched.add(run.space_id)
        self.core.done(run, op, ident)

    def edit(self, user: str, space_id: int, path: str, version: int, text: str) -> dict:
        """The person's change after a pause: the buffer's whole new text. One
        change is recorded; with autosave on it is written to disk."""
        path = self._norm(space_id, path)
        row = self._row(space_id, path)
        if row is None:
            self.open(space_id, path)
            row = self._row(space_id, path)
        if row["version"] != version:
            raise PrimError("buffer.version", "the buffer changed; reload it and try again")
        start, old, new = span_diff(row["text"], text)
        if old or new:
            self.core.apply(
                user,
                space_id,
                [EditBuffer(op="edit_buffer", path=path, start=start, old=old, new=new)],
            )
            self.code.index_text(space_id, path, text)
        out = self.buffer(space_id, path)
        if (old or new) and out["autosave"]:
            out = self.save(user, space_id, path)
        return out

    def save(self, user: str, space_id: int, path: str, force: bool = False) -> dict:
        """Write the buffer to disk, unless the file changed on disk since it
        was loaded (then the person chooses: reload, or save with force)."""
        path = self._norm(space_id, path)
        row = self._row(space_id, path)
        if row is None:
            raise PrimError("buffer.closed", f"{path} is not open")
        if not self.store.can(user, "edit", space_id):
            raise PrimError("grant.denied", "you may not edit this space")
        try:
            disk_hash = content_hash(self.ws.read(space_id, path))
        except PrimError as e:
            if e.code != "path.missing":
                raise
            disk_hash = row["disk_hash"]
        if disk_hash != row["disk_hash"] and not force:
            raise PrimError(
                "buffer.disk_changed",
                f"{path} changed on disk since it was opened; reload it or save anyway",
            )
        h = self.ws.write(space_id, path, row["text"])
        with self.store.atomic():
            self.store._x(
                "UPDATE prim_buffers SET disk_hash = ?, dirty = 0 WHERE id = ? AND version = ?",
                (h, row["id"], row["version"]),
            )
        self.code.index(space_id, [path])
        return self.buffer(space_id, path)

    def reload(self, space_id: int, path: str) -> dict:
        path = self._norm(space_id, path)
        disk = self.ws.read(space_id, path)
        with self.store.atomic():
            self.store._x(
                "UPDATE prim_buffers SET text = ?, disk_hash = ?, dirty = 0, "
                "version = version + 1, "
                "updated_at = ? WHERE space_id = ? AND path = ?",
                (disk, content_hash(disk), self.store._clock(), space_id, path),
            )
        return self.open(space_id, path)

    def history(self, space_id: int, path: str, limit: int = 50) -> list[dict]:
        row = self._row(space_id, self._norm(space_id, path))
        if row is None:
            return []
        rows = self.store._all(
            "SELECT * FROM prim_buffer_changes WHERE buffer_id = ? ORDER BY id DESC LIMIT ?",
            (row["id"], max(1, min(limit, 200))),
        )
        return [
            {
                "id": r["id"],
                "source": self.core.source(r["actor"]).public(),
                "at": r["at"],
                "start": r["start"],
                "removed": len(r["old"]),
                "inserted": len(r["new"]),
                "event_id": r["event_id"],
            }
            for r in rows
        ]

    def undo(self, user: str, space_id: int, change_id: int) -> dict:
        change = self.store._one("SELECT * FROM prim_buffer_changes WHERE id = ?", (change_id,))
        if change is None:
            raise PrimError("change.unknown", f"no change {change_id}")
        row = self.store._one(
            "SELECT * FROM prim_buffers WHERE id = ? AND space_id = ?",
            (change["buffer_id"], space_id),
        )
        if row is None:
            raise PrimError("change.unknown", f"no change {change_id} in this space")
        text = row["text"]
        start = change["start"]
        if text[start : start + len(change["new"])] != change["new"]:
            raise PrimError("undo.changed", "the text changed since; undo the later changes first")
        self.core.apply(
            user,
            space_id,
            [
                EditBuffer(
                    op="edit_buffer",
                    path=row["path"],
                    start=start,
                    old=change["new"],
                    new=change["old"],
                )
            ],
        )
        new_text = self._row(space_id, row["path"])["text"]
        self.code.index_text(space_id, row["path"], new_text)
        out = self.buffer(space_id, row["path"])
        if out["autosave"]:
            out = self.save(user, space_id, row["path"])
        return out

    # ---------- an agent's edits ----------

    def _op_propose_edit(self, run: _Run, op: ProposeEdit):
        self.core.may_write(run)
        ident = self.store._insert(
            run,
            "prim_edits",
            {
                "space_id": run.space_id,
                "path": op.path,
                "anchor": op.anchor,
                "old": op.old,
                "new": op.new,
                "reason": op.reason,
                "status": "pending",
                "actor": run.actor,
                "created_at": run.now,
                "event_id": run.event_id,
            },
        )
        run.touched.add(run.space_id)
        self.core.done(run, op, ident)

    def _op_decide_edit(self, run: _Run, op: DecideEdit):
        edit = self.store._one(
            "SELECT * FROM prim_edits WHERE id = ? AND space_id = ?", (op.edit, run.space_id)
        )
        if edit is None:
            raise Refusal("edit.unknown", f"no proposed edit {op.edit}")
        if edit["status"] != "pending":
            raise Refusal("edit.decided", f"edit {op.edit} is already {edit['status']}")
        if op.status == "withdrawn" or op.auto:
            if run.actor != edit["actor"]:
                raise Refusal("edit.not_yours", "only the edit's proposer can do that")
            if (
                op.auto
                and self.core.level(run.space_id, run.actor, "keep_edit", f"path:{edit['path']}")
                != "allowed"
            ):
                raise Refusal("grant.confirm", "keeping this edit needs the person's yes")
        elif op.status != "outdated":
            if actor_kind(run.actor) == "user":
                pass
            elif not (run.actor == edit["actor"] and actor_kind(run.on_behalf_of) == "user"):
                raise Refusal("grant.user_only", "only the person keeps or declines an edit")
        self.store._x(
            "UPDATE prim_edits SET status = ?, decided_by = ? WHERE id = ?",
            (op.status, run.on_behalf_of or run.actor, op.edit),
        )
        run.touched.add(run.space_id)
        self.core.done(run, op)

    def _locate(self, text: str, old: str) -> int:
        if not old:
            raise PrimError("edit.old", "say which text to replace (old), or give an anchor")
        first = text.find(old)
        if first < 0:
            raise PrimError("edit.not_found", "the old text is not in the file (reload it)")
        if text.find(old, first + 1) >= 0:
            raise PrimError(
                "edit.ambiguous", "the old text appears more than once; give more of it"
            )
        return first

    def propose(
        self,
        actor: str,
        space_id: int,
        path: str | None,
        new: str,
        reason: str,
        old: str | None = None,
        anchor: dict | None = None,
        on_behalf_of: str | None = None,
    ) -> dict:
        """An agent's edit: replace `old` (once in the file) or a code anchor's
        whole text with `new`. Kept at once where the grant allows and the
        person is not editing the same function; otherwise pending."""
        anchor_id = None
        if anchor is not None:
            a = check_anchor(anchor)
            if a["type"] != "code":
                raise PrimError("edit.anchor", "an edit's anchor is a code anchor (a function)")
            src = self.code.source(space_id, a["id"])
            path, old, anchor_id = src["path"], src["text"], a["id"]
        if not path:
            raise PrimError("edit.path", "give a path (or a code anchor)")
        path = self._norm(space_id, path)
        buf = self.open(space_id, path)
        self._locate(buf["text"], old or "")
        event = self.core.apply(
            actor,
            space_id,
            [
                ProposeEdit(
                    op="propose_edit",
                    path=path,
                    anchor=anchor_id or self._anchor_at(space_id, path, buf["text"], old or ""),
                    old=old or "",
                    new=new,
                    reason=reason,
                )
            ],
            on_behalf_of=on_behalf_of,
        )
        edit_id = event["operations"][0]["id"]
        level = self.core.level(space_id, actor, "keep_edit", f"path:{path}")
        busy = self._person_editing(space_id, path, edit_id)
        if level == "allowed" and not busy:
            self._keep(actor, space_id, edit_id, None, auto=True)
            return {**self.edit_info(space_id, edit_id), "kept": True}
        if level == "denied":
            self.core.apply(
                actor, space_id, [DecideEdit(op="decide_edit", edit=edit_id, status="withdrawn")]
            )
            raise PrimError("grant.denied", f"this source may not edit {path}")
        return {
            **self.edit_info(space_id, edit_id),
            "kept": False,
            "why": "you were editing this function" if busy else "keeping it needs your yes",
        }

    def _anchor_at(self, space_id: int, path: str, text: str, old: str) -> str | None:
        if not old:
            return None
        line = text[: text.find(old)].count("\n") + 1
        best = None
        for a in self.code.anchors(space_id, path=path):
            if a["start"] <= line <= a["end"] and (best is None or a["start"] >= best["start"]):
                best = a
        return best["id"] if best else None

    def _person_editing(self, space_id: int, path: str, edit_id: int) -> bool:
        edit = self.store._one("SELECT * FROM prim_edits WHERE id = ?", (edit_id,))
        row = self._row(space_id, path)
        if row is None:
            return False
        since = self.store._clock() - CONCURRENT_MS
        changes = self.store._all(
            "SELECT * FROM prim_buffer_changes WHERE buffer_id = ? AND at >= ? "
            "AND actor LIKE 'user:%'",
            (row["id"], since),
        )
        if not changes:
            return False
        if edit["anchor"] is None:
            return True
        a = self.code.anchor(space_id, edit["anchor"])
        if a is None:
            return True
        text = row["text"]
        for c in changes:
            line = text[: c["start"]].count("\n") + 1
            if a["start"] - 1 <= line <= a["end"] + 1:
                return True
        return False

    def _keep(self, actor: str, space_id: int, edit_id: int, user: str | None, auto=False):
        edit = self.store._one("SELECT * FROM prim_edits WHERE id = ?", (edit_id,))
        buf = self.open(space_id, edit["path"])
        try:
            start = self._locate(buf["text"], edit["old"])
        except PrimError:
            self.core.apply(
                edit["actor"],
                space_id,
                [DecideEdit(op="decide_edit", edit=edit_id, status="outdated")],
            )
            raise PrimError(
                "edit.outdated", "the file changed under this edit; ask for a new one"
            ) from None
        was_dirty = buf["dirty"]
        self.core.apply(
            edit["actor"],
            space_id,
            [
                DecideEdit(op="decide_edit", edit=edit_id, status="kept", auto=auto),
                EditBuffer(
                    op="edit_buffer",
                    path=edit["path"],
                    start=start,
                    old=edit["old"],
                    new=edit["new"],
                    edit=edit_id,
                ),
            ],
            on_behalf_of=user,
        )
        text = self._row(space_id, edit["path"])["text"]
        self.code.index_text(space_id, edit["path"], text)
        info = self.ws.info(space_id) or {}
        if info.get("autosave", True) or not was_dirty:
            owner = user or self._owner(space_id)
            self.save(owner, space_id, edit["path"])

    def _owner(self, space_id: int) -> str:
        return self.core.owner(space_id)

    def decide(self, user: str, space_id: int, edit_id: int, keep: bool) -> dict:
        edit = self.store._one(
            "SELECT * FROM prim_edits WHERE id = ? AND space_id = ?", (edit_id, space_id)
        )
        if edit is None:
            raise PrimError("edit.unknown", f"no proposed edit {edit_id}")
        if not self.store.can(user, "edit", space_id):
            raise PrimError("grant.denied", "you may not edit this space")
        if keep:
            self._keep(edit["actor"], space_id, edit_id, user)
        else:
            self.core.apply(
                user, space_id, [DecideEdit(op="decide_edit", edit=edit_id, status="declined")]
            )
        return self.edit_info(space_id, edit_id)

    def edit_info(self, space_id: int, edit_id: int) -> dict:
        r = self.store._one(
            "SELECT * FROM prim_edits WHERE id = ? AND space_id = ?", (edit_id, space_id)
        )
        if r is None:
            raise PrimError("edit.unknown", f"no proposed edit {edit_id}")
        return {
            "id": r["id"],
            "path": r["path"],
            "anchor": r["anchor"],
            "old": r["old"],
            "new": r["new"],
            "reason": r["reason"],
            "status": r["status"],
            "source": self.core.source(r["actor"]).public(),
            "created_at": r["created_at"],
        }

    def edits(self, space_id: int, path: str | None = None, status: str | None = "pending"):
        sql = "SELECT id FROM prim_edits WHERE space_id = ?"
        args: list[Any] = [space_id]
        if path:
            sql += " AND path = ?"
            args.append(path)
        if status:
            sql += " AND status = ?"
            args.append(status)
        return [
            self.edit_info(space_id, r["id"])
            for r in self.store._all(sql + " ORDER BY id", tuple(args))
        ]


__all__ = ["Buffers", "span_diff", "unj"]
