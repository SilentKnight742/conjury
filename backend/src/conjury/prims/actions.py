"""Actions (block 9), environments (block 11) and runs.

An action is something Conjury can do outside its own data: parse the code,
run the tests, deploy, ask Claude. Actions are defined here in code, or by
the person as commands in an environment; an agent can call them but never
define one. Each declares its undo: `read_only` (changes nothing outside),
`inverse:<action>` (how to take it back) or `none`. An action with no undo
always waits for the person's confirmation.

Every call is a run: a record with the action, inputs, source, environment,
status (queued, running, done, failed, cancelled), result and times, written
as events. The output stream grows beside it (kept outside the event log:
it is too chatty). Cancelling is an operation.

An environment holds what a process gets: variables, commands (argv lists,
never a shell line) and secrets. Secrets are write-only: no read, tool or
event ever returns a value; a process gets them as environment variables and
its output is scrubbed of them.
"""

import contextlib
import os
import re
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..kernel.store import NotFound, Refusal, _Run
from .base import Core, OpModel, PrimError, actor_kind, j, unj

NAME_RE = r"^[a-z][a-z0-9_]{0,40}$"
SECRET_RE = r"^[A-Z][A-Z0-9_]{0,63}$"  # noqa: S105  a name pattern, not a secret
MAX_OUTPUT_CHUNK = 8_000
MAX_OUTPUT_TOTAL = 2_000_000
SAFE_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "USER", "SHELL", "TERM", "SYSTEMROOT")
STATUSES = ("queued", "running", "done", "failed", "cancelled")


class Command(BaseModel):
    argv: list[str] = Field(min_length=1, max_length=50)
    description: str = Field(default="", max_length=200)
    undo: str = Field(default="none", pattern=r"^(read_only|none|inverse:[a-z][a-z0-9_]{0,40})$")
    timeout_s: int | None = Field(default=None, ge=1, le=86_400)


class SetEnvironment(OpModel):
    op: Literal["set_environment"]
    name: str = Field(pattern=NAME_RE)
    vars: dict[str, str] = Field(default_factory=dict)
    commands: dict[str, Command] = Field(default_factory=dict)


class SetSecretName(OpModel):
    op: Literal["set_secret_name"]
    environment: str = Field(pattern=NAME_RE)
    name: str = Field(pattern=SECRET_RE)
    present: bool


class StartRun(OpModel):
    op: Literal["start_run"]
    action: str = Field(pattern=NAME_RE)
    inputs: dict = Field(default_factory=dict)
    environment: str | None = Field(default=None, pattern=NAME_RE)
    undoes: int | None = None


class UpdateRun(OpModel):
    op: Literal["update_run"]
    run: int
    status: Literal["running", "done", "failed", "cancelled"]
    result: dict | None = None
    error: str | None = Field(default=None, max_length=2000)


@dataclass
class Action:
    name: str
    description: str
    undo: str  # read_only | none | inverse:<action>
    inputs: dict[str, dict] = field(default_factory=dict)
    # A built-in: fn(ctx) -> result dict. Otherwise `command` names an
    # environment command.
    fn: Callable[["RunContext"], dict] | None = None
    command: str | None = None
    always_confirm: bool = False
    # Only the person (and their widgets' rules) may start it: the chat itself.
    person_only: bool = False
    # Parses a command's output into a result (e.g. test results).
    parse: Callable[[str, int], dict] | None = None

    def public(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "undo": self.undo,
            "inputs": self.inputs,
            "confirm": self.needs_confirm,
            "person_only": self.person_only,
        }

    @property
    def needs_confirm(self) -> bool:
        return self.always_confirm or self.undo == "none"


class Cancelled(Exception):
    pass


