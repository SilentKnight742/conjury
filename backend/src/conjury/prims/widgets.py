"""Widgets: data bundles, not blocks.

A widget says, as data: its name and scope, the one-line row it shows in
the panel, its full view, which viewers it places and where, its rules, the
record shapes it needs and the grants it asks for. It is versioned. An agent
can only save one as a proposal; the person installs it, and installing is
when the grants it asks for are given. The built-in widgets (Tests, Deploy,
Explain) use the same format.

A rule is `{on, if?, do}`: on `manual`, `report:<kind>`, `run_end:<action>`
or `timer:<seconds>`; `if` is an expression; `do` runs one action, as
Conjury's rules on behalf of the person who installed the widget. A rule
never runs an action with no undo by itself: that becomes a proposal.
"""

import contextlib
import threading
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from ..kernel.store import Refusal, _Run
from .base import RULES_ACTOR, Core, OpModel, PrimError, SetGrantLevel, actor_kind, j, unj
from .code import check_anchor
from .expr import ExprError, check, evaluate, truthy

NAME = r"^[a-z][a-z0-9_]{0,40}$"
TIMER_MIN_S = 30
# A rule fired by reports runs at most this often.
RULE_COOLDOWN_MS = 30_000


class Row(BaseModel):
    label: str = Field(max_length=40)
    value: str | None = Field(default=None, max_length=300)  # an expression
    tone: str | None = Field(default=None, max_length=300)  # an expression


class PlacedViewer(BaseModel):
    viewer: str = Field(pattern=NAME)
    subject: dict
    size: Literal["compact", "full"] = "compact"
    x: float = 0
    y: float = 0


class RuleDo(BaseModel):
    run: str = Field(pattern=NAME)
    inputs: dict = Field(default_factory=dict)
    environment: str | None = Field(default=None, pattern=NAME)


class Rule(BaseModel):
    on: str = Field(
        pattern=r"^(manual|report:[a-z_]{1,30}|run_end:[a-z][a-z0-9_]{0,40}|timer:[0-9]{2,6})$"
    )
    if_: str | None = Field(default=None, alias="if", max_length=300)
    do: RuleDo


class AskedGrant(BaseModel):
    ability: str = Field(max_length=60)
    level: Literal["allowed", "confirm", "denied"]
    source: str = "agent:*"
    scope: str = "*"


class ShapeDef(BaseModel):
    name: str = Field(pattern=NAME)
    slots: list[dict] = Field(min_length=1, max_length=30)


class WidgetSpec(BaseModel):
    name: str = Field(pattern=NAME)
    title: str = Field(min_length=1, max_length=60)
    scope: dict = Field(default_factory=lambda: {"type": "space"})
    row: Row
    full: PlacedViewer | None = None
    viewers: list[PlacedViewer] = Field(default_factory=list, max_length=10)
    rules: list[Rule] = Field(default_factory=list, max_length=20)
    shapes: list[ShapeDef] = Field(default_factory=list, max_length=10)
    grants: list[AskedGrant] = Field(default_factory=list, max_length=20)


class SaveWidget(OpModel):
    op: Literal["save_widget"]
    # Set by the store (in the resolved event), ignored when submitted.
    version: int | None = None
    spec: dict


class InstallWidget(OpModel):
    op: Literal["install_widget"]
    widget: int
    status: Literal["installed", "rejected", "removed"] = "installed"


BUILTINS: dict[str, dict] = {
    "tests": {
        "name": "tests",
        "title": "Tests",
        "row": {
            "label": "Tests",
            "value": 'coalesce(last.status, "not run") if last.status != "done" else '
            '"all passing" if last.result.passed else "failing"',
            "tone": '"good" if last.result.passed else '
            '("bad" if last.status in ["done", "failed"] else "neutral")',
        },
        "full": {"viewer": "test_runner", "subject": {"type": "space"}, "size": "full"},
        "viewers": [{"viewer": "test_runner", "subject": {"type": "space"}, "x": 0, "y": 0}],
        "rules": [
            {"on": "manual", "do": {"run": "run_tests"}},
            {"on": "report:edit_made", "do": {"run": "run_tests"}},
        ],
        "grants": [{"ability": "run:run_tests", "level": "allowed"}],
    },
    "deploy": {
        "name": "deploy",
        "title": "Deploy",
        "row": {
            "label": "Deploy",
            "value": 'coalesce(last.status, "never deployed")',
            "tone": '"good" if last.status == "done" else '
            '("bad" if last.status == "failed" else "neutral")',
        },
        "full": {"viewer": "log", "subject": {"type": "space"}, "size": "full"},
        "rules": [{"on": "manual", "do": {"run": "deploy", "environment": "production"}}],
        "grants": [{"ability": "run:deploy", "level": "confirm"}],
    },
    "explain": {
        "name": "explain",
        "title": "Explain",
        "row": {
            "label": "Explain",
            "value": '"up to date" if stale == 0 else text(stale) + " stale"',
            "tone": '"good" if stale == 0 else "attention"',
        },
        "full": {"viewer": "diagram", "subject": {"type": "space"}, "size": "full"},
        "rules": [{"on": "report:selected", "do": {"run": "explain"}}],
        "grants": [{"ability": "run:explain", "level": "allowed"}],
    },
}
# The value of the action for a widget's row: which action's last run it shows.
ROW_ACTION = {"tests": "run_tests", "deploy": "deploy", "explain": "explain"}


