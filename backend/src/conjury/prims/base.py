"""The core of the primitives layer: its tables, how its operations join the
kernel's write path, sources (block 12), grant levels (block 8 extended) and
pending proposals.

Everything a primitive changes is a kernel operation registered with
`Store.register_op`, so it lands in the same event log, with the same actor
(the source), and replays the same way. Three things are kept outside the
event log on purpose, each said where it lives: secret values (write-only),
a run's output stream (too chatty; the run record itself is evented) and the
code index (rebuilt from disk at any time).
"""

import contextlib
import hashlib
import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..kernel import Refused, Store
from ..kernel.store import NotFound, Refusal, _Run

SCHEMA = """
CREATE TABLE IF NOT EXISTS prim_grants (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    source TEXT NOT NULL,
    ability TEXT NOT NULL,
    scope TEXT NOT NULL,
    level TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    UNIQUE (space_id, source, ability, scope)
);
CREATE TABLE IF NOT EXISTS prim_proposals (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    actor TEXT NOT NULL,
    summary TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    outcome TEXT,
    decided_by TEXT,
    decided_at INTEGER,
    created_at INTEGER NOT NULL,
    event_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_workspaces (
    space_id INTEGER PRIMARY KEY,
    root TEXT NOT NULL,
    autosave INTEGER NOT NULL,
    autosave_ms INTEGER NOT NULL,
    event_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_envs (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    vars TEXT NOT NULL,
    commands TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    UNIQUE (space_id, name)
);
CREATE TABLE IF NOT EXISTS prim_secret_names (
    env_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    PRIMARY KEY (env_id, name)
);
-- Write-only values, outside the event log; never returned by any read.
CREATE TABLE IF NOT EXISTS prim_secret_values (
    env_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (env_id, name)
);
CREATE TABLE IF NOT EXISTS prim_services (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    event_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_service_tokens (
    service_id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS prim_runs (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    inputs TEXT NOT NULL,
    actor TEXT NOT NULL,
    on_behalf_of TEXT,
    environment TEXT,
    status TEXT NOT NULL,
    result TEXT,
    error TEXT,
    undoes INTEGER,
    created_at INTEGER NOT NULL,
    started_at INTEGER,
    ended_at INTEGER,
    event_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_run_output (
    run_id INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    at INTEGER NOT NULL,
    stream TEXT NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS prim_focus (
    space_id INTEGER PRIMARY KEY,
    anchor TEXT NOT NULL,
    actor TEXT NOT NULL,
    event_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_viewers (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    viewer TEXT NOT NULL,
    subject TEXT NOT NULL,
    size TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    w REAL NOT NULL,
    h REAL NOT NULL,
    widget INTEGER,
    event_id INTEGER NOT NULL
);
-- A viewer's own state (scroll, selection, folds): not evented.
CREATE TABLE IF NOT EXISTS prim_viewer_state (
    placement_id INTEGER PRIMARY KEY,
    state TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_layers (
    placement_id INTEGER NOT NULL,
    layer TEXT NOT NULL,
    items TEXT NOT NULL,
    actor TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    PRIMARY KEY (placement_id, layer)
);
CREATE TABLE IF NOT EXISTS prim_views (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    spec TEXT NOT NULL,
    actor TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE (space_id, name, version)
);
CREATE TABLE IF NOT EXISTS prim_widgets (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    spec TEXT NOT NULL,
    status TEXT NOT NULL,
    actor TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE (space_id, name, version)
);
CREATE TABLE IF NOT EXISTS prim_rule_state (
    widget_id INTEGER NOT NULL,
    rule INTEGER NOT NULL,
    last_at INTEGER NOT NULL,
    PRIMARY KEY (widget_id, rule)
);
CREATE TABLE IF NOT EXISTS prim_buffers (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    text TEXT NOT NULL,
    disk_hash TEXT NOT NULL,
    dirty INTEGER NOT NULL,
    version INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE (space_id, path)
);
CREATE TABLE IF NOT EXISTS prim_buffer_changes (
    id INTEGER PRIMARY KEY,
    buffer_id INTEGER NOT NULL,
    event_id INTEGER NOT NULL,
    actor TEXT NOT NULL,
    start INTEGER NOT NULL,
    old TEXT NOT NULL,
    new TEXT NOT NULL,
    at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_edits (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    anchor TEXT,
    old TEXT NOT NULL,
    new TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    actor TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    decided_by TEXT,
    event_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS prim_understanding (
    id INTEGER PRIMARY KEY,
    space_id INTEGER NOT NULL,
    subject TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    kind TEXT NOT NULL,
    body TEXT NOT NULL,
    pinned INTEGER NOT NULL,
    actor TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS prim_understanding_key
    ON prim_understanding (space_id, content_hash, kind);
-- The in-app chat's agent connection per space (its token is set per run).
CREATE TABLE IF NOT EXISTS prim_chat (
    space_id INTEGER PRIMARY KEY,
    connection_id INTEGER NOT NULL
);
-- The code index: rebuilt from disk, never evented.
CREATE TABLE IF NOT EXISTS prim_files (
    space_id INTEGER NOT NULL,
    path TEXT NOT NULL,
    hash TEXT NOT NULL,
    lang TEXT NOT NULL,
    size INTEGER NOT NULL,
    PRIMARY KEY (space_id, path)
);
CREATE TABLE IF NOT EXISTS prim_anchors (
    space_id INTEGER NOT NULL,
    id TEXT NOT NULL,
    path TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    hash TEXT NOT NULL,
    calls TEXT NOT NULL,
    PRIMARY KEY (space_id, id)
);
"""