@dataclass
class RunContext:
    actions: "Actions"
    space_id: int
    run_id: int
    action: Action
    inputs: dict
    actor: str
    on_behalf_of: str | None
    environment: str
    cancel: threading.Event
    timeout_s: int

    def emit(self, text: str, stream: str = "stdout"):
        self.actions.emit(self.run_id, text, stream)

    def check(self):
        if self.cancel.is_set():
            raise Cancelled()

    def spawn(self, argv: list[str], extra_env: dict | None = None, stdin: str | None = None):
        """Run a process in the workspace with the environment's variables and
        secrets; stream its output; honour cancel and the timeout. Returns
        (exit code, whole output)."""
        return self.actions.spawn(self, argv, extra_env, stdin)


def _validate_inputs(action: Action, inputs: dict) -> dict:
    if not isinstance(inputs, dict):
        raise PrimError("action.inputs", "inputs are an object")
    unknown = set(inputs) - set(action.inputs)
    if unknown:
        raise PrimError("action.inputs", f"{action.name} takes no {', '.join(sorted(unknown))}")
    out = {}
    for name, spec in action.inputs.items():
        if name not in inputs or inputs[name] is None:
            if spec.get("required"):
                raise PrimError("action.inputs", f"{action.name} needs {name}")
            continue
        v = inputs[name]
        t = spec.get("type", "string")
        ok = (
            (t == "string" and isinstance(v, str) and len(v) <= spec.get("max", 4000))
            or (t == "integer" and isinstance(v, int) and not isinstance(v, bool))
            or (t == "boolean" and isinstance(v, bool))
            or (t == "object" and isinstance(v, dict) and len(j(v)) <= 16_000)
            or (t == "list" and isinstance(v, list) and len(j(v)) <= 16_000)
        )
        if not ok:
            raise PrimError("action.inputs", f"{name} must be a {t}")
        if t == "string" and "choices" in spec and v not in spec["choices"]:
            raise PrimError("action.inputs", f"{name} is one of {', '.join(spec['choices'])}")
        out[name] = v
    return out


