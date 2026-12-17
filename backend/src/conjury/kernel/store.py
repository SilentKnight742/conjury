"""The kernel store: one SQLite database, written to move to Postgres unchanged
(ANSI SQL, JSON kept as TEXT, integer millisecond times, recursive CTEs, no
SQLite-only types).

Every change goes through `apply()`:
  1. operations are parsed (elsewhere; a parse error is a plain 422, no event);
  2. inside one transaction, each operation is validated against the current
     state (including earlier operations in the batch) and applied;
  3. the event is recorded with the resolved operations (real ids, cascades,
     taint) and committed.
If any operation breaks a rule, the whole batch is rolled back and a *refused*
event is recorded instead (validator code, operation index, short message).
Nothing is ever half-written.

Events are append-only: this module has no way to update or delete one after
its transaction commits. Current-state tables (nodes, records, cells, links,
placements, grants) are kept in the same transaction as their event, and
`replay()` rebuilds them from applied events alone.

Taint: a value that came from outside (`source`), or was derived from a
tainted cell, or was written by an agent with no source, is tainted, with a
mark (`outside`, `derived`, `agent`). Only a user writing with no source and
no `derived_from` clears it.
"""

import hashlib
import json
import math
import re
import sqlite3
import threading
import time
from collections import deque
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from . import ops as O
from .model import (
    CORE_LINK_KINDS,
    CORE_NODE,
    CORE_SHAPES,
    InvalidValue,
    LinkKind,
    NodeKind,
    Shape,
    Slot,
    check_value,
)
from .sources import (
    NOT_SOURCE_HINT,
    NOT_SOURCES,
    normalise_source,
    normalise_value,
    not_a_maker,
)

REFUSAL_MAX = 300
PAGE_MAX = 200
TREE_DEPTH_MAX = 20

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_hash TEXT NOT NULL UNIQUE,
    created_at   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS shapes (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    mod      TEXT NOT NULL,
    name     TEXT NOT NULL,
    version  INTEGER NOT NULL,
    slots    TEXT NOT NULL,
    UNIQUE (mod, name, version)
);

-- The space is the root node (parent_id NULL, space_id = id).
CREATE TABLE IF NOT EXISTS nodes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id      INTEGER NOT NULL,
    parent_id     INTEGER REFERENCES nodes(id),
    title         TEXT NOT NULL,
    kind          TEXT NOT NULL DEFAULT 'core.node',
    explored      TEXT NOT NULL DEFAULT 'mapped' CHECK (explored IN ('light', 'mapped')),
    created_event INTEGER NOT NULL,
    created_at    INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS nodes_parent ON nodes (parent_id);
CREATE INDEX IF NOT EXISTS nodes_space ON nodes (space_id);

CREATE TABLE IF NOT EXISTS grants (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id  INTEGER NOT NULL,
    actor     TEXT NOT NULL,
    ability   TEXT NOT NULL CHECK (ability IN ('view', 'edit', 'own')),
    node_id   INTEGER NOT NULL REFERENCES nodes(id),
    event_id  INTEGER NOT NULL,
    UNIQUE (actor, ability, node_id)
);

CREATE TABLE IF NOT EXISTS records (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id      INTEGER NOT NULL,
    node_id       INTEGER NOT NULL REFERENCES nodes(id),
    shape_id      INTEGER NOT NULL REFERENCES shapes(id),
    created_event INTEGER NOT NULL,
    created_at    INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS records_node ON records (node_id);

-- A cell's address is (record_id, slot). value is JSON.
CREATE TABLE IF NOT EXISTS cells (
    record_id  INTEGER NOT NULL REFERENCES records(id),
    slot       TEXT NOT NULL,
    kind       TEXT NOT NULL,
    value      TEXT NOT NULL,
    source     TEXT,
    tainted    INTEGER NOT NULL DEFAULT 0,
    mark       TEXT CHECK (mark IN ('outside', 'derived', 'agent')),
    event_id   INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (record_id, slot)
);

-- Endpoints: ('node', id, ''), ('record', id, ''), ('cell', record_id, slot).
CREATE TABLE IF NOT EXISTS links (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id   INTEGER NOT NULL,
    kind       TEXT NOT NULL,
    from_type  TEXT NOT NULL,
    from_id    INTEGER NOT NULL,
    from_slot  TEXT NOT NULL DEFAULT '',
    to_type    TEXT NOT NULL,
    to_id      INTEGER NOT NULL,
    to_slot    TEXT NOT NULL DEFAULT '',
    label      TEXT,
    source     TEXT,
    tainted    INTEGER NOT NULL DEFAULT 0,
    mark       TEXT CHECK (mark IN ('outside', 'derived', 'agent')),
    event_id   INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE (kind, from_type, from_id, from_slot, to_type, to_id, to_slot)
);
CREATE INDEX IF NOT EXISTS links_from ON links (from_type, from_id);
CREATE INDEX IF NOT EXISTS links_to ON links (to_type, to_id);

-- A dotted region on a node's canvas, stored as intent: width, columns and
-- the section it comes after. The app lays it out. x, y: where the person
-- moved it; w, h: the size the person gave it (NULL: laid out, grows).
-- Temporary sections hold a widget's result and go with it.
CREATE TABLE IF NOT EXISTS sections (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id      INTEGER NOT NULL,
    canvas_id     INTEGER NOT NULL REFERENCES nodes(id),
    title         TEXT NOT NULL,
    sub           TEXT,
    width         INTEGER NOT NULL,
    columns       INTEGER NOT NULL,
    after_id      INTEGER,
    x INTEGER, y INTEGER, w INTEGER, h INTEGER,
    temporary     INTEGER NOT NULL DEFAULT 0,
    widget_id     INTEGER,
    created_event INTEGER NOT NULL,
    event_id      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sections_canvas ON sections (canvas_id);

-- Where something sits on a canvas. Without a section: a child node on its
-- parent's map, or (G3) a record or widget on its node. With a section: a
-- canvas object (any node or record of the space, drawn as `view`), at x, y
-- relative to the section.
CREATE TABLE IF NOT EXISTS placements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id    INTEGER NOT NULL,
    canvas_id   INTEGER NOT NULL REFERENCES nodes(id),
    target_type TEXT NOT NULL CHECK (target_type IN ('node', 'record', 'widget')),
    target_id   INTEGER NOT NULL,
    x INTEGER NOT NULL, y INTEGER NOT NULL, w INTEGER NOT NULL, h INTEGER NOT NULL,
    layer       INTEGER NOT NULL DEFAULT 0,
    section     TEXT,
    section_id  INTEGER REFERENCES sections(id),
    view        TEXT,
    made_by     TEXT,
    actor       TEXT,
    event_id    INTEGER NOT NULL,
    UNIQUE (canvas_id, target_type, target_id, section_id)
);
CREATE INDEX IF NOT EXISTS placements_section ON placements (section_id);

-- A child node's card on its parent's canvas, beside the sections it touches
-- (a JSON list of section ids).
CREATE TABLE IF NOT EXISTS node_cards (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id    INTEGER NOT NULL,
    canvas_id   INTEGER NOT NULL REFERENCES nodes(id),
    node_id     INTEGER NOT NULL REFERENCES nodes(id),
    touches     TEXT NOT NULL DEFAULT '[]',
    event_id    INTEGER NOT NULL,
    UNIQUE (canvas_id, node_id)
);

-- What the person has seen of a canvas: objects the agent placed after
-- `event_id` are fresh ("added by Claude Code").
CREATE TABLE IF NOT EXISTS seen (
    actor       TEXT NOT NULL,
    canvas_id   INTEGER NOT NULL,
    event_id    INTEGER NOT NULL,
    PRIMARY KEY (actor, canvas_id)
);

-- A widget: a view (from the kit) bound to a query or to chosen records,
-- with a scope (where it is available) and a rail icon. (G3 also placed
-- widgets on canvases.)
CREATE TABLE IF NOT EXISTS widgets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id      INTEGER NOT NULL,
    node_id       INTEGER NOT NULL REFERENCES nodes(id),
    view          TEXT NOT NULL,
    title         TEXT NOT NULL,
    binding       TEXT NOT NULL,
    config        TEXT NOT NULL DEFAULT '{}',
    scope         TEXT NOT NULL DEFAULT 'layer'
                  CHECK (scope IN ('universal', 'layer', 'resource')),
    layer_kind    TEXT,
    resource_type TEXT,
    resource_id   INTEGER,
    icon          TEXT NOT NULL DEFAULT 'list',
    badge         TEXT,
    overlay       TEXT,
    asked_in      INTEGER,
    created_event INTEGER NOT NULL,
    event_id      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS widgets_node ON widgets (node_id);

-- Append-only. operations: resolved (applied) or as submitted (refused).
CREATE TABLE IF NOT EXISTS events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id     INTEGER NOT NULL,
    time         INTEGER NOT NULL,
    actor        TEXT NOT NULL,
    on_behalf_of TEXT,
    cause_id     INTEGER,
    status       TEXT NOT NULL CHECK (status IN ('applied', 'refused')),
    tainted      INTEGER NOT NULL DEFAULT 0,
    operations   TEXT NOT NULL,
    refusal      TEXT
);
CREATE INDEX IF NOT EXISTS events_space ON events (space_id, id);

-- The nodes an applied event touched (no FK: history outlives deletes).
CREATE TABLE IF NOT EXISTS event_nodes (
    event_id INTEGER NOT NULL REFERENCES events(id),
    node_id  INTEGER NOT NULL,
    PRIMARY KEY (event_id, node_id)
);
CREATE INDEX IF NOT EXISTS event_nodes_node ON event_nodes (node_id, event_id);
"""

# Bumped when a table changes in a way CREATE IF NOT EXISTS cannot apply.
SCHEMA_VERSION = 5

ABILITIES = {"view": ("view", "edit", "own"), "edit": ("edit", "own"), "own": ("own",)}

# Keys a resolved operation carries beyond the submitted form.
_RESOLVED_EXTRA = {"id", "removed", "tainted", "mark"}


class NotFound(Exception):
    """Missing, or not visible to this actor (the two are never told apart)."""


class Refused(Exception):
    """A batch broke a rule; nothing changed. `event` is the refused event."""

    def __init__(self, event: dict):
        super().__init__(event["refusal"]["message"])
        self.event = event


class BadInput(ValueError):
    """Input that cannot be recorded as a refused event (no space exists yet)."""


class Refusal(Exception):
    """Raised inside a run (by a handler or a policy) to refuse the batch."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message[:REFUSAL_MAX]