# Evented tables, for Store.dump() (replay proofs).
EVENTED = {
    "prim_grants": "id",
    "prim_proposals": "id",
    "prim_workspaces": "space_id",
    "prim_envs": "id",
    "prim_secret_names": "env_id, name",
    "prim_services": "id",
    "prim_runs": "id",
    "prim_focus": "space_id",
    "prim_viewers": "id",
    "prim_layers": "placement_id, layer",
    "prim_views": "id",
    "prim_widgets": "id",
    "prim_buffer_changes": "id",
    "prim_edits": "id",
    "prim_understanding": "id",
}

LEVELS = ("allowed", "confirm", "denied")
Level = Literal["allowed", "confirm", "denied"]
SYSTEM = "system:conjury"
RULES_ACTOR = "system:rules"


class PrimError(Exception):
    """A refusal from the primitives layer outside an operation (a read, a
    precondition). `code` is stable; `message` is for the person or agent."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class OpModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


def j(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def unj(text: str | None) -> Any:
    return None if text is None else json.loads(text)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:20]


def actor_kind(actor: str | None) -> str:
    return (actor or "").split(":", 1)[0]


@dataclass(frozen=True)
class Source:
    """Block 12: who did something. Every event and run names one: the
    event's actor. The server stamps it; no caller may set it."""

    actor: str
    kind: str  # user | agent | service | system
    label: str
    tainted: bool  # whether what it writes is outside data

    def public(self) -> dict:
        return {"actor": self.actor, "kind": self.kind, "label": self.label}


# ---------- grant levels ----------

ABILITY_RE = re.compile(
    r"^(apply|keep_edit|install_widget|write_view|run:[a-z][a-z0-9_]{0,40}|run:\*|\*)$"
)
SOURCE_RE = re.compile(r"^(\*|user:\*|agent:\*|service:\*|(user|agent|service):[0-9]{1,12})$")
SCOPE_RE = re.compile(r"^(\*|node:[0-9]{1,12}|path:[^\s]{1,250})$")


class SetGrantLevel(OpModel):
    op: Literal["set_grant_level"]
    source: str = Field(pattern=SOURCE_RE.pattern)
    ability: str = Field(pattern=ABILITY_RE.pattern)
    scope: str = Field(default="*", pattern=SCOPE_RE.pattern)
    # None removes the rule (back to the default).
    level: Level | None


class Propose(OpModel):
    op: Literal["propose"]
    kind: Literal["ops", "run"]
    summary: str = Field(min_length=1, max_length=300)
    payload: dict


class DecideProposal(OpModel):
    op: Literal["decide_proposal"]
    proposal: int
    status: Literal["accepted", "declined", "failed", "withdrawn"]
    reason: str | None = Field(default=None, max_length=300)
    outcome: dict | None = None


