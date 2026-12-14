"""Agent connections: how an MCP client becomes an actor in one space.

The person creates a connection for a space; Conjury returns a token once
and keeps only its sha256. The agent sends it as a Bearer header (HTTP) or
in CONJURY_AGENT_TOKEN (stdio). Every event the agent causes has the actor
`agent:<connection id>` and `on_behalf_of` the person who connected it.

Connections are access state, not space content, so they are not events;
the grant they come with is (a `grant` event by the person, and a `revoke`
event when the connection is removed).
"""

import hashlib
import secrets
from dataclasses import dataclass

from ..config import Settings
from ..kernel import Store
from ..kernel.store import Grant, NotFound, Revoke

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_connections (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    space_id    INTEGER NOT NULL,
    token_hash  TEXT NOT NULL UNIQUE,
    label       TEXT NOT NULL,
    created_by  TEXT NOT NULL,
    created_at  INTEGER NOT NULL,
    last_seen   INTEGER,
    revoked_at  INTEGER,
    cursor      INTEGER NOT NULL DEFAULT 0,
    calls       INTEGER NOT NULL DEFAULT 0,
    writes      INTEGER NOT NULL DEFAULT 0,
    outlines    INTEGER NOT NULL DEFAULT 0,
    messages    INTEGER NOT NULL DEFAULT 0,
    gaps        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS agent_connections_space ON agent_connections (space_id);
"""

# Columns added after G2, for databases made before them.
LATER_COLUMNS = {
    # A task session: the task it works on (its writes are limited to it).
    "task_id": "INTEGER",
    # When it last did something other than wait (the idle clock).
    "active_at": "INTEGER",
    # It stopped waiting after the idle time; any call resumes it.
    "paused_at": "INTEGER",
}

COUNTERS = ("calls", "writes", "outlines", "messages", "gaps")


class Unauthorised(Exception):
    """No such token, or the connection was removed."""


class LimitReached(Exception):
    def __init__(self, what: str):
        super().__init__(f"{what} limit reached; create a new connection")
        self.what = what


@dataclass(frozen=True)
class Connection:
    id: int
    space_id: int
    label: str
    created_by: str
    task: int | None = None

    @property
    def actor(self) -> str:
        return f"agent:{self.id}"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _row(r) -> Connection:
    return Connection(r["id"], r["space_id"], r["label"], r["created_by"], r["task_id"])


class Connections:
    def __init__(self, store: Store, settings: Settings):
        self.store = store
        self.settings = settings
        store.ensure_schema(SCHEMA)
        have = {r["name"] for r in store._all("PRAGMA table_info(agent_connections)")}
        for name, kind in LATER_COLUMNS.items():
            if name not in have:
                store.ensure_schema(f"ALTER TABLE agent_connections ADD COLUMN {name} {kind}")

    # ---------- the person's side ----------

    def create(
        self, user: str, space_id: int, label: str = "Claude Code", task: int | None = None
    ) -> tuple[dict, str]:
        """A new connection and its token (returned once, never stored)."""
        root = self.store._one(
            "SELECT id FROM nodes WHERE id = ? AND parent_id IS NULL", (space_id,)
        )
        if root is None or not self.store.can(user, "own", space_id):
            raise NotFound("space")
        token = "cj_" + secrets.token_urlsafe(32)
        now = self.store._clock()
        last = self.store._one("SELECT MAX(id) AS m FROM events")["m"] or 0
        with self.store.atomic():
            cur = self.store._x(
                """INSERT INTO agent_connections (space_id, token_hash, label, created_by,
                                                  created_at, cursor, task_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (space_id, _hash(token), label, user, now, last, task),
            )
            conn_id = cur.lastrowid
        try:
            self.store.apply(
                user,
                space_id,
                [Grant(op="grant", actor=f"agent:{conn_id}", ability="edit", node=space_id)],
            )
        except Exception:
            with self.store.atomic():
                self.store._x("DELETE FROM agent_connections WHERE id = ?", (conn_id,))
            raise
        return self.describe(conn_id), token

    def remove(self, user: str, conn_id: int) -> dict:
        row = self.store._one("SELECT * FROM agent_connections WHERE id = ?", (conn_id,))
        if row is None or not self.store.can(user, "own", row["space_id"]):
            raise NotFound("connection")
        if row["revoked_at"] is None:
            self.store.apply(
                user,
                row["space_id"],
                [Revoke(op="revoke", actor=f"agent:{conn_id}", node=row["space_id"])],
            )
            with self.store.atomic():
                self.store._x(
                    "UPDATE agent_connections SET revoked_at = ? WHERE id = ?",
                    (self.store._clock(), conn_id),
                )
        return self.describe(conn_id)

    def describe(self, conn_id: int) -> dict:
        r = self.store._one("SELECT * FROM agent_connections WHERE id = ?", (conn_id,))
        return {
            "id": r["id"],
            "space_id": r["space_id"],
            "actor": f"agent:{r['id']}",
            "label": r["label"],
            "created_at": r["created_at"],
            "last_seen": r["last_seen"],
            "revoked": r["revoked_at"] is not None,
            "connected": self._live(r),
            "paused": self._paused(r),
            "task": r["task_id"],
            "counts": {k: r[k] for k in COUNTERS},
        }

    def list(self, user: str, space_id: int) -> list[dict]:
        if not self.store.can(user, "view", space_id):
            raise NotFound("space")
        rows = self.store._all(
            "SELECT id FROM agent_connections WHERE space_id = ? ORDER BY id", (space_id,)
        )
        return [self.describe(r["id"]) for r in rows]

    def _live(self, r) -> bool:
        if r["revoked_at"] is not None or r["last_seen"] is None or self._paused(r):
            return False
        return self.store._clock() - r["last_seen"] <= self.settings.agent_presence_s * 1000

    @staticmethod
    def _paused(r) -> bool:
        return r["revoked_at"] is None and r["paused_at"] is not None

    def presence(self, space_id: int) -> dict:
        rows = self.store._all(
            "SELECT * FROM agent_connections WHERE space_id = ? AND revoked_at IS NULL "
            "ORDER BY last_seen DESC",
            (space_id,),
        )
        rows = [r for r in rows if r["task_id"] is None] + [r for r in rows if r["task_id"]]
        live = [r for r in rows if self._live(r)]
        if not live:
            # The mapping session stopped waiting after the idle time.
            seen = [r["last_seen"] for r in rows if r["last_seen"] is not None]
            last = {"last_seen": max(seen)} if seen else {}
            if rows and self._paused(rows[0]):
                return {
                    "connected": False,
                    "paused": True,
                    "connection": rows[0]["id"],
                    "resume": "/mcp__conjury__map",
                    **last,
                }
            return {"connected": False, **last}
        r = live[0]
        return {
            "connected": True,
            "connection": r["id"],
            "label": r["label"],
            "last_seen": r["last_seen"],
            "task": r["task_id"],
            "sessions": [
                {"connection": x["id"], "label": x["label"], "task": x["task_id"]} for x in live
            ],
        }

    # ---------- the agent's side ----------

    def authenticate(self, token: str | None) -> Connection:
        if not token or len(token) > 200:
            raise Unauthorised()
        r = self.store._one("SELECT * FROM agent_connections WHERE token_hash = ?", (_hash(token),))
        if r is None or r["revoked_at"] is not None:
            raise Unauthorised()
        return _row(r)

    def touch(self, conn: Connection, active: bool = False):
        """Seen now; `active`: it did something besides waiting (resets the
        idle clock). Any call ends a pause."""
        now = self.store._clock()
        with self.store.atomic():
            self.store._x(
                "UPDATE agent_connections SET last_seen = ?, paused_at = NULL, "
                "active_at = CASE WHEN ? OR active_at IS NULL THEN ? ELSE active_at END "
                "WHERE id = ?",
                (now, active, now, conn.id),
            )

    def idle_ms(self, conn: Connection) -> int:
        r = self.store._one("SELECT active_at FROM agent_connections WHERE id = ?", (conn.id,))
        return self.store._clock() - (r["active_at"] or self.store._clock())

    def pause(self, conn: Connection):
        with self.store.atomic():
            self.store._x(
                "UPDATE agent_connections SET paused_at = ? WHERE id = ?",
                (self.store._clock(), conn.id),
            )

    def spend(self, conn: Connection, what: str, amount: int = 1):
        """Count a call or a write against the connection's session limits."""
        limit = getattr(self.settings, f"agent_max_{what}")
        with self.store.atomic():
            r = self.store._one(
                f"SELECT {what} AS n FROM agent_connections WHERE id = ?",  # noqa: S608
                (conn.id,),
            )
            if r["n"] + amount > limit:
                raise LimitReached(what)
            self.store._x(
                f"UPDATE agent_connections SET {what} = {what} + ? WHERE id = ?",  # noqa: S608
                (amount, conn.id),
            )

    def cursor(self, conn: Connection) -> int:
        return self.store._one("SELECT cursor FROM agent_connections WHERE id = ?", (conn.id,))[
            "cursor"
        ]

    def set_cursor(self, conn: Connection, cursor: int):
        with self.store.atomic():
            self.store._x(
                "UPDATE agent_connections SET cursor = MAX(cursor, ?) WHERE id = ?",
                (cursor, conn.id),
            )