_Refuse = Refusal


# ---------- internal operations (never accepted from a client) ----------


class CreateSpace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["create_space"]
    title: O.Title
    # The root's node kind (a mod's, e.g. code.repo); core.node by default.
    kind: str | None = None


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["grant"]
    actor: str
    ability: Literal["view", "edit", "own"]
    node: O.IdOrRef


class Revoke(BaseModel):
    """Drop every grant `actor` holds on `node`."""

    model_config = ConfigDict(extra="forbid")
    op: Literal["revoke"]
    actor: str
    node: O.IdOrRef


_OP_MODELS: dict[str, type[BaseModel]] = {
    "create_node": O.CreateNode,
    "rename_node": O.RenameNode,
    "move_node": O.MoveNode,
    "delete_node": O.DeleteNode,
    "create_record": O.CreateRecord,
    "set_cell": O.SetCell,
    "delete_record": O.DeleteRecord,
    "link": O.Link,
    "unlink": O.Unlink,
    "set_node": O.SetNode,
    "place": O.Place,
    "place_node_card": O.PlaceNodeCard,
    "unplace": O.Unplace,
    "create_section": O.CreateSection,
    "move_section": O.MoveSection,
    "delete_section": O.DeleteSection,
    "create_widget": O.CreateWidget,
    "update_widget": O.UpdateWidget,
    "delete_widget": O.DeleteWidget,
    "create_space": CreateSpace,
    "grant": Grant,
    "revoke": Revoke,
}

# What an agent may not do itself, whatever its grants.
AGENT_DELETES = ("delete_node", "delete_record", "unlink")
SOURCED = ("create_record", "set_cell", "link")
# `self`: the agent's own words. Otherwise where an outside value came from;
# `local:clone#task12`: the person's local clone, as a task session reported it.
SOURCE_PATTERN = re.compile(
    r"^(self"
    r"|github:[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}(#[0-9]{1,9}|/[^\s]{1,250})?"
    r"|local:clone#task[0-9]{1,9}"
    r"|local:run#[0-9]{1,12}"
    r"|local:workspace/[^\s]{1,250}"
    r"|url:https?://[^\s]{1,250})$"
)


def is_agent(actor: str | None) -> bool:
    return bool(actor) and actor.startswith("agent:")


def is_service(actor: str | None) -> bool:
    """An outside service (a webhook): everything it writes is outside data."""
    return bool(actor) and actor.startswith("service:")


# A policy sees each operation after it ran (inside the transaction) and the
# nodes it needed edit rights on; it raises Refusal to refuse the batch.
Policy = Callable[[dict, list[int]], None]


@dataclass
class _Run:
    actor: str
    on_behalf_of: str | None
    event_id: int
    now: int
    space_id: int | None
    refs: dict[str, tuple[str, int]] = field(default_factory=dict)
    touched: set[int] = field(default_factory=set)
    tainted: bool = False
    resolved: list[dict] = field(default_factory=list)
    # Replay: the id the original run gave the thing this operation creates.
    forced_id: int | None = None
    # The nodes the current operation needed edit rights on (for policies).
    wrote: list[int] = field(default_factory=list)