def check_spec(spec: Any) -> WidgetSpec:
    try:
        parsed = WidgetSpec.model_validate(spec)
    except ValidationError as e:
        first = e.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise PrimError("widget.spec", f"{where}: {first['msg']}"[:300]) from None
    try:
        for expr in (parsed.row.value, parsed.row.tone, *(r.if_ for r in parsed.rules)):
            if expr:
                check(expr)
    except ExprError as e:
        raise PrimError("widget.expr", str(e)) from None
    check_anchor(parsed.scope)
    for v in [*parsed.viewers, *([parsed.full] if parsed.full else [])]:
        check_anchor(v.subject)
    for r in parsed.rules:
        if r.on.startswith("timer:") and int(r.on[6:]) < TIMER_MIN_S:
            raise PrimError("widget.rule", f"a timer rule runs at most every {TIMER_MIN_S} s")
    if len(j(spec)) > 32_000:
        raise PrimError("widget.size", "a widget is at most 32 KB")
    return parsed


class Widgets:
    def __init__(self, core: Core, actions, viewers, knowledge):
        self.core = core
        self.store = core.store
        self.actions = actions
        self.viewers = viewers
        self.knowledge = knowledge
        self._timer: threading.Thread | None = None
        self._stop = threading.Event()
        core.op("save_widget", SaveWidget)(self._op_save)
        core.op("install_widget", InstallWidget)(self._op_install)
        actions.on_end.append(self._on_run_end)
        viewers.on_report.append(self._on_report)

    # ---------- operations ----------

    def _op_save(self, run: _Run, op: SaveWidget):
        self.core.may_write(run)
        try:
            spec = check_spec(op.spec)
        except PrimError as e:
            raise Refusal(e.code, e.message) from None
        row = self.store._one(
            "SELECT MAX(version) AS v FROM prim_widgets WHERE space_id = ? AND name = ?",
            (run.space_id, spec.name),
        )
        version = (row["v"] or 0) + 1
        ident = self.store._insert(
            run,
            "prim_widgets",
            {
                "space_id": run.space_id,
                "name": spec.name,
                "version": version,
                "spec": j(op.spec),
                "status": "proposed",
                "actor": run.actor,
                "created_at": run.now,
            },
        )
        self.core.done(run, op, ident, version=version)

    def _op_install(self, run: _Run, op: InstallWidget):
        self.core.user_only(run, "install or remove a widget")
        row = self.store._one(
            "SELECT * FROM prim_widgets WHERE id = ? AND space_id = ?", (op.widget, run.space_id)
        )
        if row is None:
            raise Refusal("widget.unknown", f"no widget {op.widget}")
        if op.status == "installed":
            if row["status"] != "proposed":
                raise Refusal("widget.status", f"widget {op.widget} is {row['status']}")
            self.store._x(
                "UPDATE prim_widgets SET status = 'replaced' WHERE space_id = ? AND name = ? "
                "AND status = 'installed'",
                (run.space_id, row["name"]),
            )
        elif op.status == "rejected" and row["status"] != "proposed":
            raise Refusal("widget.status", f"widget {op.widget} is {row['status']}")
        elif op.status == "removed" and row["status"] != "installed":
            raise Refusal("widget.status", f"widget {op.widget} is not installed")
        self.store._x("UPDATE prim_widgets SET status = ? WHERE id = ?", (op.status, row["id"]))
        run.touched.add(run.space_id)
        self.core.done(run, op)

    # ---------- the person's and agents' side ----------

    def save(self, actor: str, space_id: int, spec: dict, **kw) -> dict:
        check_spec(spec)
        event = self.core.apply(actor, space_id, [SaveWidget(op="save_widget", spec=spec)], **kw)
        o = event["operations"][0]
        return {
            "status": "proposed",
            "widget": o["id"],
            "version": o["version"],
            "event_id": event["id"],
        }

    def install(self, user: str, space_id: int, widget_id: int) -> dict:
        """Install a proposed widget: register its shapes, give the grants it
        asks for, place its viewers, all as the person."""
        row = self.store._one(
            "SELECT * FROM prim_widgets WHERE id = ? AND space_id = ?", (widget_id, space_id)
        )
        if row is None:
            raise PrimError("widget.unknown", f"no widget {widget_id}")
        spec = check_spec(unj(row["spec"]))
        for shape in spec.shapes:
            self.store.register_shape("widget", f"{spec.name}_{shape.name}", shape.slots)
        ops: list = [InstallWidget(op="install_widget", widget=widget_id)]
        for g in spec.grants:
            ops.append(
                SetGrantLevel(
                    op="set_grant_level",
                    source=g.source,
                    ability=g.ability,
                    scope=g.scope,
                    level=g.level,
                )
            )
        self.core.apply(user, space_id, ops)
        old = self.store._all(
            "SELECT id FROM prim_viewers WHERE space_id = ? AND widget IN "
            "(SELECT id FROM prim_widgets WHERE space_id = ? AND name = ? AND id != ?)",
            (space_id, space_id, spec.name, widget_id),
        )
        from .viewers import RemoveViewer

        if old:
            self.core.apply(
                user, space_id, [RemoveViewer(op="remove_viewer", placement=r["id"]) for r in old]
            )
        for v in spec.viewers:
            self.viewers.place(
                user, space_id, v.viewer, v.subject, v.size, v.x, v.y, widget=widget_id
            )
        if spec.rules:
            self.core.ensure_member(RULES_ACTOR, space_id, user)
        return self.widget(space_id, widget_id)

    def install_builtin(self, user: str, space_id: int, name: str) -> dict:
        if name not in BUILTINS:
            raise PrimError("widget.unknown", f"no built-in widget {name}")
        saved = self.save(user, space_id, BUILTINS[name])
        return self.install(user, space_id, saved["widget"])

    def decide(self, user: str, space_id: int, widget_id: int, install: bool) -> dict:
        if install:
            return self.install(user, space_id, widget_id)
        self.core.apply(
            user,
            space_id,
            [InstallWidget(op="install_widget", widget=widget_id, status="rejected")],
        )
        return self.widget(space_id, widget_id)

    def remove(self, user: str, space_id: int, widget_id: int) -> dict:
        from .viewers import RemoveViewer

        placed = self.store._all("SELECT id FROM prim_viewers WHERE widget = ?", (widget_id,))
        ops: list = [InstallWidget(op="install_widget", widget=widget_id, status="removed")]
        ops += [RemoveViewer(op="remove_viewer", placement=r["id"]) for r in placed]
        self.core.apply(user, space_id, ops)
        return self.widget(space_id, widget_id)

    def widget(self, space_id: int, widget_id: int) -> dict:
        row = self.store._one(
            "SELECT * FROM prim_widgets WHERE id = ? AND space_id = ?", (widget_id, space_id)
        )
        if row is None:
            raise PrimError("widget.unknown", f"no widget {widget_id}")
        return {
            "id": row["id"],
            "name": row["name"],
            "version": row["version"],
            "status": row["status"],
            "spec": unj(row["spec"]),
            "source": self.core.source(row["actor"]).public(),
        }

    def widgets(self, space_id: int, status: str | None = None) -> list[dict]:
        sql = "SELECT id FROM prim_widgets WHERE space_id = ?"
        args: list = [space_id]
        if status:
            sql += " AND status = ?"
            args.append(status)
        return [
            self.widget(space_id, r["id"])
            for r in self.store._all(sql + " ORDER BY id", tuple(args))
        ]

    def installed(self, space_id: int) -> list[dict]:
        return self.widgets(space_id, "installed")

    # ---------- the panel ----------

    def rows(self, space_id: int) -> list[dict]:
        """Each installed widget as one line with its state."""
        stale = len(self.knowledge.stale(space_id))
        pending = len(self.core.proposals(space_id))
        out = []
        for w in self.installed(space_id):
            spec = w["spec"]
            action = ROW_ACTION.get(w["name"]) or next(
                (r["do"]["run"] for r in spec.get("rules", [])), None
            )
            last = self.actions.runs(space_id, action=action, limit=1) if action else []
            ctx = {
                "last": last[0] if last else {"status": None, "result": {}},
                "stale": stale,
                "pending": pending,
            }
            row = spec["row"]
            value = _safe(row.get("value"), ctx)
            tone = _safe(row.get("tone"), ctx)
            out.append(
                {
                    "widget": w["id"],
                    "name": w["name"],
                    "label": row["label"],
                    "value": value if isinstance(value, (str, int, float)) else None,
                    "tone": tone
                    if tone in ("neutral", "good", "bad", "attention", "agent")
                    else "neutral",
                    "run": last[0]["id"] if last else None,
                }
            )
        return out

    # ---------- rules ----------

    def _installer(self, space_id: int, widget_id: int) -> str:
        ev = self.store._all(
            "SELECT actor, operations FROM events WHERE space_id = ? AND status = 'applied' "
            "AND operations LIKE '%install_widget%' ORDER BY id DESC",
            (space_id,),
        )
        for e in ev:
            for o in unj(e["operations"]):
                if o.get("op") == "install_widget" and o.get("widget") == widget_id:
                    return e["actor"]
        return self.actions._space_owner(space_id)

    def _fire(self, space_id: int, widget: dict, index: int, rule: dict, ctx: dict, cooldown=0):
        cond = rule.get("if")
        if cond and not truthy(cond, ctx):
            return None
        now = self.store._clock()
        if cooldown:
            st = self.store._one(
                "SELECT last_at FROM prim_rule_state WHERE widget_id = ? AND rule = ?",
                (widget["id"], index),
            )
            if st and now - st["last_at"] < cooldown:
                return None
        with self.store.atomic():
            self.store._x(
                """INSERT INTO prim_rule_state (widget_id, rule, last_at) VALUES (?, ?, ?)
                   ON CONFLICT (widget_id, rule) DO UPDATE SET last_at = excluded.last_at""",
                (widget["id"], index, now),
            )
        do = rule["do"]
        inputs = dict(do.get("inputs") or {})
        action = self.actions.get(space_id, do["run"], do.get("environment"))
        if "anchor" in action.inputs and "anchor" not in inputs and ctx.get("anchor"):
            inputs["anchor"] = ctx["anchor"]
        try:
            return self.actions.call(
                RULES_ACTOR,
                space_id,
                do["run"],
                inputs,
                environment=do.get("environment"),
                on_behalf_of=self._installer(space_id, widget["id"]),
            )
        except PrimError:
            return None

    def fire(
        self, user: str, space_id: int, widget_id: int, index: int = 0, confirmed: bool = False
    ) -> dict:
        """The person presses a widget's button: its manual rule runs."""
        w = self.widget(space_id, widget_id)
        if w["status"] != "installed":
            raise PrimError("widget.status", "the widget is not installed")
        rules = w["spec"].get("rules", [])
        if not (0 <= index < len(rules)) or rules[index]["on"] != "manual":
            raise PrimError("widget.rule", "that is not a manual rule of this widget")
        do = rules[index]["do"]
        return self.actions.call(
            user,
            space_id,
            do["run"],
            do.get("inputs") or {},
            environment=do.get("environment"),
            confirmed=confirmed,
        )

    def _on_report(self, space_id: int, actor: str, kind: str, payload: dict):
        for w in self.installed(space_id):
            for i, rule in enumerate(w["spec"].get("rules", [])):
                if rule["on"] == f"report:{kind}":
                    self._fire(space_id, w, i, rule, payload, cooldown=RULE_COOLDOWN_MS)

    def _on_run_end(self, run: dict):
        if actor_kind(run["source"]["actor"]) == "system" and run["source"]["actor"] == RULES_ACTOR:
            chained = True
        else:
            chained = False
        row = self.store._one("SELECT space_id FROM prim_runs WHERE id = ?", (run["id"],))
        for w in self.installed(row["space_id"]):
            for i, rule in enumerate(w["spec"].get("rules", [])):
                if rule["on"] == f"run_end:{run['action']}" and not (
                    chained and rule["do"]["run"] == run["action"]
                ):
                    self._fire(row["space_id"], w, i, rule, {"run": run}, cooldown=RULE_COOLDOWN_MS)

    def tick(self, now_ms: int | None = None):
        """Timer rules (polling an outside service is a timer rule)."""
        now = now_ms if now_ms is not None else self.store._clock()
        spaces = self.store._all(
            "SELECT DISTINCT space_id FROM prim_widgets WHERE status = 'installed'"
        )
        for s in spaces:
            for w in self.installed(s["space_id"]):
                for i, rule in enumerate(w["spec"].get("rules", [])):
                    if not rule["on"].startswith("timer:"):
                        continue
                    every = int(rule["on"][6:]) * 1000
                    st = self.store._one(
                        "SELECT last_at FROM prim_rule_state WHERE widget_id = ? AND rule = ?",
                        (w["id"], i),
                    )
                    if st is None or now - st["last_at"] >= every:
                        self._fire(s["space_id"], w, i, rule, {"now": now})

    def start_timer(self, every_s: float = 10):
        if self._timer is not None:
            return

        def loop():
            while not self._stop.wait(every_s):
                with contextlib.suppress(Exception):  # the timer keeps going
                    self.tick()

        self._timer = threading.Thread(target=loop, daemon=True, name="conjury-rules")
        self._timer.start()

    def stop_timer(self):
        self._stop.set()


def _safe(expr: str | None, ctx: dict):
    if not expr:
        return None
    try:
        return evaluate(expr, ctx)
    except ExprError:
        return None
