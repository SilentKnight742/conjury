"""The other two storage layers.

Understanding: what Conjury (or an agent) worked out about code, keyed by
the content hash of what it is about, so the same code is never explained
twice, and kept when the code changes so it can be shown as stale. A
person's correction is pinned: it stays with its subject whatever the hash.
Each entry also keeps the hashes of what its subject calls (one step), so a
change next door marks it "stale nearby".

Views: cheap, versioned data that says how to show things (a layout, a
diagram's choices). A person who wants a totally different view gets a new
version or a new name; nothing about the code or its understanding is
redone for it.
"""

from typing import Any, Literal

from pydantic import Field

from ..kernel.store import Refusal, _Run
from .base import Core, OpModel, PrimError, actor_kind, j, unj
from .code import CodeIndex, check_anchor, refuse_anchor

KIND_PATTERN = r"^[a-z][a-z0-9_]{0,39}$"
MAX_BODY = 64_000


class WriteUnderstanding(OpModel):
    op: Literal["write_understanding"]
    subject: dict
    kind: str = Field(pattern=KIND_PATTERN)
    body: dict
    content_hash: str = Field(min_length=1, max_length=64)
    deps: dict[str, str] = Field(default_factory=dict)
    pinned: bool = False


class WriteView(OpModel):
    op: Literal["write_view"]
    # Set by the store (in the resolved event), ignored when submitted.
    version: int | None = None
    name: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,59}$")
    spec: dict


def subject_key(anchor: dict) -> str:
    return j(anchor)