def _finite(value: Any) -> Any:
    """JSON has no NaN or infinity: store them as strings (only refused
    batches can carry them, as submitted)."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value).replace("inf", "Infinity").replace("nan", "NaN")
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_finite(v) for v in value]
    return value


def _j(value: Any) -> str:
    return json.dumps(_finite(value), separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class Store:
    def __init__(self, path: str, clock=None):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA journal_mode = WAL")
        self._check_version()
        self._db.executescript(SCHEMA)
        self._lock = threading.RLock()
        self._depth = 0
        self._clock = clock or (lambda: int(time.time() * 1000))
        self._link_kinds: dict[str, LinkKind] = {}
        self._node_kinds: dict[str, NodeKind] = {CORE_NODE.key: CORE_NODE}
        # Shapes a query skips unless it names them (the agent conversation).
        self.hidden_shapes: set[str] = set()
        # Display names per shape key: {"one": "issue", "many": "issues"}.
        self.shape_labels: dict[str, dict[str, str]] = {}
        # Attention rules declared by mods (see conjury.attention).
        self.attention_rules: list = []
        # Layer blocks declared by mods (see conjury.layers): the shape of a
        # node's profile record, of repo changes (the pulse), the left-rail
        # widgets per layer kind, and each shape's default canvas view.
        self.profile_shapes: set[str] = set()
        self.change_shapes: set[str] = set()
        self.widget_templates: list[dict] = []
        self.default_views: dict[str, str] = {}
        # Canvas blocks declared by mods (docs/design/blocks.md): key ->
        # {"shapes": set, "node_kinds": set, "required": [slots],
        #  "footer": bool (needs made_by)}. Checked when an object is placed.
        self.blocks: dict[str, dict] = {}
        # Operations added above the kernel (conjury.prims): op name ->
        # (model, handler(run, op)). They run inside apply() like the kernel's
        # own, are recorded in the same event and replay the same way.
        self.extra_ops: dict[str, tuple[type[BaseModel], Callable]] = {}
        # Current-state tables those operations keep, for dump(): name -> order.
        self.extra_tables: dict[str, str] = {}
        for mod, name, slots in CORE_SHAPES:
            self.register_shape(mod, name, slots)
        for kind in CORE_LINK_KINDS:
            self.register_link_kind(kind)

    def close(self):
        self._db.close()

    def _check_version(self):
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        tables = self._db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'nodes'"
        ).fetchone()[0]
        if tables and version != SCHEMA_VERSION:
            raise RuntimeError(
                f"This database was made by an older Conjury (schema {version}). Rename it "
                f"(for example to conjury.db.v{version}) and start again; it is not migrated."
            )
        self._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def ensure_schema(self, sql: str):
        """Tables owned by layers above the kernel (agent connections)."""
        with self._lock:
            self._db.executescript(sql)

    @contextmanager
    def atomic(self):
        """One transaction; nested calls join the outer one."""
        with self._lock:
            if self._depth:
                self._depth += 1
                try:
                    yield
                finally:
                    self._depth -= 1
                return
            self._depth = 1
            try:
                with self._db:
                    yield
            finally:
                self._depth = 0

    def _one(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchone()

    def _all(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def _x(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args)

    # ---------- blocks: shapes and link kinds (registered in code) ----------

    def register_shape(self, mod: str, name: str, slots: list[dict], version: int = 1) -> Shape:
        parsed = tuple(Slot(**s) for s in slots)
        names = [s.name for s in parsed]
        if len(set(names)) != len(names):
            raise ValueError("duplicate slot names")
        text = _j([s.model_dump(exclude_none=True) for s in parsed])
        with self.atomic():
            row = self._one(
                "SELECT * FROM shapes WHERE mod = ? AND name = ? AND version = ?",
                (mod, name, version),
            )
            if row:
                if row["slots"] != text:
                    raise ValueError(f"{mod}.{name}@{version} is already registered differently")
                return self._shape(row)
            cur = self._x(
                "INSERT INTO shapes (mod, name, version, slots) VALUES (?, ?, ?, ?)",
                (mod, name, version, text),
            )
            return self._shape(self._one("SELECT * FROM shapes WHERE id = ?", (cur.lastrowid,)))

    def register_link_kind(self, kind: LinkKind):
        self._link_kinds[kind.key] = kind

    def register_node_kind(self, kind: NodeKind):
        self._node_kinds[kind.key] = kind

    def link_kind(self, key: str) -> LinkKind | None:
        return self._link_kinds.get(key)

    def node_kind(self, key: str) -> NodeKind | None:
        return self._node_kinds.get(key)

    def node_kinds(self) -> list[dict]:
        return [k.public() for k in sorted(self._node_kinds.values(), key=lambda k: k.key)]

    @staticmethod
    def _shape(row) -> Shape:
        return Shape(
            id=row["id"],
            mod=row["mod"],
            name=row["name"],
            version=row["version"],
            slots=tuple(Slot(**s) for s in json.loads(row["slots"])),
        )

    def shape_by_id(self, shape_id: int) -> Shape:
        return self._shape(self._one("SELECT * FROM shapes WHERE id = ?", (shape_id,)))

    def shape_by_key(self, key: str) -> Shape | None:
        base, _, version = key.partition("@")
        mod, _, name = base.partition(".")
        if version:
            row = self._one(
                "SELECT * FROM shapes WHERE mod = ? AND name = ? AND version = ?",
                (mod, name, int(version)),
            )
        else:
            row = self._one(
                "SELECT * FROM shapes WHERE mod = ? AND name = ? ORDER BY version DESC LIMIT 1",
                (mod, name),
            )
        return self._shape(row) if row else None

    def shapes(self) -> list[dict]:
        rows = self._all("SELECT * FROM shapes ORDER BY mod, name, version")
        out = []
        for r in rows:
            shape = self._shape(r).public()
            if shape["key"] in self.shape_labels:
                shape["label"] = self.shape_labels[shape["key"]]
            out.append(shape)
        return out

    def link_kinds(self) -> list[dict]:
        return [k.public() for k in sorted(self._link_kinds.values(), key=lambda k: k.key)]

    # ---------- actors and grants ----------

    def user_actor(self, visitor: str) -> str:
        """The actor for an anonymous visitor token (the token itself is never stored)."""
        digest = hashlib.sha256(visitor.encode()).hexdigest()
        with self.atomic():
            row = self._one("SELECT id FROM users WHERE visitor_hash = ?", (digest,))
            if row:
                return f"user:{row['id']}"
            cur = self._x(
                "INSERT INTO users (visitor_hash, created_at) VALUES (?, ?)",
                (digest, self._clock()),
            )
            return f"user:{cur.lastrowid}"

    def _ancestors(self, node_id: int) -> list[int]:
        rows = self._all(
            """WITH RECURSIVE up(id, parent_id) AS (
                   SELECT id, parent_id FROM nodes WHERE id = ?
                   UNION ALL
                   SELECT n.id, n.parent_id FROM nodes n JOIN up ON n.id = up.parent_id)
               SELECT id FROM up""",
            (node_id,),
        )
        return [r["id"] for r in rows]

    def _subtree(self, node_id: int) -> list[int]:
        rows = self._all(
            """WITH RECURSIVE down(id) AS (
                   SELECT id FROM nodes WHERE id = ?
                   UNION ALL
                   SELECT n.id FROM nodes n JOIN down ON n.parent_id = down.id)
               SELECT id FROM down""",
            (node_id,),
        )
        return [r["id"] for r in rows]

    def can(self, actor: str, ability: str, node_id: int) -> bool:
        """The permission hook: a grant on the node or any ancestor."""
        ids = self._ancestors(node_id)
        if not ids:
            return False
        holes = ",".join("?" * len(ids))
        abilities = ABILITIES[ability]
        row = self._one(
            f"SELECT 1 FROM grants WHERE actor = ? AND node_id IN ({holes}) "  # noqa: S608
            f"AND ability IN ({','.join('?' * len(abilities))}) LIMIT 1",
            (actor, *ids, *abilities),
        )
        return row is not None

    def revoke_all(self, actor: str, space_id: int):
        """Test hook: drop an actor's grants in a space (no event; G1 has no revoke op)."""
        with self.atomic():
            self._x("DELETE FROM grants WHERE actor = ? AND space_id = ?", (actor, space_id))

    # ---------- the write path ----------

    def create_space(
        self,
        actor: str,
        title: str,
        brief: str,
        repo: str | None = None,
        kind: str | None = None,
    ) -> dict:
        """A new space: the root node (of `kind`, a root kind), the owner's
        grant and the brief, as one event."""
        cells: dict[str, Any] = {"text": brief}
        if repo:
            cells["repo"] = repo
        shape = self.shape_by_key("core.brief")
        for slot in shape.slots:
            try:
                check_value(slot, cells.get(slot.name))
            except InvalidValue as e:
                raise BadInput(str(e)) from None
        operations = [
            CreateSpace(op="create_space", title=title, kind=kind),
            Grant(op="grant", actor=actor, ability="own", node="$space"),
            O.CreateRecord(op="create_record", node="$space", shape="core.brief", cells=cells),
        ]
        return self._execute(actor, None, operations, None, None)

    def grant(self, actor: str, space_id: int, grantee: str, ability: str, node_id: int) -> dict:
        """Give `grantee` an ability on a node (the actor must own it)."""
        op = Grant(op="grant", actor=grantee, ability=ability, node=node_id)
        return self.apply(actor, space_id, [op])

    def apply(
        self,
        actor: str,
        space_id: int,
        operations: list[BaseModel],
        cause: int | None = None,
        on_behalf_of: str | None = None,
        policy: Policy | None = None,
    ) -> dict:
        """Validate and apply a batch in one transaction; return its event.

        Raises NotFound when the space is not visible to the actor (no event),
        and Refused (with a refused event) when any operation breaks a rule,
        including a rule of the caller's `policy` (the MCP outline gate).
        """
        root = self._one("SELECT * FROM nodes WHERE id = ? AND parent_id IS NULL", (space_id,))
        # Any grant in the space lets a batch in; each operation is then checked
        # against the node it touches.
        member = self._one(
            "SELECT 1 FROM grants WHERE actor = ? AND space_id = ? LIMIT 1", (actor, space_id)
        )
        if root is None or member is None:
            raise NotFound("space")
        return self._execute(actor, space_id, operations, cause, on_behalf_of, policy)

    def _execute(self, actor, space_id, operations, cause, on_behalf_of, policy=None) -> dict:
        with self._lock:
            now = self._clock()
            try:
                with self.atomic():
                    cur = self._x(
                        """INSERT INTO events (space_id, time, actor, on_behalf_of, cause_id,
                                               status, operations)
                           VALUES (?, ?, ?, ?, ?, 'applied', '[]')""",
                        (space_id or 0, now, actor, on_behalf_of, cause),
                    )
                    run = _Run(actor, on_behalf_of, cur.lastrowid, now, space_id)
                    if cause is not None:
                        self._check_cause(run, cause)
                    for index, op in enumerate(operations):
                        try:
                            self._check_actor_rules(run, op)
                            run.wrote = []
                            self._do(run, op)
                            if policy is not None:
                                policy(run.resolved[-1], list(run.wrote))
                        except _Refuse as r:
                            r.index = index
                            raise
                    self._finish(run)
                return self.event_by_id(run.event_id)
            except _Refuse as r:
                if space_id is None:  # space creation: nothing to record a refusal in
                    raise BadInput(r.message) from None
                with self.atomic():
                    cur = self._x(
                        """INSERT INTO events (space_id, time, actor, on_behalf_of, cause_id,
                                               status, operations, refusal)
                           VALUES (?, ?, ?, ?, ?, 'refused', ?, ?)""",
                        (
                            space_id,
                            now,
                            actor,
                            on_behalf_of,
                            cause,
                            _j([O.dump(op) for op in operations]),
                            _j(
                                {
                                    "index": getattr(r, "index", None),
                                    "code": r.code,
                                    "message": r.message,
                                }
                            ),
                        ),
                    )
                raise Refused(self.event_by_id(cur.lastrowid)) from None

    def _finish(self, run: _Run):
        self._x(
            "UPDATE events SET space_id = ?, operations = ?, tainted = ? WHERE id = ?",
            (run.space_id, _j(run.resolved), int(run.tainted), run.event_id),
        )
        for node_id in sorted(run.touched):
            self._x(
                "INSERT INTO event_nodes (event_id, node_id) VALUES (?, ?)",
                (run.event_id, node_id),
            )

    def _check_cause(self, run: _Run, cause: int):
        row = self._one(
            "SELECT tainted FROM events WHERE id = ? AND space_id = ? AND status = 'applied'",
            (cause, run.space_id),
        )
        if row is None:
            raise _Refuse("space.mismatch", f"event {cause} is not in this space")
        run.tainted = run.tainted or bool(row["tainted"])

    def _check_actor_rules(self, run: _Run, op: BaseModel):
        """Rules for agents, whatever their grants: no deletes (the user confirms
        them, see request_delete), and every value says where it came from."""
        if is_service(run.actor) and op.op in AGENT_DELETES:
            raise _Refuse("confirm.required", "a service cannot delete")
        if not is_agent(run.actor):
            if getattr(op, "source", None) == "self":
                raise _Refuse("source.self", "source 'self' is for agents' own words")
            return
        if op.op in AGENT_DELETES:
            raise _Refuse("confirm.required", "an agent cannot delete; the user confirms deletes")
        if op.op in SOURCED:
            if not op.source:
                raise _Refuse(
                    "source.required", "an agent write needs a source ('self' or outside)"
                )
            if op.source.strip().lower() in NOT_SOURCES:
                raise _Refuse("source.format", f"'{op.source}' {NOT_SOURCE_HINT}")
            op.source = normalise_source(op.source)
            if not SOURCE_PATTERN.match(op.source):
                raise _Refuse(
                    "source.format",
                    "source must be 'self', 'github:owner/repo[#n|/path]' or "
                    "'url:https://...', e.g. 'github:o/r/blob/main/x.py'",
                )

    def register_op(self, name: str, model: type[BaseModel], handler: Callable):
        """An operation from a layer above the kernel; `handler(run, op)` uses
        the same helpers as the kernel's handlers and appends its resolved form."""
        if name in _OP_MODELS or name in self.extra_ops:
            raise ValueError(f"operation {name} already exists")
        self.extra_ops[name] = (model, handler)

    def _do(self, run: _Run, op: BaseModel):
        extra = self.extra_ops.get(op.op)
        if extra is not None:
            extra[1](run, op)
            return
        handler = getattr(self, f"_op_{op.op}")
        handler(run, op)

    # ---------- lookups inside a run (everything scoped to the space) ----------

    def _ref(self, run: _Run, x, expected: str) -> int:
        if isinstance(x, int):
            return x
        name = x[1:]
        if name not in run.refs:
            raise _Refuse("ref.unknown", f"{x} was not created earlier in this batch")
        kind, value = run.refs[name]
        if kind != expected:
            raise _Refuse("ref.type", f"{x} is a {kind}, not a {expected}")
        return value

    def _new_ref(self, run: _Run, ref: str | None, kind: str, value: int):
        if ref is None:
            return
        if ref in run.refs:
            raise _Refuse("ref.duplicate", f"${ref} is already used in this batch")
        run.refs[ref] = (kind, value)

    def _node(self, run: _Run, x):
        node_id = self._ref(run, x, "node")
        row = self._one(
            "SELECT * FROM nodes WHERE id = ? AND space_id = ?", (node_id, run.space_id)
        )
        if row is None:
            raise _Refuse("space.mismatch", f"node {node_id} is not in this space")
        return row

    def _record(self, run: _Run, x):
        record_id = self._ref(run, x, "record")
        row = self._one(
            "SELECT * FROM records WHERE id = ? AND space_id = ?", (record_id, run.space_id)
        )
        if row is None:
            raise _Refuse("space.mismatch", f"record {record_id} is not in this space")
        return row

    def _cell(self, run: _Run, addr: O.CellAddr):
        record = self._record(run, addr.record)
        row = self._one(
            "SELECT * FROM cells WHERE record_id = ? AND slot = ?", (record["id"], addr.slot)
        )
        if row is None:
            raise _Refuse("cell.unknown", f"record {record['id']} has no slot {addr.slot}")
        return row

    def _endpoint(self, run: _Run, ep: O.Endpoint) -> tuple[str, int, str, int]:
        """(type, id, slot, home node) for a link end or placement target."""
        if ep.type == "widget":
            raise _Refuse("link.endpoint", "a widget cannot be linked")
        if ep.type == "cell":
            if ep.slot is None:
                raise _Refuse("link.endpoint", "a cell endpoint needs a slot")
            cell = self._cell(run, O.CellAddr(record=ep.id, slot=ep.slot))
            record = self._record(run, cell["record_id"])
            return "cell", record["id"], ep.slot, record["node_id"]
        if ep.slot is not None:
            raise _Refuse("link.endpoint", "only a cell endpoint takes a slot")
        if ep.type == "node":
            node = self._node(run, ep.id)
            return "node", node["id"], "", node["id"]
        record = self._record(run, ep.id)
        return "record", record["id"], "", record["node_id"]

    def _may_write(self, run: _Run, node_id: int):
        run.wrote.append(node_id)
        for who in filter(None, (run.actor, run.on_behalf_of)):
            if not self.can(who, "edit", node_id):
                raise _Refuse("grant.denied", f"{who} may not edit node {node_id}")

    def _taint(self, run: _Run, source, derived_from) -> tuple[bool, str | None, list[dict]]:
        derived = []
        derived_tainted = False
        for addr in derived_from or []:
            cell = self._cell(run, addr)
            derived.append({"record": cell["record_id"], "slot": cell["slot"]})
            derived_tainted = derived_tainted or bool(cell["tainted"])
        if (source and source != "self") or is_service(run.actor):
            return True, "outside", derived
        if derived_tainted:
            return True, "derived", derived
        if run.actor.startswith("agent:"):
            return True, "agent", derived
        return False, None, derived

    def _insert(self, run: _Run, table: str, values: dict) -> int:
        if run.forced_id is not None:
            values = {"id": run.forced_id, **values}
        cols = ", ".join(values)
        holes = ", ".join("?" * len(values))
        cur = self._x(f"INSERT INTO {table} ({cols}) VALUES ({holes})", tuple(values.values()))  # noqa: S608
        return cur.lastrowid if run.forced_id is None else run.forced_id

    # ---------- operation handlers ----------

    def _op_create_space(self, run: _Run, op: CreateSpace):
        kind = self._kind(op.kind or CORE_NODE.key)
        self._check_nesting(kind, None)
        node_id = self._insert(
            run,
            "nodes",
            {
                "space_id": 0,
                "parent_id": None,
                "title": op.title,
                "kind": kind.key,
                "created_event": run.event_id,
                "created_at": run.now,
            },
        )
        self._x("UPDATE nodes SET space_id = ? WHERE id = ?", (node_id, node_id))
        run.space_id = node_id
        run.refs["space"] = ("node", node_id)
        run.touched.add(node_id)
        run.resolved.append({"op": "create_space", "id": node_id, "title": op.title})

    def _op_grant(self, run: _Run, op: Grant):
        node = self._node(run, op.node)
        creating = run.resolved and run.resolved[0]["op"] == "create_space"
        if not creating and not self.can(run.actor, "own", node["id"]):
            raise _Refuse("grant.denied", f"{run.actor} does not own node {node['id']}")
        grant_id = self._insert(
            run,
            "grants",
            {
                "space_id": run.space_id,
                "actor": op.actor,
                "ability": op.ability,
                "node_id": node["id"],
                "event_id": run.event_id,
            },
        )
        run.touched.add(node["id"])
        run.resolved.append(
            {
                "op": "grant",
                "id": grant_id,
                "actor": op.actor,
                "ability": op.ability,
                "node": node["id"],
            }
        )

    def _op_revoke(self, run: _Run, op: Revoke):
        node = self._node(run, op.node)
        if not self.can(run.actor, "own", node["id"]):
            raise _Refuse("grant.denied", f"{run.actor} does not own node {node['id']}")
        rows = self._all(
            "SELECT id FROM grants WHERE actor = ? AND node_id = ? ORDER BY id",
            (op.actor, node["id"]),
        )
        self._delete_ids("grants", [r["id"] for r in rows])
        run.touched.add(node["id"])
        run.resolved.append(
            {
                "op": "revoke",
                "actor": op.actor,
                "node": node["id"],
                "removed": {"grants": [r["id"] for r in rows]},
            }
        )

    def _kind(self, key: str) -> NodeKind:
        kind = self._node_kinds.get(key)
        if kind is None:
            raise _Refuse("node.kind_unknown", f"no node kind {key}")
        return kind

    def _check_nesting(self, kind: NodeKind, parent_kind: str | None):
        if not kind.allows_parent(parent_kind):
            where = f"inside a {parent_kind}" if parent_kind else "at the root"
            raise _Refuse("node.kind_nesting", f"a {kind.key} cannot sit {where}")

    def _op_create_node(self, run: _Run, op: O.CreateNode):
        parent = self._node(run, op.parent)
        kind = self._kind(op.kind or CORE_NODE.key)
        self._check_nesting(kind, parent["kind"])
        self._may_write(run, parent["id"])
        explored = op.explored or "mapped"
        node_id = self._insert(
            run,
            "nodes",
            {
                "space_id": run.space_id,
                "parent_id": parent["id"],
                "title": op.title,
                "kind": kind.key,
                "explored": explored,
                "created_event": run.event_id,
                "created_at": run.now,
            },
        )
        self._new_ref(run, op.ref, "node", node_id)
        run.touched.update((node_id, parent["id"]))
        run.resolved.append(
            {
                "op": "create_node",
                "id": node_id,
                "parent": parent["id"],
                "title": op.title,
                "kind": kind.key,
                "explored": explored,
            }
        )

    def _op_set_node(self, run: _Run, op: O.SetNode):
        node = self._node(run, op.node)
        self._may_write(run, node["id"])
        resolved: dict[str, Any] = {"op": "set_node", "node": node["id"]}
        if op.kind is not None:
            kind = self._kind(op.kind)
            parent_kind = None
            if node["parent_id"] is not None:
                parent_kind = self._one(
                    "SELECT kind FROM nodes WHERE id = ?", (node["parent_id"],)
                )["kind"]
            self._check_nesting(kind, parent_kind)
            for child in self._all("SELECT kind FROM nodes WHERE parent_id = ?", (node["id"],)):
                self._check_nesting(self._kind(child["kind"]), kind.key)
            self._x("UPDATE nodes SET kind = ? WHERE id = ?", (kind.key, node["id"]))
            resolved["kind"] = kind.key
        if op.explored is not None:
            self._x("UPDATE nodes SET explored = ? WHERE id = ?", (op.explored, node["id"]))
            resolved["explored"] = op.explored
        run.touched.add(node["id"])
        run.resolved.append(resolved)

    def _op_rename_node(self, run: _Run, op: O.RenameNode):
        node = self._node(run, op.node)
        self._may_write(run, node["id"])
        self._x("UPDATE nodes SET title = ? WHERE id = ?", (op.title, node["id"]))
        run.touched.add(node["id"])
        run.resolved.append({"op": "rename_node", "node": node["id"], "title": op.title})

    def _op_move_node(self, run: _Run, op: O.MoveNode):
        node = self._node(run, op.node)
        parent = self._node(run, op.parent)
        if node["parent_id"] is None:
            raise _Refuse("node.root", "the space itself cannot be moved")
        if parent["id"] in self._subtree(node["id"]):
            raise _Refuse("node.cycle", f"node {node['id']} cannot move inside itself")
        self._check_nesting(self._kind(node["kind"]), parent["kind"])
        self._may_write(run, node["id"])
        self._may_write(run, parent["id"])
        removed = [
            r["id"]
            for r in self._all(
                "SELECT id FROM placements WHERE target_type = 'node' AND target_id = ?",
                (node["id"],),
            )
        ]
        self._x(
            "DELETE FROM placements WHERE target_type = 'node' AND target_id = ?", (node["id"],)
        )
        self._x("UPDATE nodes SET parent_id = ? WHERE id = ?", (parent["id"], node["id"]))
        run.touched.update((node["id"], node["parent_id"], parent["id"]))
        run.resolved.append(
            {
                "op": "move_node",
                "node": node["id"],
                "parent": parent["id"],
                "removed": {"placements": removed},
            }
        )

    def _links_touching(self, node_ids: list[int], record_ids: list[int]) -> list[int]:
        out: set[int] = set()
        for ids, types in ((node_ids, ("node",)), (record_ids, ("record", "cell"))):
            if not ids:
                continue
            holes = ",".join("?" * len(ids))
            tholes = ",".join("?" * len(types))
            rows = self._all(
                f"""SELECT id FROM links
                    WHERE (from_type IN ({tholes}) AND from_id IN ({holes}))
                       OR (to_type IN ({tholes}) AND to_id IN ({holes}))""",  # noqa: S608
                (*types, *ids, *types, *ids),
            )
            out.update(r["id"] for r in rows)
        return sorted(out)

    def _delete_ids(self, table: str, ids: list[int], column: str = "id"):
        if ids:
            holes = ",".join("?" * len(ids))
            self._x(f"DELETE FROM {table} WHERE {column} IN ({holes})", tuple(ids))  # noqa: S608

    def _op_delete_node(self, run: _Run, op: O.DeleteNode):
        node = self._node(run, op.node)
        if node["parent_id"] is None:
            raise _Refuse("node.root", "the space itself cannot be deleted")
        self._may_write(run, node["id"])
        nodes = self._subtree(node["id"])
        holes = ",".join("?" * len(nodes))
        records = [
            r["id"]
            for r in self._all(f"SELECT id FROM records WHERE node_id IN ({holes})", tuple(nodes))  # noqa: S608
        ]
        links = self._links_touching(nodes, records)
        rholes = ",".join("?" * len(records)) or "NULL"
        widgets = [
            r["id"]
            for r in self._all(f"SELECT id FROM widgets WHERE node_id IN ({holes})", tuple(nodes))  # noqa: S608
        ]
        wholes = ",".join("?" * len(widgets)) or "NULL"
        sections = [
            r["id"]
            for r in self._all(
                f"""SELECT id FROM sections
                    WHERE canvas_id IN ({holes}) OR widget_id IN ({wholes})""",  # noqa: S608
                (*nodes, *widgets),
            )
        ]
        sholes = ",".join("?" * len(sections)) or "NULL"
        placements = [
            r["id"]
            for r in self._all(
                f"""SELECT id FROM placements
                    WHERE canvas_id IN ({holes})
                       OR section_id IN ({sholes})
                       OR (target_type = 'node' AND target_id IN ({holes}))
                       OR (target_type = 'record' AND target_id IN ({rholes}))
                       OR (target_type = 'widget' AND target_id IN ({wholes}))""",  # noqa: S608
                (*nodes, *sections, *nodes, *records, *widgets),
            )
        ]
        cards = [
            r["id"]
            for r in self._all(
                f"""SELECT id FROM node_cards
                    WHERE canvas_id IN ({holes}) OR node_id IN ({holes})""",  # noqa: S608
                (*nodes, *nodes),
            )
        ]
        self._delete_ids("links", links)
        self._delete_ids("placements", placements)
        self._delete_ids("node_cards", cards)
        self._delete_ids("sections", sections)
        self._delete_ids("widgets", widgets)
        self._delete_ids("cells", records, "record_id")
        self._delete_ids("records", records)
        self._delete_ids("grants", nodes, "node_id")
        # Children before parents, so the parent reference never dangles.
        for node_id in reversed(nodes):
            self._x("DELETE FROM nodes WHERE id = ?", (node_id,))
        run.touched.update((node["id"], node["parent_id"]))
        run.resolved.append(
            {
                "op": "delete_node",
                "node": node["id"],
                "removed": {
                    "nodes": sorted(nodes),
                    "records": records,
                    "links": links,
                    "placements": sorted(placements),
                    "sections": sorted(sections),
                    "widgets": widgets,
                },
            }
        )

    def _op_create_record(self, run: _Run, op: O.CreateRecord):
        node = self._node(run, op.node)
        self._may_write(run, node["id"])
        shape = self.shape_by_key(op.shape)
        if shape is None:
            raise _Refuse("shape.unknown", f"no shape {op.shape}")
        for slot in op.cells:
            if shape.slot(slot) is None:
                raise _Refuse("cell.unknown", f"{shape.key} has no slot {slot}")
        values = {}
        for slot in shape.slots:
            try:
                raw = op.cells.get(slot.name)
                if is_agent(run.actor):
                    raw = normalise_value(slot, raw)
                values[slot.name] = check_value(slot, raw)
            except InvalidValue as e:
                raise _Refuse(e.code, str(e)) from None
        tainted, mark, derived = self._taint(run, op.source, op.derived_from)
        record_id = self._insert(
            run,
            "records",
            {
                "space_id": run.space_id,
                "node_id": node["id"],
                "shape_id": shape.id,
                "created_event": run.event_id,
                "created_at": run.now,
            },
        )
        for slot in shape.slots:
            value = values[slot.name]
            written = value is not None
            self._x(
                """INSERT INTO cells (record_id, slot, kind, value, source, tainted, mark,
                                      event_id, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record_id,
                    slot.name,
                    slot.kind,
                    _j(value),
                    op.source if written else None,
                    int(tainted and written),
                    mark if written else None,
                    run.event_id,
                    run.now,
                ),
            )
        self._new_ref(run, op.ref, "record", record_id)
        run.tainted = run.tainted or tainted
        run.touched.add(node["id"])
        resolved = {
            "op": "create_record",
            "id": record_id,
            "node": node["id"],
            "shape": f"{shape.key}@{shape.version}",
            "cells": {k: v for k, v in values.items() if v is not None},
            "tainted": tainted,
        }
        if op.source:
            resolved["source"] = op.source
        if derived:
            resolved["derived_from"] = derived
        if mark:
            resolved["mark"] = mark
        run.resolved.append(resolved)

    def _op_set_cell(self, run: _Run, op: O.SetCell):
        record = self._record(run, op.record)
        self._may_write(run, record["node_id"])
        shape = self.shape_by_id(record["shape_id"])
        slot = shape.slot(op.slot)
        if slot is None:
            raise _Refuse("cell.unknown", f"{shape.key} has no slot {op.slot}")
        try:
            raw = normalise_value(slot, op.value) if is_agent(run.actor) else op.value
            value = check_value(slot, raw)
        except InvalidValue as e:
            raise _Refuse(e.code, str(e)) from None
        tainted, mark, derived = self._taint(run, op.source, op.derived_from)
        if value is None:
            tainted, mark = False, None
        self._x(
            """UPDATE cells SET value = ?, source = ?, tainted = ?, mark = ?, event_id = ?,
                                updated_at = ?
               WHERE record_id = ? AND slot = ?""",
            (
                _j(value),
                op.source,
                int(tainted),
                mark,
                run.event_id,
                run.now,
                record["id"],
                slot.name,
            ),
        )
        run.tainted = run.tainted or tainted
        run.touched.add(record["node_id"])
        resolved = {
            "op": "set_cell",
            "record": record["id"],
            "slot": slot.name,
            "value": value,
            "tainted": tainted,
        }
        if op.source:
            resolved["source"] = op.source
        if derived:
            resolved["derived_from"] = derived
        if mark:
            resolved["mark"] = mark
        run.resolved.append(resolved)

    def _op_delete_record(self, run: _Run, op: O.DeleteRecord):
        record = self._record(run, op.record)
        self._may_write(run, record["node_id"])
        links = self._links_touching([], [record["id"]])
        placements = [
            r["id"]
            for r in self._all(
                "SELECT id FROM placements WHERE target_type = 'record' AND target_id = ?",
                (record["id"],),
            )
        ]
        self._delete_ids("links", links)
        self._delete_ids("placements", placements)
        self._x("DELETE FROM cells WHERE record_id = ?", (record["id"],))
        self._x("DELETE FROM records WHERE id = ?", (record["id"],))
        run.touched.add(record["node_id"])
        run.resolved.append(
            {
                "op": "delete_record",
                "record": record["id"],
                "removed": {"links": links, "placements": placements},
            }
        )

    def _reachable(self, kind: str, start: tuple, goal: tuple) -> bool:
        """Is `goal` reachable from `start` along links of `kind`?"""
        seen = {start}
        queue = deque([start])
        while queue:
            t, i, s = queue.popleft()
            if (t, i, s) == goal:
                return True
            for r in self._all(
                "SELECT to_type, to_id, to_slot FROM links "
                "WHERE kind = ? AND from_type = ? AND from_id = ? AND from_slot = ?",
                (kind, t, i, s),
            ):
                nxt = (r["to_type"], r["to_id"], r["to_slot"])
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return False

    def _op_link(self, run: _Run, op: O.Link):
        kind = self._link_kinds.get(op.kind)
        if kind is None:
            raise _Refuse("link.kind_unknown", f"no link kind {op.kind}")
        ft, fid, fslot, fhome = self._endpoint(run, op.from_)
        tt, tid, tslot, thome = self._endpoint(run, op.to)
        if ft not in kind.from_types or tt not in kind.to_types:
            raise _Refuse("link.type", f"{kind.key} cannot link a {ft} to a {tt}")
        if (ft, fid, fslot) == (tt, tid, tslot):
            raise _Refuse("link.self", "a thing cannot link to itself")
        self._may_write(run, fhome)
        if self._one(
            """SELECT 1 FROM links WHERE kind = ? AND from_type = ? AND from_id = ?
               AND from_slot = ? AND to_type = ? AND to_id = ? AND to_slot = ?""",
            (kind.key, ft, fid, fslot, tt, tid, tslot),
        ):
            raise _Refuse("link.duplicate", "this link already exists")
        if kind.max_out is not None:
            count = self._one(
                """SELECT COUNT(*) AS n FROM links WHERE kind = ? AND from_type = ?
                   AND from_id = ? AND from_slot = ?""",
                (kind.key, ft, fid, fslot),
            )["n"]
            if count >= kind.max_out:
                raise _Refuse(
                    "link.max_out", f"{kind.key} allows at most {kind.max_out} from one end"
                )
        if kind.acyclic and self._reachable(kind.key, (tt, tid, tslot), (ft, fid, fslot)):
            raise _Refuse("link.cycle", f"{kind.key} links cannot form a cycle")
        tainted, mark, derived = self._taint(run, op.source, op.derived_from)
        link_id = self._insert(
            run,
            "links",
            {
                "space_id": run.space_id,
                "kind": kind.key,
                "from_type": ft,
                "from_id": fid,
                "from_slot": fslot,
                "to_type": tt,
                "to_id": tid,
                "to_slot": tslot,
                "label": op.label,
                "source": op.source,
                "tainted": int(tainted),
                "mark": mark,
                "event_id": run.event_id,
                "created_at": run.now,
            },
        )
        self._new_ref(run, op.ref, "link", link_id)
        run.tainted = run.tainted or tainted
        run.touched.update((fhome, thome))
        resolved = {
            "op": "link",
            "id": link_id,
            "kind": kind.key,
            "from": _endpoint_dict(ft, fid, fslot),
            "to": _endpoint_dict(tt, tid, tslot),
            "tainted": tainted,
        }
        if op.label is not None:
            resolved["label"] = op.label
        if op.source:
            resolved["source"] = op.source
        if derived:
            resolved["derived_from"] = derived
        if mark:
            resolved["mark"] = mark
        run.resolved.append(resolved)

    def _home(self, kind: str, ident: int) -> int | None:
        if kind == "node":
            return ident
        row = self._one("SELECT node_id FROM records WHERE id = ?", (ident,))
        return row["node_id"] if row else None

    def _op_unlink(self, run: _Run, op: O.Unlink):
        link_id = self._ref(run, op.link, "link")
        row = self._one(
            "SELECT * FROM links WHERE id = ? AND space_id = ?", (link_id, run.space_id)
        )
        if row is None:
            raise _Refuse("space.mismatch", f"link {link_id} is not in this space")
        fhome = self._home(row["from_type"], row["from_id"])
        self._may_write(run, fhome)
        self._x("DELETE FROM links WHERE id = ?", (link_id,))
        run.touched.update(
            h for h in (fhome, self._home(row["to_type"], row["to_id"])) if h is not None
        )
        run.resolved.append({"op": "unlink", "link": link_id})

    def _op_place(self, run: _Run, op: O.Place):
        canvas = self._node(run, op.canvas)
        if op.section_id is not None:
            return self._place_object(run, op, canvas)
        if op.view is not None:
            raise _Refuse("placement.view", "only a canvas object (in a section) takes a view")
        if op.target.type == "cell":
            raise _Refuse("placement.target", "only nodes, records and widgets can be placed")
        if op.target.type == "widget":
            if op.target.slot is not None:
                raise _Refuse("link.endpoint", "only a cell endpoint takes a slot")
            widget = self._widget(run, op.target.id)
            tt, tid = "widget", widget["id"]
            if widget["node_id"] != canvas["id"]:
                raise _Refuse("placement.canvas", f"widget {tid} sits on its node's canvas")
        else:
            tt, tid, _, _ = self._endpoint(run, op.target)
        if tt == "node":
            target = self._node(run, tid)
            if target["parent_id"] != canvas["id"]:
                raise _Refuse("placement.canvas", f"node {tid} sits on its parent's canvas")
        elif tt == "record":
            record = self._record(run, tid)
            if record["node_id"] != canvas["id"]:
                raise _Refuse("placement.canvas", f"record {tid} sits on its home node's canvas")
        self._may_write(run, canvas["id"])
        existing = self._one(
            """SELECT id FROM placements WHERE canvas_id = ? AND target_type = ? AND target_id = ?
               AND section_id IS NULL""",
            (canvas["id"], tt, tid),
        )
        geometry = {"x": op.x, "y": op.y, "w": op.w, "h": op.h, "layer": op.layer}
        if existing:
            placement_id = existing["id"]
            self._x(
                """UPDATE placements SET x = ?, y = ?, w = ?, h = ?, layer = ?, section = ?,
                                         event_id = ? WHERE id = ?""",
                (*geometry.values(), op.section, run.event_id, placement_id),
            )
        else:
            placement_id = self._insert(
                run,
                "placements",
                {
                    "space_id": run.space_id,
                    "canvas_id": canvas["id"],
                    "target_type": tt,
                    "target_id": tid,
                    **geometry,
                    "section": op.section,
                    "event_id": run.event_id,
                },
            )
        self._new_ref(run, op.ref, "placement", placement_id)
        run.touched.add(canvas["id"])
        resolved = {
            "op": "place",
            "id": placement_id,
            "canvas": canvas["id"],
            "target": _endpoint_dict(tt, tid, ""),
            **geometry,
        }
        if op.section is not None:
            resolved["section"] = op.section
        run.resolved.append(resolved)

    def _section(self, run: _Run, x):
        section_id = self._ref(run, x, "section")
        row = self._one(
            "SELECT * FROM sections WHERE id = ? AND space_id = ?", (section_id, run.space_id)
        )
        if row is None:
            raise _Refuse("space.mismatch", f"section {section_id} is not in this space")
        return row

    def _block_for(self, run: _Run, tt: str, tid: int, view: str | None) -> str | None:
        """The block that draws a canvas object, checked against the mods'
        registry: it fits the target, and the target has the block's
        required fields."""
        if tt == "node":
            kind, shape = self._node(run, tid)["kind"], None
        else:
            row = self._one(
                """SELECT s.mod || '.' || s.name AS k FROM records r
                   JOIN shapes s ON s.id = r.shape_id WHERE r.id = ?""",
                (tid,),
            )
            kind, shape = None, row["k"]
        if view is None and shape is not None:
            view = self.default_views.get(shape)
        if not self.blocks:
            return view
        if view is None:
            raise _Refuse("block.unknown", "name the block that draws this object")
        block = self.blocks.get(view)
        if block is None:
            raise _Refuse("block.unknown", f"no block {view!r}: it is not possible yet")
        fits = shape in block["shapes"] if shape else kind in block["node_kinds"]
        if not fits:
            what = f"a {shape} record" if shape else f"a {kind} node"
            raise _Refuse("block.target", f"block {view!r} doesn't draw {what}")
        if shape and block["required"]:
            have = {
                r["slot"]
                for r in self._all(
                    """SELECT slot FROM cells
                       WHERE record_id = ? AND value IS NOT NULL AND value != 'null'""",
                    (tid,),
                )
            }
            missing = [f for f in block["required"] if f not in have]
            if missing:
                raise _Refuse(
                    "block.fields", f"block {view!r} needs {', '.join(missing)} on record {tid}"
                )
        return view

    def _place_object(self, run: _Run, op: O.Place, canvas):
        """A canvas object: any node or record of the space, in a section of
        this canvas, drawn by a block. Objects keep their order; the app lays
        them out. A section holds at most 12 objects (split it)."""
        section = self._section(run, op.section_id)
        if section["canvas_id"] != canvas["id"]:
            raise _Refuse("placement.canvas", f"section {section['id']} is on another canvas")
        if op.target.type not in ("node", "record"):
            raise _Refuse("placement.target", "a canvas object is a node or a record")
        tt, tid, _, _ = self._endpoint(run, op.target)
        self._may_write(run, canvas["id"])
        existing = self._one(
            """SELECT id FROM placements WHERE canvas_id = ? AND target_type = ? AND target_id = ?
               AND section_id = ?""",
            (canvas["id"], tt, tid, section["id"]),
        )
        if existing:
            raise _Refuse("placement.twice", f"{tt} {tid} is already in section {section['id']}")
        count = self._one(
            "SELECT COUNT(*) AS n FROM placements WHERE section_id = ?", (section["id"],)
        )["n"]
        if count >= O.SECTION_MAX_OBJECTS:
            raise _Refuse(
                "section.full",
                f"section {section['id']} holds {O.SECTION_MAX_OBJECTS} objects; make another "
                "and split by the natural key (area, label, kind)",
            )
        view = self._block_for(run, tt, tid, op.view)
        if view == "map" and (tt != "node" or tid != canvas["id"]):
            # Run 1 placed a MAP per area: each drew an empty "0 areas of X".
            raise _Refuse(
                "map.target",
                "a MAP object draws the layer it sits on (its own canvas node); for a "
                "child, place its node card (place_node_card)",
            )
        block = self.blocks.get(view or "")
        if block and block["footer"] and op.made_by is None:
            raise _Refuse("block.footer", f"a {view} object says which widget made it (made_by)")
        if op.made_by is not None and not_a_maker(op.made_by):
            raise _Refuse(
                "made_by.format",
                f"made_by '{op.made_by}' is a source, not a maker: say which widget made the "
                "object and from what, e.g. 'Explainer · signer.py' or 'Issues widget · open'",
            )
        placement_id = self._insert(
            run,
            "placements",
            {
                "space_id": run.space_id,
                "canvas_id": canvas["id"],
                "target_type": tt,
                "target_id": tid,
                "x": 0,
                "y": 0,
                "w": 0,
                "h": 0,
                "layer": 0,
                "section_id": section["id"],
                "view": view,
                "made_by": op.made_by,
                "actor": run.actor,
                "event_id": run.event_id,
            },
        )
        self._new_ref(run, op.ref, "placement", placement_id)
        run.touched.add(canvas["id"])
        resolved = {
            "op": "place",
            "id": placement_id,
            "canvas": canvas["id"],
            "target": _endpoint_dict(tt, tid, ""),
            "section_id": section["id"],
        }
        if view is not None:
            resolved["view"] = view
        if op.made_by is not None:
            resolved["made_by"] = op.made_by
        run.resolved.append(resolved)

    def _op_place_node_card(self, run: _Run, op: O.PlaceNodeCard):
        canvas = self._node(run, op.canvas)
        node = self._node(run, op.node)
        if node["parent_id"] != canvas["id"]:
            raise _Refuse("placement.canvas", f"node {node['id']} sits on its parent's canvas")
        if node["kind"].endswith(".file"):
            raise _Refuse("node_card.file", "a file is an object in a section, not a node card")
        self._may_write(run, canvas["id"])
        touches: list[int] = []
        for x in op.touches:
            sec = self._section(run, x)
            if sec["canvas_id"] != canvas["id"]:
                raise _Refuse("placement.canvas", f"section {sec['id']} is on another canvas")
            if sec["id"] not in touches:
                touches.append(sec["id"])
        self._x(
            """INSERT INTO node_cards (space_id, canvas_id, node_id, touches, event_id)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (canvas_id, node_id)
               DO UPDATE SET touches = excluded.touches, event_id = excluded.event_id""",
            (run.space_id, canvas["id"], node["id"], json.dumps(touches), run.event_id),
        )
        run.touched.add(canvas["id"])
        run.resolved.append(
            {
                "op": "place_node_card",
                "canvas": canvas["id"],
                "node": node["id"],
                "touches": touches,
            }
        )

    def _op_create_section(self, run: _Run, op: O.CreateSection):
        canvas = self._node(run, op.canvas)
        self._may_write(run, canvas["id"])
        widget_id = None
        if op.widget is not None:
            widget_id = self._widget(run, op.widget)["id"]
        if op.temporary and widget_id is None:
            raise _Refuse("section.temporary", "a temporary section belongs to a widget")
        after_id = None
        if op.after is not None:
            after = self._section(run, op.after)
            if after["canvas_id"] != canvas["id"]:
                raise _Refuse("placement.canvas", f"section {after['id']} is on another canvas")
            after_id = after["id"]
        section_id = self._insert(
            run,
            "sections",
            {
                "space_id": run.space_id,
                "canvas_id": canvas["id"],
                "title": op.title,
                "sub": op.sub,
                "width": op.width,
                "columns": op.columns,
                "after_id": after_id,
                "temporary": int(op.temporary),
                "widget_id": widget_id,
                "created_event": run.event_id,
                "event_id": run.event_id,
            },
        )
        self._new_ref(run, op.ref, "section", section_id)
        run.touched.add(canvas["id"])
        resolved = {
            "op": "create_section",
            "id": section_id,
            "canvas": canvas["id"],
            "title": op.title,
            "width": op.width,
            "columns": op.columns,
            "temporary": op.temporary,
        }
        for k, v in (("sub", op.sub), ("after", after_id), ("widget", widget_id)):
            if v is not None:
                resolved[k] = v
        run.resolved.append(resolved)

    def _op_move_section(self, run: _Run, op: O.MoveSection):
        """The person's moves and sizes; the agent never moves or sizes."""
        section = self._section(run, op.section)
        if is_agent(run.actor):
            raise _Refuse("section.person_only", "only the person moves or sizes sections")
        self._may_write(run, section["canvas_id"])
        resolved: dict = {"op": "move_section", "section": section["id"]}
        if op.x is not None:
            self._x("UPDATE sections SET x = ?, y = ? WHERE id = ?", (op.x, op.y, section["id"]))
            resolved |= {"x": op.x, "y": op.y}
        if op.w is not None:
            self._x("UPDATE sections SET w = ?, h = ? WHERE id = ?", (op.w, op.h, section["id"]))
            resolved |= {"w": op.w, "h": op.h}
        if op.grow:
            self._x("UPDATE sections SET w = NULL, h = NULL WHERE id = ?", (section["id"],))
            resolved["grow"] = True
        if op.keep:
            self._x("UPDATE sections SET temporary = 0 WHERE id = ?", (section["id"],))
            resolved["keep"] = True
        self._x("UPDATE sections SET event_id = ? WHERE id = ?", (run.event_id, section["id"]))
        run.touched.add(section["canvas_id"])
        run.resolved.append(resolved)

    def _op_delete_section(self, run: _Run, op: O.DeleteSection):
        section = self._section(run, op.section)
        if is_agent(run.actor) and not section["temporary"]:
            raise _Refuse("section.person_only", "only the person removes a section")
        self._may_write(run, section["canvas_id"])
        placements = [
            r["id"]
            for r in self._all(
                "SELECT id FROM placements WHERE section_id = ? ORDER BY id", (section["id"],)
            )
        ]
        self._delete_ids("placements", placements)
        self._x("DELETE FROM sections WHERE id = ?", (section["id"],))
        run.touched.add(section["canvas_id"])
        run.resolved.append(
            {
                "op": "delete_section",
                "section": section["id"],
                "removed": {"placements": placements},
            }
        )

    def _op_unplace(self, run: _Run, op: O.Unplace):
        placement_id = self._ref(run, op.placement, "placement")
        row = self._one(
            "SELECT * FROM placements WHERE id = ? AND space_id = ?", (placement_id, run.space_id)
        )
        if row is None:
            raise _Refuse("space.mismatch", f"placement {placement_id} is not in this space")
        self._may_write(run, row["canvas_id"])
        self._x("DELETE FROM placements WHERE id = ?", (placement_id,))
        run.touched.add(row["canvas_id"])
        run.resolved.append({"op": "unplace", "placement": placement_id})

    def _widget(self, run: _Run, x):
        widget_id = self._ref(run, x, "widget")
        row = self._one(
            "SELECT * FROM widgets WHERE id = ? AND space_id = ?", (widget_id, run.space_id)
        )
        if row is None:
            raise _Refuse("space.mismatch", f"widget {widget_id} is not in this space")
        return row

    def _binding(self, run: _Run, binding: O.Binding) -> dict:
        """A binding with refs resolved and every id checked against this space."""
        if binding.records is not None:
            return {"records": [self._record(run, r)["id"] for r in binding.records]}
        q = binding.query
        out = q.model_dump(mode="json", exclude_none=True, by_alias=True)
        out["node"] = self._node(run, q.node)["id"]
        if q.shape and self.shape_by_key(q.shape) is None:
            raise _Refuse("shape.unknown", f"no shape {q.shape}")
        if q.link_kind and q.link_kind not in self._link_kinds:
            raise _Refuse("link.kind_unknown", f"no link kind {q.link_kind}")
        if q.linked_to is not None:
            t, i, slot, _ = self._endpoint(run, q.linked_to)
            out["linked_to"] = _endpoint_dict(t, i, slot)
        return {"query": out}

    def _op_create_widget(self, run: _Run, op: O.CreateWidget):
        node = self._node(run, op.node)
        self._may_write(run, node["id"])
        binding = self._binding(run, op.binding)
        if op.layer_kind is not None:
            self._kind(op.layer_kind)
        resource = None
        if op.resource is not None:
            rt, rid, _, _ = self._endpoint(run, op.resource)
            resource = _endpoint_dict(rt, rid, "")
        overlay = None
        if op.overlay is not None:
            if op.overlay.link_kind not in self._link_kinds:
                raise _Refuse("link.kind_unknown", f"no link kind {op.overlay.link_kind}")
            overlay = op.overlay.model_dump(exclude_none=True)
        asked_in = self._record(run, op.asked_in)["id"] if op.asked_in is not None else None
        widget_id = self._insert(
            run,
            "widgets",
            {
                "space_id": run.space_id,
                "node_id": node["id"],
                "view": op.view,
                "title": op.title,
                "binding": _j(binding),
                "config": _j(_config(op.config)),
                "scope": op.scope,
                "layer_kind": op.layer_kind,
                "resource_type": resource["type"] if resource else None,
                "resource_id": resource["id"] if resource else None,
                "icon": op.icon,
                "badge": op.badge,
                "overlay": _j(overlay) if overlay else None,
                "asked_in": asked_in,
                "created_event": run.event_id,
                "event_id": run.event_id,
            },
        )
        self._new_ref(run, op.ref, "widget", widget_id)
        run.touched.add(node["id"])
        resolved: dict[str, Any] = {
            "op": "create_widget",
            "id": widget_id,
            "node": node["id"],
            "view": op.view,
            "title": op.title,
            "binding": binding,
            "config": _config(op.config),
            "scope": op.scope,
            "icon": op.icon,
        }
        for key, value in (
            ("layer_kind", op.layer_kind),
            ("resource", resource),
            ("badge", op.badge),
            ("overlay", overlay),
            ("asked_in", asked_in),
        ):
            if value is not None:
                resolved[key] = value
        run.resolved.append(resolved)

    def _op_update_widget(self, run: _Run, op: O.UpdateWidget):
        widget = self._widget(run, op.widget)
        self._may_write(run, widget["node_id"])
        resolved: dict[str, Any] = {"op": "update_widget", "widget": widget["id"]}
        title = widget["title"] if op.title is None else op.title
        binding = json.loads(widget["binding"])
        config = json.loads(widget["config"])
        if op.title is not None:
            resolved["title"] = op.title
        if op.config is not None:
            config = _config(op.config)
            resolved["config"] = config
        if op.binding is not None:
            binding = self._binding(run, op.binding)
            resolved["binding"] = binding
        self._x(
            "UPDATE widgets SET title = ?, binding = ?, config = ?, event_id = ? WHERE id = ?",
            (title, _j(binding), _j(config), run.event_id, widget["id"]),
        )
        run.touched.add(widget["node_id"])
        run.resolved.append(resolved)

    def _op_delete_widget(self, run: _Run, op: O.DeleteWidget):
        widget = self._widget(run, op.widget)
        self._may_write(run, widget["node_id"])
        placements = [
            r["id"]
            for r in self._all(
                "SELECT id FROM placements WHERE target_type = 'widget' AND target_id = ?",
                (widget["id"],),
            )
        ]
        sections = self._all(
            "SELECT id, canvas_id FROM sections WHERE widget_id = ? ORDER BY id", (widget["id"],)
        )
        section_ids = [r["id"] for r in sections]
        if section_ids:
            holes = ",".join("?" * len(section_ids))
            placements += [
                r["id"]
                for r in self._all(
                    f"SELECT id FROM placements WHERE section_id IN ({holes}) ORDER BY id",  # noqa: S608
                    tuple(section_ids),
                )
            ]
        self._delete_ids("placements", placements)
        self._delete_ids("sections", section_ids)
        self._x("DELETE FROM widgets WHERE id = ?", (widget["id"],))
        run.touched.add(widget["node_id"])
        run.touched.update(r["canvas_id"] for r in sections)
        run.resolved.append(
            {
                "op": "delete_widget",
                "widget": widget["id"],
                "removed": {"placements": placements, "sections": section_ids},
            }
        )

    # ---------- replay ----------

    def replay(self, events: list[dict]):
        """Rebuild state from applied events (refused ones are skipped), keeping
        their ids. Used to prove the event log is complete."""
        for ev in events:
            if ev["status"] != "applied":
                continue
            with self.atomic():
                self._x(
                    """INSERT INTO events (id, space_id, time, actor, on_behalf_of, cause_id,
                                           status, tainted, operations)
                       VALUES (?, ?, ?, ?, ?, ?, 'applied', ?, ?)""",
                    (
                        ev["id"],
                        ev["space_id"],
                        ev["time"],
                        ev["actor"],
                        ev["on_behalf_of"],
                        ev["cause_id"],
                        int(ev["tainted"]),
                        _j(ev["operations"]),
                    ),
                )
                run = _Run(ev["actor"], ev["on_behalf_of"], ev["id"], ev["time"], ev["space_id"])
                for resolved in ev["operations"]:
                    model = (
                        self.extra_ops[resolved["op"]][0]
                        if resolved["op"] in self.extra_ops
                        else _OP_MODELS[resolved["op"]]
                    )
                    op = model.model_validate(
                        {k: v for k, v in resolved.items() if k not in _RESOLVED_EXTRA}
                    )
                    run.forced_id = resolved.get("id")
                    self._do(run, op)
                for node_id in sorted(run.touched):
                    self._x(
                        "INSERT INTO event_nodes (event_id, node_id) VALUES (?, ?)",
                        (ev["id"], node_id),
                    )

    def dump(self) -> dict:
        """Current state, for comparing a store with its replay."""
        tables = {
            "nodes": "id",
            "grants": "id",
            "records": "id",
            "cells": "record_id, slot",
            "links": "id",
            "placements": "id",
            "sections": "id",
            "node_cards": "id",
            "widgets": "id",
            "event_nodes": "event_id, node_id",
            **self.extra_tables,
        }
        return {
            t: [dict(r) for r in self._all(f"SELECT * FROM {t} ORDER BY {order}")]  # noqa: S608
            for t, order in tables.items()
        }

    # ---------- reads (every one checks `can(actor, 'view', ...)`) ----------

    def _visible_node(self, actor: str, node_id: int):
        row = self._one("SELECT * FROM nodes WHERE id = ?", (node_id,))
        if row is None or not self.can(actor, "view", node_id):
            raise NotFound("node")
        return row

    def space_of(self, kind: str, ident: int, actor: str) -> int:
        """The space a node/record/link/placement/event belongs to, if visible."""
        table = {
            "node": "nodes",
            "record": "records",
            "link": "links",
            "placement": "placements",
            "section": "sections",
            "widget": "widgets",
            "event": "events",
        }[kind]
        row = self._one(f"SELECT space_id FROM {table} WHERE id = ?", (ident,))  # noqa: S608
        if row is None or not row["space_id"] or not self.can(actor, "view", row["space_id"]):
            raise NotFound(kind)
        return row["space_id"]

    def spaces(self, actor: str) -> list[dict]:
        rows = self._all(
            """SELECT n.* FROM nodes n
               WHERE n.parent_id IS NULL
                 AND EXISTS (SELECT 1 FROM grants g WHERE g.actor = ? AND g.node_id = n.id)
               ORDER BY n.id""",
            (actor,),
        )
        return [_node(r) for r in rows]

    def space(self, actor: str, space_id: int) -> dict:
        root = self._visible_node(actor, space_id)
        if root["parent_id"] is not None:
            raise NotFound("space")
        brief_shape = self.shape_by_key("core.brief")
        brief = self._one(
            "SELECT id FROM records WHERE node_id = ? AND shape_id = ? ORDER BY id LIMIT 1",
            (space_id, brief_shape.id),
        )
        counts = {
            t: self._one(f"SELECT COUNT(*) AS n FROM {t} WHERE space_id = ?", (space_id,))["n"]  # noqa: S608
            for t in ("nodes", "records", "links")
        }
        counts["events"] = self._one(
            "SELECT COUNT(*) AS n FROM events WHERE space_id = ? AND status = 'applied'",
            (space_id,),
        )["n"]
        return {
            "space": _node(root),
            "brief": self._record_view(brief["id"]) if brief else None,
            "counts": counts,
        }

    def node(self, actor: str, node_id: int) -> dict:
        row = self._visible_node(actor, node_id)
        path = [
            _node(self._one("SELECT * FROM nodes WHERE id = ?", (i,)))
            for i in reversed(self._ancestors(node_id))
        ]
        children = self._all("SELECT * FROM nodes WHERE parent_id = ? ORDER BY id", (node_id,))
        placements = self._all(
            "SELECT * FROM placements WHERE canvas_id = ? ORDER BY layer, id", (node_id,)
        )
        widgets = self._all("SELECT * FROM widgets WHERE node_id = ? ORDER BY id", (node_id,))
        return {
            "node": _node(row),
            "path": [{"id": p["id"], "title": p["title"]} for p in path],
            "children": [_node(c) for c in children],
            "placements": [_placement(p) for p in placements],
            "widgets": [_widget(w) for w in widgets],
            "record_count": self._one(
                "SELECT COUNT(*) AS n FROM records WHERE node_id = ?", (node_id,)
            )["n"],
        }

    def tree(self, actor: str, node_id: int, depth: int = TREE_DEPTH_MAX) -> dict:
        row = self._visible_node(actor, node_id)
        depth = max(0, min(depth, TREE_DEPTH_MAX))

        def build(r, left):
            out = _node(r)
            kids = self._all("SELECT * FROM nodes WHERE parent_id = ? ORDER BY id", (r["id"],))
            out["children"] = [build(k, left - 1) for k in kids] if left > 0 else []
            out["child_count"] = len(kids)
            return out

        return build(row, depth)

    def records(self, actor: str, node_id: int, shape: str | None = None) -> list[dict]:
        self._visible_node(actor, node_id)
        rows = self._all("SELECT * FROM records WHERE node_id = ? ORDER BY id", (node_id,))
        out = [self._record_view(r["id"]) for r in rows]
        if shape:
            out = [r for r in out if r["shape"] == shape or r["shape_ref"] == shape]
        return out

    def record(self, actor: str, record_id: int) -> dict:
        row = self._one("SELECT node_id FROM records WHERE id = ?", (record_id,))
        if row is None:
            raise NotFound("record")
        self._visible_node(actor, row["node_id"])
        return self._record_view(record_id)

    def _record_view(self, record_id: int) -> dict:
        r = self._one("SELECT * FROM records WHERE id = ?", (record_id,))
        shape = self.shape_by_id(r["shape_id"])
        cells = self._all("SELECT * FROM cells WHERE record_id = ?", (record_id,))
        by_slot = {c["slot"]: c for c in cells}
        links = self._all(
            """SELECT * FROM links
               WHERE (from_type IN ('record', 'cell') AND from_id = ?)
                  OR (to_type IN ('record', 'cell') AND to_id = ?)
               ORDER BY id""",
            (record_id, record_id),
        )
        return {
            "id": r["id"],
            "space_id": r["space_id"],
            "node_id": r["node_id"],
            "shape": shape.key,
            "shape_ref": f"{shape.key}@{shape.version}",
            "created_event": r["created_event"],
            "cells": [_cell(by_slot[s.name]) for s in shape.slots if s.name in by_slot],
            "links": [_link(link) for link in links],
        }

    def link(self, actor: str, link_id: int) -> dict:
        self.space_of("link", link_id, actor)
        return _link(self._one("SELECT * FROM links WHERE id = ?", (link_id,)))

    def event_by_id(self, event_id: int) -> dict:
        return _event(self._one("SELECT * FROM events WHERE id = ?", (event_id,)))

    def event(self, actor: str, event_id: int) -> dict:
        self.space_of("event", event_id, actor)
        return self.event_by_id(event_id)

    def events(
        self,
        actor: str,
        *,
        space_id: int | None = None,
        node_id: int | None = None,
        descendants: bool = False,
        before: int | None = None,
        limit: int = 50,
        include_refused: bool = False,
    ) -> dict:
        """Newest first, paged by `before` (an event id). "What changed" lists
        skip refused events unless asked for them (the event inspector)."""
        limit = max(1, min(limit, PAGE_MAX))
        where, args = [], []
        if node_id is not None:
            self._visible_node(actor, node_id)
            ids = self._subtree(node_id) if descendants else [node_id]
            holes = ",".join("?" * len(ids))
            where.append(f"e.id IN (SELECT event_id FROM event_nodes WHERE node_id IN ({holes}))")  # noqa: S608
            args.extend(ids)
            include_refused = False  # refused events touch nothing
        else:
            root = self._visible_node(actor, space_id)
            if root["parent_id"] is not None:
                raise NotFound("space")
            where.append("e.space_id = ?")
            args.append(space_id)
        if not include_refused:
            where.append("e.status = 'applied'")
        if before is not None:
            where.append("e.id < ?")
            args.append(before)
        rows = self._all(
            f"SELECT e.* FROM events e WHERE {' AND '.join(where)} ORDER BY e.id DESC LIMIT ?",  # noqa: S608
            (*args, limit + 1),
        )
        page = [_event(r) for r in rows[:limit]]
        more = len(rows) > limit
        return {"events": page, "next_before": page[-1]["id"] if more and page else None}

    def all_events(self) -> list[dict]:
        return [_event(r) for r in self._all("SELECT * FROM events ORDER BY id")]


# ---------- row -> dict ----------


def _endpoint_dict(kind: str, ident: int, slot: str) -> dict:
    out: dict[str, Any] = {"type": kind, "id": ident}
    if slot:
        out["slot"] = slot
    return out


def _node(r) -> dict:
    return {
        "id": r["id"],
        "space_id": r["space_id"],
        "parent_id": r["parent_id"],
        "title": r["title"],
        "kind": r["kind"],
        "explored": r["explored"],
        "created_event": r["created_event"],
        "created_at": r["created_at"],
    }


def _cell(c) -> dict:
    return {
        "slot": c["slot"],
        "kind": c["kind"],
        "value": json.loads(c["value"]),
        "source": c["source"],
        "tainted": bool(c["tainted"]),
        "mark": c["mark"],
        "event_id": c["event_id"],
        "updated_at": c["updated_at"],
    }


def _link(r) -> dict:
    return {
        "id": r["id"],
        "space_id": r["space_id"],
        "kind": r["kind"],
        "from": _endpoint_dict(r["from_type"], r["from_id"], r["from_slot"]),
        "to": _endpoint_dict(r["to_type"], r["to_id"], r["to_slot"]),
        "label": r["label"],
        "source": r["source"],
        "tainted": bool(r["tainted"]),
        "mark": r["mark"],
        "event_id": r["event_id"],
    }


def _placement(r) -> dict:
    return {
        "id": r["id"],
        "canvas_id": r["canvas_id"],
        "target": _endpoint_dict(r["target_type"], r["target_id"], ""),
        "x": r["x"],
        "y": r["y"],
        "w": r["w"],
        "h": r["h"],
        "layer": r["layer"],
        "section": r["section"],
        "section_id": r["section_id"],
        "view": r["view"],
        "event_id": r["event_id"],
    }


def _section(r) -> dict:
    return {
        "id": r["id"],
        "canvas_id": r["canvas_id"],
        "title": r["title"],
        "sub": r["sub"],
        "width": r["width"],
        "columns": r["columns"],
        "after": r["after_id"],
        "x": r["x"],
        "y": r["y"],
        "w": r["w"],
        "h": r["h"],
        "temporary": bool(r["temporary"]),
        "widget_id": r["widget_id"],
        "event_id": r["event_id"],
    }


def _widget(r) -> dict:
    return {
        "id": r["id"],
        "node_id": r["node_id"],
        "view": r["view"],
        "title": r["title"],
        "binding": json.loads(r["binding"]),
        "config": json.loads(r["config"]),
        "scope": r["scope"],
        "layer_kind": r["layer_kind"],
        "resource": _endpoint_dict(r["resource_type"], r["resource_id"], "")
        if r["resource_type"]
        else None,
        "icon": r["icon"],
        "badge": r["badge"],
        "overlay": json.loads(r["overlay"]) if r["overlay"] else None,
        "asked_in": r["asked_in"],
        "created_event": r["created_event"],
        "event_id": r["event_id"],
    }


def _config(config: O.WidgetConfig | None) -> dict:
    return config.model_dump(exclude_none=True) if config else {}


def _event(r) -> dict:
    return {
        "id": r["id"],
        "space_id": r["space_id"],
        "time": r["time"],
        "actor": r["actor"],
        "on_behalf_of": r["on_behalf_of"],
        "cause_id": r["cause_id"],
        "status": r["status"],
        "tainted": bool(r["tainted"]),
        "operations": json.loads(r["operations"]),
        "refusal": json.loads(r["refusal"]) if r["refusal"] else None,
    }