class Actions:
    def __init__(self, core: Core, workspace):
        self.core = core
        self.store = core.store
        self.ws = workspace
        self.registry: dict[str, Action] = {}
        self._cancels: dict[int, threading.Event] = {}
        self._procs: dict[int, subprocess.Popen] = {}
        self._threads: dict[int, threading.Thread] = {}
        # fn(run dict) after a run ends (widget rules listen).
        self.on_end: list[Callable[[dict], None]] = []
        core.op("set_environment", SetEnvironment)(self._op_set_environment)
        core.op("set_secret_name", SetSecretName)(self._op_set_secret_name)
        core.op("start_run", StartRun)(self._op_start_run)
        core.op("update_run", UpdateRun)(self._op_update_run)
        core.default_hooks.append(self._default_level)
        core.proposal_handlers["run"] = self._accept_run_proposal

    # ---------- registry ----------

    def register(self, action: Action):
        self.registry[action.name] = action

    def get(self, space_id: int, name: str, environment: str | None = None) -> Action:
        if name in self.registry:
            return self.registry[name]
        env = self.environment(space_id, environment or "local", must=False)
        if env and name in env["commands"]:
            c = env["commands"][name]
            return Action(
                name=name,
                description=c.get("description") or f"the {name} command",
                undo=c.get("undo", "none"),
                command=name,
            )
        raise PrimError("action.unknown", f"no action {name}")

    def catalog(self, space_id: int) -> list[dict]:
        out = [a.public() for a in sorted(self.registry.values(), key=lambda a: a.name)]
        for env in self.environments(space_id):
            for key, c in env["commands"].items():
                if key in self.registry:
                    continue
                out.append(
                    {
                        "name": key,
                        "description": c.get("description") or f"the {key} command",
                        "undo": c.get("undo", "none"),
                        "inputs": {},
                        "confirm": c.get("undo", "none") == "none",
                        "environment": env["name"],
                    }
                )
        return out

    def _default_level(self, space_id: int, actor: str, ability: str):
        if not ability.startswith("run:"):
            return None
        if actor_kind(actor) != "agent":
            return None
        try:
            action = self.get(space_id, ability[4:])
        except PrimError:
            return "denied"
        if action.person_only:
            return "denied"
        return "confirm" if action.needs_confirm else "allowed"

    # ---------- environments ----------

    def _op_set_environment(self, run: _Run, op: SetEnvironment):
        self.core.user_only(run, "set up an environment")
        for key in op.vars:
            if not re.match(SECRET_RE, key):
                raise Refusal("env.var", f"variable names are UPPER_CASE: {key}")
        for key in op.commands:
            if not re.match(NAME_RE, key):
                raise Refusal("env.command", f"command names are lower_case: {key}")
        row = self.store._one(
            "SELECT id FROM prim_envs WHERE space_id = ? AND name = ?", (run.space_id, op.name)
        )
        commands = {k: v.model_dump(exclude_none=True) for k, v in op.commands.items()}
        if row:
            self.store._x(
                "UPDATE prim_envs SET vars = ?, commands = ?, event_id = ? WHERE id = ?",
                (j(op.vars), j(commands), run.event_id, row["id"]),
            )
            self.core.done(run, op)
        else:
            ident = self.store._insert(
                run,
                "prim_envs",
                {
                    "space_id": run.space_id,
                    "name": op.name,
                    "vars": j(op.vars),
                    "commands": j(commands),
                    "event_id": run.event_id,
                },
            )
            self.core.done(run, op, ident)
        run.touched.add(run.space_id)

    def set_environment(self, user: str, space_id: int, name: str, vars=None, commands=None):
        self.core.apply(
            user,
            space_id,
            [
                SetEnvironment(
                    op="set_environment", name=name, vars=vars or {}, commands=commands or {}
                )
            ],
        )
        return self.environment(space_id, name)

    def _env_row(self, space_id: int, name: str):
        return self.store._one(
            "SELECT * FROM prim_envs WHERE space_id = ? AND name = ?", (space_id, name)
        )

    def environment(self, space_id: int, name: str, must: bool = True) -> dict | None:
        row = self._env_row(space_id, name)
        if row is None:
            if name == "local":
                return {"name": "local", "vars": {}, "commands": {}, "secrets": []}
            if must:
                raise PrimError("env.unknown", f"no environment {name}")
            return None
        secrets = [
            r["name"]
            for r in self.store._all(
                "SELECT name FROM prim_secret_names WHERE env_id = ? ORDER BY name", (row["id"],)
            )
        ]
        return {
            "name": row["name"],
            "vars": unj(row["vars"]),
            "commands": unj(row["commands"]),
            # Names only: values are write-only.
            "secrets": secrets,
        }

    def environments(self, space_id: int) -> list[dict]:
        rows = self.store._all(
            "SELECT name FROM prim_envs WHERE space_id = ? ORDER BY name", (space_id,)
        )
        envs = [self.environment(space_id, r["name"]) for r in rows]
        if not any(e["name"] == "local" for e in envs):
            envs.insert(0, self.environment(space_id, "local"))
        return envs

    def _op_set_secret_name(self, run: _Run, op: SetSecretName):
        self.core.user_only(run, "set a secret")
        row = self._env_row(run.space_id, op.environment)
        if row is None:
            raise Refusal("env.unknown", f"no environment {op.environment}")
        self.store._x(
            "DELETE FROM prim_secret_names WHERE env_id = ? AND name = ?", (row["id"], op.name)
        )
        if op.present:
            self.store._x(
                "INSERT INTO prim_secret_names (env_id, name, event_id) VALUES (?, ?, ?)",
                (row["id"], op.name, run.event_id),
            )
        run.touched.add(run.space_id)
        self.core.done(run, op)

    def set_secret(self, user: str, space_id: int, environment: str, name: str, value: str | None):
        """Store (or with None, remove) a secret. The event records the name
        only; the value never leaves this table except into a process."""
        if value is not None and not (isinstance(value, str) and 0 < len(value) <= 10_000):
            raise PrimError("secret.value", "a secret is 1 to 10,000 characters")
        if self._env_row(space_id, environment) is None and environment == "local":
            self.set_environment(user, space_id, "local")
        self.core.apply(
            user,
            space_id,
            [
                SetSecretName(
                    op="set_secret_name",
                    environment=environment,
                    name=name,
                    present=value is not None,
                )
            ],
        )
        row = self._env_row(space_id, environment)
        with self.store.atomic():
            self.store._x(
                "DELETE FROM prim_secret_values WHERE env_id = ? AND name = ?", (row["id"], name)
            )
            if value is not None:
                self.store._x(
                    "INSERT INTO prim_secret_values (env_id, name, value) VALUES (?, ?, ?)",
                    (row["id"], name, value),
                )
        return {"environment": environment, "name": name, "set": value is not None}

    def _secrets(self, space_id: int, environment: str) -> dict[str, str]:
        row = self._env_row(space_id, environment)
        if row is None:
            return {}
        return {
            r["name"]: r["value"]
            for r in self.store._all(
                "SELECT name, value FROM prim_secret_values WHERE env_id = ?", (row["id"],)
            )
        }

    # ---------- runs ----------

    def _op_start_run(self, run: _Run, op: StartRun):
        self.core.may_write(run)
        ident = self.store._insert(
            run,
            "prim_runs",
            {
                "space_id": run.space_id,
                "action": op.action,
                "inputs": j(op.inputs),
                "actor": run.actor,
                "on_behalf_of": run.on_behalf_of,
                "environment": op.environment,
                "status": "queued",
                "undoes": op.undoes,
                "created_at": run.now,
                "event_id": run.event_id,
            },
        )
        self.core.done(run, op, ident)

    def _op_update_run(self, run: _Run, op: UpdateRun):
        row = self.store._one(
            "SELECT * FROM prim_runs WHERE id = ? AND space_id = ?", (op.run, run.space_id)
        )
        if row is None:
            raise Refusal("run.unknown", f"no run {op.run} in this space")
        if row["status"] in ("done", "failed", "cancelled"):
            raise Refusal("run.ended", f"run {op.run} has already ended ({row['status']})")
        if op.status == "cancelled":
            if (
                run.actor not in (row["actor"], row["on_behalf_of"])
                and actor_kind(run.actor) != "user"
            ):
                raise Refusal("run.not_yours", "only the person or the run's source can cancel it")
        elif actor_kind(run.actor) != "system":
            raise Refusal("run.system", "only Conjury moves a run along")
        sets = {"status": op.status}
        if op.status == "running":
            sets["started_at"] = run.now
        else:
            sets["ended_at"] = run.now
        if op.result is not None:
            sets["result"] = j(op.result)
        if op.error is not None:
            sets["error"] = op.error
        cols = ", ".join(f"{k} = ?" for k in sets)
        self.store._x(f"UPDATE prim_runs SET {cols} WHERE id = ?", (*sets.values(), op.run))  # noqa: S608
        run.touched.add(run.space_id)
        self.core.done(run, op)

    def _system(self, row) -> tuple[str, str]:
        """Conjury moves a run along, on behalf of the person it was for."""
        owner = row["on_behalf_of"] if actor_kind(row["actor"]) != "user" else row["actor"]
        if not owner or actor_kind(owner) != "user":
            owner = self._space_owner(row["space_id"])
        return "system:conjury", owner

    def _space_owner(self, space_id: int) -> str:
        return self.core.owner(space_id)

    def call(
        self,
        actor: str,
        space_id: int,
        name: str,
        inputs: dict | None = None,
        environment: str | None = None,
        on_behalf_of: str | None = None,
        confirmed: bool = False,
        wait: bool = False,
        undoes: int | None = None,
    ) -> dict:
        """Ask for a run. Agents and services go through grant levels: a
        `confirm` level becomes a pending proposal. The person confirms an
        action with no undo by passing confirmed=True (the app asks first)."""
        action = self.get(space_id, name, environment)
        clean = _validate_inputs(action, inputs or {})
        kind = actor_kind(actor)
        if kind in ("agent", "service"):
            level = self.core.level(space_id, actor, f"run:{name}")
            if level == "denied":
                raise PrimError("grant.denied", f"this source may not run {name}")
            if level == "confirm" and not confirmed:
                return self.core.propose(
                    actor,
                    space_id,
                    "run",
                    f"Run {name}" + (f" in {environment}" if environment else ""),
                    {"action": name, "inputs": clean, "environment": environment},
                    on_behalf_of=on_behalf_of,
                )
        elif kind == "system" and action.needs_confirm and not confirmed:
            # A rule never fires an action with no undo by itself.
            return self.core.propose(
                actor,
                space_id,
                "run",
                f"Run {name} (asked by a rule)",
                {"action": name, "inputs": clean, "environment": environment},
                on_behalf_of=on_behalf_of or self._space_owner(space_id),
            )
        elif kind == "user" and action.needs_confirm and not confirmed:
            raise PrimError(
                "action.confirm", f"{name} cannot be undone, so it needs your confirmation"
            )
        return self._start(actor, space_id, action, clean, environment, on_behalf_of, wait, undoes)

    def _accept_run_proposal(self, row: dict, user: str) -> dict:
        payload = unj(row["payload"])
        action = self.get(row["space_id"], payload["action"], payload.get("environment"))
        started = self._start(
            row["actor"],
            row["space_id"],
            action,
            payload.get("inputs") or {},
            payload.get("environment"),
            user,
            False,
            None,
        )
        return {"run": started["run"]}

    def _start(self, actor, space_id, action, inputs, environment, on_behalf_of, wait, undoes):
        if actor_kind(actor) == "system" and not on_behalf_of:
            on_behalf_of = self._space_owner(space_id)
        event = self.core.apply(
            actor,
            space_id,
            [
                StartRun(
                    op="start_run",
                    action=action.name,
                    inputs=inputs,
                    environment=environment,
                    undoes=undoes,
                )
            ],
            on_behalf_of=on_behalf_of,
        )
        run_id = event["operations"][0]["id"]
        cancel = threading.Event()
        self._cancels[run_id] = cancel
        thread = threading.Thread(
            target=self._execute, args=(run_id, action, cancel), daemon=True, name=f"run-{run_id}"
        )
        self._threads[run_id] = thread
        thread.start()
        if wait:
            thread.join()
        return {"status": "started", "run": run_id, "event_id": event["id"]}

    def wait(self, run_id: int, timeout: float | None = None) -> dict:
        thread = self._threads.get(run_id)
        if thread:
            thread.join(timeout)
        row = self.store._one("SELECT space_id FROM prim_runs WHERE id = ?", (run_id,))
        return self.run(row["space_id"], run_id)

    def _move(self, row, status: str, result=None, error=None):
        actor, owner = self._system(row)
        self.core.apply(
            actor,
            row["space_id"],
            [UpdateRun(op="update_run", run=row["id"], status=status, result=result, error=error)],
            on_behalf_of=owner,
        )

    def _execute(self, run_id: int, action: Action, cancel: threading.Event):
        row = self.store._one("SELECT * FROM prim_runs WHERE id = ?", (run_id,))
        result = None
        status = "done"
        error = None
        try:
            if cancel.is_set():
                raise Cancelled()
            self._move(row, "running")
            env_name = row["environment"] or "local"
            ctx = RunContext(
                actions=self,
                space_id=row["space_id"],
                run_id=run_id,
                action=action,
                inputs=unj(row["inputs"]),
                actor=row["actor"],
                on_behalf_of=row["on_behalf_of"],
                environment=env_name,
                cancel=cancel,
                timeout_s=self.core.settings.action_timeout_s,
            )
            if action.fn is not None:
                result = action.fn(ctx)
            else:
                env = self.environment(row["space_id"], env_name)
                command = env["commands"].get(action.command or action.name)
                if command is None:
                    raise PrimError(
                        "env.command",
                        f"the {env_name} environment has no "
                        f"'{action.command or action.name}' command",
                    )
                if command.get("timeout_s"):
                    ctx.timeout_s = command["timeout_s"]
                code, output = ctx.spawn(list(command["argv"]))
                result = {"exit_code": code}
                if action.parse:
                    result.update(action.parse(output, code))
                if code != 0:
                    status = "failed"
                    error = f"exited with code {code}"
        except Cancelled:
            status, result, error = "cancelled", None, None
        except PrimError as e:
            status, error = "failed", e.message
        except Exception as e:  # a run never takes the server down
            status, error = "failed", f"{type(e).__name__}: {e}"[:500]
        finally:
            self._procs.pop(run_id, None)
        current = self.store._one("SELECT * FROM prim_runs WHERE id = ?", (run_id,))
        if current["status"] not in ("done", "failed", "cancelled"):
            with contextlib.suppress(Exception):
                self._move(current, status, result=result, error=error)
        self._cancels.pop(run_id, None)
        final = self.run(row["space_id"], run_id)
        for fn in list(self.on_end):
            with contextlib.suppress(Exception):
                fn(final)

    def cancel(
        self, actor: str, space_id: int, run_id: int, on_behalf_of: str | None = None
    ) -> dict:
        row = self.store._one(
            "SELECT * FROM prim_runs WHERE id = ? AND space_id = ?", (run_id, space_id)
        )
        if row is None:
            raise NotFound("run")
        self.core.apply(
            actor,
            space_id,
            [UpdateRun(op="update_run", run=run_id, status="cancelled")],
            on_behalf_of=on_behalf_of,
        )
        flag = self._cancels.get(run_id)
        if flag:
            flag.set()
        proc = self._procs.get(run_id)
        if proc and proc.poll() is None:
            _kill(proc)
        return self.run(space_id, run_id)

    def undo(self, user: str, space_id: int, run_id: int) -> dict:
        """Take a run back through its action's declared inverse."""
        run = self.run(space_id, run_id)
        action = self.get(space_id, run["action"], run["environment"])
        if action.undo == "read_only":
            raise PrimError("undo.nothing", f"{action.name} changed nothing outside Conjury")
        if action.undo == "none":
            raise PrimError("undo.none", f"{action.name} declares no undo")
        inverse = action.undo.split(":", 1)[1]
        return self.call(
            user,
            space_id,
            inverse,
            {},
            environment=run["environment"],
            confirmed=True,
            undoes=run_id,
        )

    # ---------- output ----------

    def emit(self, run_id: int, text: str, stream: str = "stdout"):
        if not text:
            return
        with self.store.atomic():
            row = self.store._one(
                "SELECT COALESCE(MAX(seq), 0) AS s, COALESCE(SUM(LENGTH(text)), 0) AS n "
                "FROM prim_run_output WHERE run_id = ?",
                (run_id,),
            )
            if row["n"] >= MAX_OUTPUT_TOTAL:
                return
            for i in range(0, len(text), MAX_OUTPUT_CHUNK):
                seq = row["s"] + 1 + i // MAX_OUTPUT_CHUNK
                self.store._x(
                    "INSERT INTO prim_run_output (run_id, seq, at, stream, text) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (run_id, seq, self.store._clock(), stream, text[i : i + MAX_OUTPUT_CHUNK]),
                )

    def spawn(self, ctx: RunContext, argv, extra_env=None, stdin=None) -> tuple[int, str]:
        root = str(self.ws.root(ctx.space_id))
        env = {k: os.environ[k] for k in SAFE_ENV if k in os.environ}
        envdef = self.environment(ctx.space_id, ctx.environment)
        env.update(envdef["vars"])
        secrets = self._secrets(ctx.space_id, ctx.environment)
        env.update(secrets)
        env.update(extra_env or {})
        hide = sorted((v for v in secrets.values() if len(v) >= 4), key=len, reverse=True)

        def scrub(text: str) -> str:
            for v in hide:
                text = text.replace(v, "••••")
            return text

        ctx.check()
        proc = subprocess.Popen(  # noqa: S603  argv from the person's environment, no shell
            argv,
            cwd=root,
            env=env,
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            start_new_session=True,
        )
        self._procs[ctx.run_id] = proc
        if stdin is not None:
            try:
                proc.stdin.write(stdin)
                proc.stdin.close()
            except OSError:
                pass
        deadline = time.monotonic() + ctx.timeout_s
        whole: list[str] = []
        killer = threading.Thread(target=_watch, args=(proc, ctx.cancel, deadline), daemon=True)
        killer.start()
        for line in proc.stdout:
            line = scrub(line)
            whole.append(line)
            self.emit(ctx.run_id, line)
        code = proc.wait()
        killer.join(1)
        if ctx.cancel.is_set():
            raise Cancelled()
        if time.monotonic() > deadline:
            raise PrimError("run.timeout", f"stopped after {ctx.timeout_s} s")
        return code, "".join(whole)

    def output(self, space_id: int, run_id: int, after: int = 0, limit: int = 200) -> dict:
        self.run(space_id, run_id)
        limit = max(1, min(limit, 1000))
        rows = self.store._all(
            "SELECT seq, at, stream, text FROM prim_run_output WHERE run_id = ? AND seq > ? "
            "ORDER BY seq LIMIT ?",
            (run_id, after, limit + 1),
        )
        more = len(rows) > limit
        rows = rows[:limit]
        return {
            "chunks": [dict(r) for r in rows],
            "next": rows[-1]["seq"] if rows else after,
            "more": more,
        }

    def run(self, space_id: int, run_id: int) -> dict:
        row = self.store._one(
            "SELECT * FROM prim_runs WHERE id = ? AND space_id = ?", (run_id, space_id)
        )
        if row is None:
            raise NotFound("run")
        return self._run_dict(row)

    def _run_dict(self, row) -> dict:
        return {
            "id": row["id"],
            "action": row["action"],
            "inputs": unj(row["inputs"]),
            "source": self.core.source(row["actor"]).public(),
            "on_behalf_of": row["on_behalf_of"],
            "environment": row["environment"] or "local",
            "status": row["status"],
            "result": unj(row["result"]),
            "error": row["error"],
            "undoes": row["undoes"],
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
        }

    def runs(self, space_id: int, action: str | None = None, limit: int = 20) -> list[dict]:
        sql = "SELECT * FROM prim_runs WHERE space_id = ?"
        args: list[Any] = [space_id]
        if action:
            sql += " AND action = ?"
            args.append(action)
        rows = self.store._all(sql + " ORDER BY id DESC LIMIT ?", (*args, max(1, min(limit, 200))))
        return [self._run_dict(r) for r in rows]

    def shutdown(self):
        for run_id, flag in list(self._cancels.items()):
            flag.set()
            proc = self._procs.get(run_id)
            if proc and proc.poll() is None:
                _kill(proc)