class Knowledge:
    def __init__(self, core: Core, code: CodeIndex):
        self.core = core
        self.store = core.store
        self.code = code
        core.op("write_understanding", WriteUnderstanding)(self._op_write_understanding)
        core.op("write_view", WriteView)(self._op_write_view)

    # ---------- understanding ----------

    def _op_write_understanding(self, run: _Run, op: WriteUnderstanding):
        self.core.may_write(run)
        anchor = refuse_anchor(op.subject)
        if op.pinned and actor_kind(run.actor) != "user":
            raise Refusal("understanding.pin", "only the person pins a correction")
        if len(j(op.body)) > MAX_BODY:
            raise Refusal("understanding.size", "an entry is at most 64 KB")
        ident = self.store._insert(
            run,
            "prim_understanding",
            {
                "space_id": run.space_id,
                "subject": subject_key(anchor),
                "content_hash": op.content_hash,
                "kind": op.kind,
                "body": j({"value": op.body, "deps": op.deps}),
                "pinned": int(op.pinned),
                "actor": run.actor,
                "created_at": run.now,
            },
        )
        self.core.done(run, op, ident)

    def _deps(self, space_id: int, anchor: dict) -> dict[str, str]:
        if anchor.get("type") != "code":
            return {}
        out = {}
        for callee in self.code.callees(space_id, anchor["id"]):
            a = self.code.anchor(space_id, callee)
            if a:
                out[callee] = a["hash"]
        return out

    def write(
        self,
        actor: str,
        space_id: int,
        subject: dict,
        kind: str,
        body: dict,
        pinned: bool = False,
        on_behalf_of: str | None = None,
    ) -> dict:
        anchor = check_anchor(subject)
        h = self.code.current_hash(space_id, anchor) or "none"
        event = self.core.apply(
            actor,
            space_id,
            [
                WriteUnderstanding(
                    op="write_understanding",
                    subject=anchor,
                    kind=kind,
                    body=body,
                    content_hash=h,
                    deps=self._deps(space_id, anchor),
                    pinned=pinned,
                )
            ],
            on_behalf_of=on_behalf_of,
        )
        return {"id": event["operations"][0]["id"], "content_hash": h, "event_id": event["id"]}

    def read(self, space_id: int, subject: dict, kind: str | None = None) -> list[dict]:
        """Entries about `subject` (newest first per kind), each with its state:
        fresh, stale (its subject changed) or stale_nearby (something it calls
        changed). A pinned correction comes first."""
        anchor = check_anchor(subject)
        current = self.code.current_hash(space_id, anchor)
        sql = "SELECT * FROM prim_understanding WHERE space_id = ? AND subject = ?"
        args: list[Any] = [space_id, subject_key(anchor)]
        if kind:
            sql += " AND kind = ?"
            args.append(kind)
        rows = self.store._all(sql + " ORDER BY pinned DESC, id DESC", tuple(args))
        out: list[dict] = []
        seen: set[tuple[str, int]] = set()
        for r in rows:
            key = (r["kind"], r["pinned"])
            if key in seen:
                continue
            seen.add(key)
            out.append(self._entry(space_id, r, current))
        return out

    def cached(self, space_id: int, subject: dict, kind: str) -> dict | None:
        """A fresh entry for this exact content, wherever it was made (the
        cache: the same code is never explained twice)."""
        anchor = check_anchor(subject)
        current = self.code.current_hash(space_id, anchor)
        if current is None:
            return None
        row = self.store._one(
            """SELECT * FROM prim_understanding WHERE space_id = ? AND content_hash = ?
               AND kind = ? AND pinned = 0 ORDER BY id DESC LIMIT 1""",
            (space_id, current, kind),
        )
        return self._entry(space_id, row, current) if row else None

    def _entry(self, space_id: int, row, current: str | None) -> dict:
        body = unj(row["body"])
        deps = body.get("deps") or {}
        state = "fresh"
        changed = current != row["content_hash"]
        if (current is not None and changed) or (current is None and row["content_hash"] != "none"):
            state = "stale"
        else:
            for callee, h in deps.items():
                a = self.code.anchor(space_id, callee)
                if a is None or a["hash"] != h:
                    state = "stale_nearby"
                    break
        return {
            "id": row["id"],
            "kind": row["kind"],
            "subject": unj(row["subject"]),
            "value": body.get("value"),
            "pinned": bool(row["pinned"]),
            "state": state,
            "source": self.core.source(row["actor"]).public(),
            "created_at": row["created_at"],
        }

    def stale(self, space_id: int) -> list[dict]:
        """Every subject whose newest entry is no longer fresh."""
        rows = self.store._all(
            """SELECT * FROM prim_understanding u WHERE space_id = ? AND id = (
                   SELECT MAX(id) FROM prim_understanding v WHERE v.space_id = u.space_id
                   AND v.subject = u.subject AND v.kind = u.kind AND v.pinned = u.pinned)
               ORDER BY id""",
            (space_id,),
        )
        out = []
        for r in rows:
            anchor = unj(r["subject"])
            entry = self._entry(space_id, r, self.code.current_hash(space_id, anchor))
            if entry["state"] != "fresh":
                out.append(entry)
        return out

    # ---------- views ----------

    def _op_write_view(self, run: _Run, op: WriteView):
        self.core.may_write(run)
        if len(j(op.spec)) > MAX_BODY:
            raise Refusal("view.size", "a view is at most 64 KB")
        row = self.store._one(
            "SELECT MAX(version) AS v FROM prim_views WHERE space_id = ? AND name = ?",
            (run.space_id, op.name),
        )
        version = (row["v"] or 0) + 1
        ident = self.store._insert(
            run,
            "prim_views",
            {
                "space_id": run.space_id,
                "name": op.name,
                "version": version,
                "spec": j(op.spec),
                "actor": run.actor,
                "created_at": run.now,
            },
        )
        self.core.done(run, op, ident, version=version)

    def write_view(self, actor: str, space_id: int, name: str, spec: dict, **kw) -> dict:
        event = self.core.apply(
            actor, space_id, [WriteView(op="write_view", name=name, spec=spec)], **kw
        )
        o = event["operations"][0]
        return {"id": o["id"], "name": name, "version": o["version"], "event_id": event["id"]}

    def view(self, space_id: int, name: str, version: int | None = None) -> dict:
        sql = "SELECT * FROM prim_views WHERE space_id = ? AND name = ?"
        args: list[Any] = [space_id, name]
        if version:
            sql += " AND version = ?"
            args.append(version)
        row = self.store._one(sql + " ORDER BY version DESC LIMIT 1", tuple(args))
        if row is None:
            raise PrimError("view.unknown", f"no view {name}")
        return {
            "id": row["id"],
            "name": row["name"],
            "version": row["version"],
            "spec": unj(row["spec"]),
            "source": self.core.source(row["actor"]).public(),
        }

    def views(self, space_id: int) -> list[dict]:
        rows = self.store._all(
            """SELECT name, MAX(version) AS version FROM prim_views WHERE space_id = ?
               GROUP BY name ORDER BY name""",
            (space_id,),
        )
        return [dict(r) for r in rows]