class AddService(OpModel):
    op: Literal["add_service"]
    label: str = Field(min_length=1, max_length=60)


class Core:
    """Shared state of the primitives layer. Feature modules hang off it."""

    def __init__(self, store: Store, settings):
        self.store = store
        self.settings = settings
        self.lock = threading.RLock()
        store.ensure_schema(SCHEMA)
        store.extra_tables.update(EVENTED)
        # kind -> fn(core, proposal_row) -> outcome dict (raises on failure)
        self.proposal_handlers: dict[str, Callable] = {}
        # ability default hooks: prefix -> fn(space_id, actor, ability) -> Level | None
        self.default_hooks: list[Callable[[int, str, str], str | None]] = []
        # Called after every event the layer writes: fn(event)
        self.listeners: list[Callable[[dict], None]] = []
        # Connection labels for agent sources: fn(conn_id) -> str | None
        self.agent_label: Callable[[int], str | None] = lambda _id: None
        self.op("set_grant_level", SetGrantLevel)(self._op_set_grant_level)
        self.op("propose", Propose)(self._op_propose)
        self.op("decide_proposal", DecideProposal)(self._op_decide_proposal)
        self.op("add_service", AddService)(self._op_add_service)

    # ---------- operations ----------

    def op(self, name: str, model: type[BaseModel]):
        def register(handler):
            if name not in self.store.extra_ops:
                self.store.register_op(name, model, handler)
            return handler

        return register

    def apply(
        self,
        actor: str,
        space_id: int,
        operations: list[BaseModel],
        on_behalf_of: str | None = None,
        cause: int | None = None,
    ) -> dict:
        """The one write path (kernel Store.apply), plus system actors: Conjury
        itself and its rules write with an `on_behalf_of` user, whose grants
        are what is checked."""
        if actor_kind(actor) == "system":
            if not on_behalf_of:
                raise PrimError("source.system", "a system write names the person it is for")
            self.ensure_member(actor, space_id, on_behalf_of)
        event = self.store.apply(actor, space_id, operations, cause, on_behalf_of)
        for fn in list(self.listeners):
            with contextlib.suppress(Exception):  # a listener never breaks a write
                fn(event)
        return event

    def ensure_member(self, actor: str, space_id: int, owner: str):
        """Give a system actor its edit grant in a space, once, as `owner`."""
        if self.store._one(
            "SELECT 1 FROM grants WHERE actor = ? AND space_id = ? LIMIT 1", (actor, space_id)
        ):
            return
        from ..kernel.store import Grant

        self.store.apply(
            owner, space_id, [Grant(op="grant", actor=actor, ability="edit", node=space_id)]
        )

    def owner(self, space_id: int) -> str:
        """The person who owns a space (the first owner grant)."""
        row = self.store._one(
            "SELECT actor FROM grants WHERE node_id = ? AND ability = 'own' "
            "AND actor LIKE 'user:%' ORDER BY id LIMIT 1",
            (space_id,),
        )
        if row is None:
            raise PrimError("space.owner", "this space has no owner")
        return row["actor"]

    def refuse(self, code: str, message: str):
        raise Refusal(code, message)

    def may_write(self, run: _Run):
        """Edit rights on the space for the actor and whoever it acts for."""
        self.store._may_write(run, run.space_id)
        run.touched.add(run.space_id)

    def user_only(self, run: _Run, what: str):
        if actor_kind(run.actor) != "user":
            raise Refusal("grant.user_only", f"only the person can {what}")
        if not self.store.can(run.actor, "own", run.space_id):
            raise Refusal("grant.denied", f"{run.actor} does not own this space")

    def done(self, run: _Run, op: BaseModel, ident: int | None = None, **extra):
        resolved = op.model_dump(exclude_none=True)
        if ident is not None:
            resolved["id"] = ident
        resolved.update(extra)
        run.resolved.append(resolved)

    # ---------- sources ----------

    def source(self, actor: str) -> Source:
        kind = actor_kind(actor)
        ident = actor.split(":", 1)[1] if ":" in actor else ""
        if kind == "user":
            return Source(actor, "user", "you", False)
        if kind == "agent":
            label = None
            if ident.isdigit():
                label = self.agent_label(int(ident))
            return Source(actor, "agent", label or "agent", True)
        if kind == "service":
            row = self.store._one(
                "SELECT label FROM prim_services WHERE id = ?",
                (int(ident) if ident.isdigit() else -1,),
            )
            return Source(actor, "service", row["label"] if row else "service", True)
        return Source(actor, "system", "Conjury", False)

    def _op_add_service(self, run: _Run, op: AddService):
        self.user_only(run, "add an outside service")
        ident = self.store._insert(
            run,
            "prim_services",
            {"space_id": run.space_id, "label": op.label, "event_id": run.event_id},
        )
        self.done(run, op, ident)

    # ---------- grant levels ----------

    def _op_set_grant_level(self, run: _Run, op: SetGrantLevel):
        self.user_only(run, "change what agents and services may do")
        self.store._x(
            "DELETE FROM prim_grants WHERE space_id = ? AND source = ? AND ability = ? "
            "AND scope = ?",
            (run.space_id, op.source, op.ability, op.scope),
        )
        if op.level is not None:
            ident = self.store._insert(
                run,
                "prim_grants",
                {
                    "space_id": run.space_id,
                    "source": op.source,
                    "ability": op.ability,
                    "scope": op.scope,
                    "level": op.level,
                    "event_id": run.event_id,
                },
            )
            self.done(run, op, ident)
        else:
            self.done(run, op)

    def grant_rules(self, space_id: int) -> list[dict]:
        return [
            dict(r)
            for r in self.store._all(
                "SELECT id, source, ability, scope, level FROM prim_grants WHERE space_id = ? "
                "ORDER BY id",
                (space_id,),
            )
        ]

    def level(self, space_id: int, actor: str, ability: str, scope: str = "*") -> Level:
        """How `actor` may use `ability` on `scope`: allowed, confirm (becomes a
        pending proposal) or denied. The most specific matching rule wins;
        without one, the defaults below apply."""
        kind = actor_kind(actor)
        best: tuple[int, str] | None = None
        for rule in self.grant_rules(space_id):
            s = _source_score(rule["source"], actor, kind)
            a = _ability_score(rule["ability"], ability)
            c = _scope_score(rule["scope"], scope)
            if s < 0 or a < 0 or c < 0:
                continue
            score = s * 10_000 + a * 1000 + c
            if best is None or score >= best[0]:
                best = (score, rule["level"])
        if best is not None:
            return best[1]  # type: ignore[return-value]
        return self.default_level(space_id, actor, ability)

    def default_level(self, space_id: int, actor: str, ability: str) -> Level:
        kind = actor_kind(actor)
        if kind in ("user", "system"):
            return "allowed"
        for hook in self.default_hooks:
            got = hook(space_id, actor, ability)
            if got is not None:
                return got  # type: ignore[return-value]
        if kind == "service":
            return "denied"
        # Agents: operations are allowed (the kernel's own rules still apply:
        # no deletes, a source on every value); keeping code edits and
        # installing widgets wait for the person.
        if ability in ("apply", "write_view"):
            return "allowed"
        return "confirm"

    # ---------- proposals ----------

    def _op_propose(self, run: _Run, op: Propose):
        self.may_write(run)
        ident = self.store._insert(
            run,
            "prim_proposals",
            {
                "space_id": run.space_id,
                "kind": op.kind,
                "actor": run.actor,
                "summary": op.summary,
                "payload": j(op.payload),
                "status": "pending",
                "created_at": run.now,
                "event_id": run.event_id,
            },
        )
        self.done(run, op, ident)

    def _op_decide_proposal(self, run: _Run, op: DecideProposal):
        row = self.store._one(
            "SELECT * FROM prim_proposals WHERE id = ? AND space_id = ?",
            (op.proposal, run.space_id),
        )
        if row is None:
            raise Refusal("proposal.unknown", f"no proposal {op.proposal} in this space")
        if row["status"] != "pending":
            raise Refusal("proposal.decided", f"proposal {op.proposal} is already {row['status']}")
        if op.status == "withdrawn":
            if run.actor != row["actor"]:
                raise Refusal("proposal.not_yours", "only its proposer can withdraw a proposal")
        else:
            self.user_only(run, "decide a proposal")
        self.store._x(
            """UPDATE prim_proposals SET status = ?, reason = ?, outcome = ?, decided_by = ?,
                                         decided_at = ? WHERE id = ?""",
            (
                op.status,
                op.reason,
                j(op.outcome) if op.outcome is not None else None,
                run.actor,
                run.now,
                op.proposal,
            ),
        )
        run.touched.add(run.space_id)
        self.done(run, op)

    def propose(
        self, actor: str, space_id: int, kind: str, summary: str, payload: dict, **kw
    ) -> dict:
        event = self.apply(
            actor,
            space_id,
            [Propose(op="propose", kind=kind, summary=summary[:300], payload=payload)],
            **kw,
        )
        ident = event["operations"][0]["id"]
        return {"status": "pending", "proposal": ident, "event_id": event["id"]}

    def proposal(self, space_id: int, ident: int) -> dict:
        row = self.store._one(
            "SELECT * FROM prim_proposals WHERE id = ? AND space_id = ?", (ident, space_id)
        )
        if row is None:
            raise NotFound("proposal")
        return _proposal(row, self)

    def proposals(self, space_id: int, status: str | None = "pending") -> list[dict]:
        sql = "SELECT * FROM prim_proposals WHERE space_id = ?"
        args: list = [space_id]
        if status:
            sql += " AND status = ?"
            args.append(status)
        return [_proposal(r, self) for r in self.store._all(sql + " ORDER BY id", tuple(args))]

    def decide(self, user: str, space_id: int, ident: int, accept: bool, reason=None) -> dict:
        """The person accepts or declines a pending proposal. Accepting runs it
        as its proposer, on the person's behalf."""
        row = self.store._one(
            "SELECT * FROM prim_proposals WHERE id = ? AND space_id = ?", (ident, space_id)
        )
        if row is None:
            raise NotFound("proposal")
        if not accept:
            self.apply(
                user,
                space_id,
                [
                    DecideProposal(
                        op="decide_proposal", proposal=ident, status="declined", reason=reason
                    )
                ],
            )
            return self.proposal(space_id, ident)
        if row["status"] != "pending":
            raise PrimError("proposal.decided", f"proposal {ident} is already {row['status']}")
        if not self.store.can(user, "own", space_id):
            raise NotFound("space")
        handler = self.proposal_handlers[row["kind"]]
        try:
            outcome = handler(dict(row), user)
            status = "accepted"
            why = reason
        except (Refused, PrimError) as e:
            outcome = None
            status = "failed"
            why = (e.event["refusal"]["message"] if isinstance(e, Refused) else e.message)[:300]
        self.apply(
            user,
            space_id,
            [
                DecideProposal(
                    op="decide_proposal",
                    proposal=ident,
                    status=status,
                    reason=why,
                    outcome=outcome,
                )
            ],
        )
        return self.proposal(space_id, ident)


def _proposal(row, core: Core) -> dict:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "summary": row["summary"],
        "payload": unj(row["payload"]),
        "status": row["status"],
        "source": core.source(row["actor"]).public(),
        "reason": row["reason"],
        "outcome": unj(row["outcome"]),
        "created_at": row["created_at"],
        "decided_by": row["decided_by"],
    }


def _source_score(rule: str, actor: str, kind: str) -> int:
    if rule == actor:
        return 2
    if rule == f"{kind}:*":
        return 1
    if rule == "*":
        return 0
    return -1


def _ability_score(rule: str, ability: str) -> int:
    if rule == ability:
        return 2
    if rule == "run:*" and ability.startswith("run:"):
        return 1
    if rule == "*":
        return 0
    return -1


def _scope_score(rule: str, scope: str) -> int:
    if rule == "*":
        return 0
    if rule == scope:
        return 999
    if rule.startswith("path:") and scope.startswith("path:"):
        prefix = rule[5:].rstrip("/")
        path = scope[5:]
        if path == prefix or path.startswith(prefix + "/"):
            return min(998, len(prefix) + 1)
    return -1