def _kill(proc: subprocess.Popen):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, AttributeError, OSError):
        proc.terminate()
    try:
        proc.wait(3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, AttributeError, OSError):
            proc.kill()


def _watch(proc: subprocess.Popen, cancel: threading.Event, deadline: float):
    while proc.poll() is None:
        if cancel.is_set() or time.monotonic() > deadline:
            _kill(proc)
            return
        cancel.wait(0.1)


# ---------- test output ----------

_PYTEST_LINE = re.compile(r"^(\S+::\S+)\s+(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b")
_PYTEST_SHORT = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+(\S+::\S+)")
_SUMMARY = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)")


def parse_test_output(output: str, code: int) -> dict:
    """Test results from pytest output (`-v` or `-rA` lines and the summary).
    Other runners give exit code and output only."""
    tests: dict[str, str] = {}
    for line in output.splitlines():
        m = _PYTEST_LINE.match(line.strip()) or None
        if m:
            tests[m.group(1)] = m.group(2).lower()
            continue
        m = _PYTEST_SHORT.match(line.strip())
        if m:
            tests[m.group(2)] = m.group(1).lower()
    counts: dict[str, int] = {}
    tail = output.strip().splitlines()[-1] if output.strip() else ""
    for n, word in _SUMMARY.findall(tail):
        key = "error" if word.startswith("error") else word
        counts[key] = int(n)
    items = [
        {"id": t, "file": t.split("::", 1)[0], "name": t.split("::", 1)[1], "status": s}
        for t, s in sorted(tests.items())
    ][:2000]
    return {"passed": code == 0, "counts": counts, "tests": items}
