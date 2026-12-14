"""Working on code, minimal (G4): a task, its scope, its changes and tests,
and the handoff.

1. The mapping session proposes a task from chat ("take #12"): the issue, the
   files it may change, a plan. It shows in the thread as a card.
2. The person approves it (or declines). Approving starts nothing: the
   person starts a task session in their own clone (scripts/task_session.py),
   which makes a connection bound to the task. That connection may only
   report on its task: changes, test runs, scope requests, the handoff,
   messages.
3. Changes are diffs the agent reports (report_change), one Diff per file,
   updated in place, in the "#12 · changes" section of the task's layer.
   A file outside the scope is refused until a scope request for it is
   approved. Test runs go in the same section (report_test_run).
4. Before the handoff the agent reports `git diff --stat`; Conjury lists the
   files outside the scope and the person reviews, pushes and opens the PR.

Diffs, test output and the stat are agent-reported data: stored with an
outside mark (tainted), never applied or run by Conjury.
"""

import contextlib
import json
import re
from datetime import UTC, datetime
from typing import Any

from ..kernel import ops as O
from . import shapes as S
from .connections import Connection

MOD = "code"
DIFF = f"{MOD}.diff"
TEST_RUN = f"{MOD}.test_run"
MAX_SCOPE_FILES = 40
STAT_LINE = re.compile(r"^\s*(?P<path>\S.*?)\s+\|\s+(?:\d+|Bin)")
PATH = re.compile(r"^[A-Za-z0-9_.@+-][A-Za-z0-9_./@+ -]{0,299}$")


def _now_iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="seconds")


def clean_path(path: str) -> str:
    """A repo-relative path: no leading ./ or /, no .. segments."""
    p = path.strip().removeprefix("./").lstrip("/")
    if not PATH.match(p) or any(seg in ("", "..") for seg in p.split("/")):
        raise ValueError(f"'{path}' is not a path inside the repository")
    return p


def diff_counts(diff: str) -> tuple[int, int]:
    added = removed = 0
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return added, removed


def stat_files(stat: str) -> list[str]:
    """The paths in `git diff --stat` output ("a/b.py | 4 ++--"); renames
    ("old => new", "dir/{a => b}.py") count as the new path."""
    out = []
    for line in stat.splitlines():
        m = STAT_LINE.match(line)
        if not m:
            continue
        path = m.group("path").strip()
        if "{" in path and "=>" in path:
            path = re.sub(r"\{[^{}]*?=>\s*([^{}]*)\}", r"\1", path).replace("//", "/")
        elif "=>" in path:
            path = path.split("=>")[-1].strip()
        try:
            out.append(clean_path(path))
        except ValueError:
            continue
    return list(dict.fromkeys(out))


class TaskDesk:
    """Mixed into Desk: the task tools and the person's decisions on them."""

    # ---------- helpers ----------

    def _task(self, space_id: int, task_id: int) -> dict:
        return self._record_in(space_id, task_id, S.TASK)

    def _task_values(self, r: dict) -> dict:
        from .desk import _values

        v = _values(r)
        v["files"] = [f for f in (v.get("files") or "").splitlines() if f]
        return v

    def scope_of(self, space_id: int, task_id: int) -> list[str]:
        """The task's files plus those of approved scope requests."""
        from .desk import _values

        files = list(self._task_values(self._task(space_id, task_id))["files"])
        for r in self._records(space_id, S.SCOPE_REQUEST):
            v = _values(r)
            if int(v["task"]) == task_id and v["status"] == "approved":
                files += [f for f in v["files"].splitlines() if f]
        return list(dict.fromkeys(files))

    def _session_task(self, conn: Connection) -> tuple[int, dict]:
        from .desk import DeskError

        if conn.task is None:
            raise DeskError(
                "task.no_session",
                "this is not a task session: the person starts one with "
                "backend/scripts/task_session.py after approving the task",
            )
        r = self._task(conn.space_id, conn.task)
        v = self._task_values(r)
        if v["status"] not in ("running", "approved"):
            raise DeskError("task.closed", f"task {conn.task} is {v['status']}")
        return conn.task, r

    def _card_message(
        self, conn: Connection, node: int, text: str, card: int, reply_to: int | None = None
    ) -> int:
        """The thread message that carries a task, scope request or handoff."""
        event = self._apply(
            conn,
            [
                O.CreateRecord(
                    op="create_record",
                    node=node,
                    shape=S.MESSAGE,
                    cells={"text": text, "kind": "reply", "card": card, "reply_to": reply_to},
                    source="self",
                )
            ],
            conversation=frozenset({S.MESSAGE}),
        )
        return event["operations"][0]["id"]

    def _changes_section(self, conn: Connection, task_id: int, node: int, issue) -> int | str:
        """The task's section on its layer ("#12 · changes"), made the first
        time; a new one once it holds 12 objects."""
        label = f"#{issue}" if issue else f"Task {task_id}"
        rows = self.store._all(
            """SELECT s.id, (SELECT COUNT(*) FROM placements p WHERE p.section_id = s.id) AS n
               FROM sections s WHERE s.canvas_id = ? AND s.temporary = 0
               AND (s.title = ? OR s.title LIKE ?) ORDER BY s.id""",
            (node, f"{label} · changes", f"{label} · changes (%)"),
        )
        if rows and rows[-1]["n"] < O.SECTION_MAX_OBJECTS:
            return rows[-1]["id"]
        title = f"{label} · changes" + (f" ({len(rows) + 1})" if rows else "")
        last = self.store._one(
            "SELECT MAX(id) AS m FROM sections WHERE canvas_id = ? AND temporary = 0", (node,)
        )["m"]
        event = self._apply(
            conn,
            [
                O.CreateSection(
                    op="create_section",
                    canvas=node,
                    title=title,
                    sub="Claude Code · task session · updates live",
                    width=1100,
                    columns=2,
                    after=last,
                )
            ],
        )
        return event["operations"][0]["id"]

    def _existing(self, space_id: int, shape: str, task_id: int, key: str, value: str):
        from .desk import _values

        for r in self._records(space_id, shape):
            v = _values(r)
            if v.get("task") == task_id and v.get(key) == value:
                return r
        return None

    # ---------- the mapping session ----------

    def propose_task(
        self,
        conn: Connection,
        node: int,
        title: str,
        files: list[str],
        plan: str | None,
        reason: str | None,
        issue: int | None,
        reply_to: int | None,
    ) -> dict:
        from .desk import DeskError

        if conn.task is not None:
            raise DeskError("task.in_task", "a task session cannot propose another task")
        self._in_space(conn, "nodes", node, "node")
        if not self._has_approved(conn.space_id):
            raise DeskError("task.no_outline", "map the repo first: no outline is approved")
        try:
            paths = list(dict.fromkeys(clean_path(f) for f in files))
        except ValueError as exc:
            raise DeskError("task.files", str(exc)) from None
        if not paths or len(paths) > MAX_SCOPE_FILES:
            raise DeskError("task.files", f"name 1 to {MAX_SCOPE_FILES} files the task may change")
        if reply_to is not None:
            self._record_in(conn.space_id, reply_to, S.MESSAGE)
        if node not in self._writable(conn.space_id):
            raise DeskError("task.layer", f"node {node} is not mapped: pick the layer of its files")
        label = f"#{issue} " if issue else ""
        ops = [
            O.CreateRecord(
                op="create_record",
                node=node,
                shape=S.TASK,
                cells={
                    "issue": issue,
                    "title": title,
                    "files": "\n".join(paths),
                    "plan": plan,
                    "reason": reason,
                    "status": "proposed",
                },
                source="self",
            ),
        ]
        event = self._apply(conn, ops, conversation=frozenset({S.TASK}))
        task_id = event["operations"][0]["id"]
        message = self._card_message(
            conn, node, f"Task {label}{title}: approve its files to start.", task_id, reply_to
        )
        return {
            "task_id": task_id,
            "status": "proposed",
            "message_id": message,
            "event_id": event["id"],
        }

    # ---------- the task session ----------

    def task_brief(self, conn: Connection) -> dict | None:
        if conn.task is None:
            return None
        r = self._task(conn.space_id, conn.task)
        v = self._task_values(r)
        return {
            "id": conn.task,
            "issue": v.get("issue"),
            "title": v["title"],
            "layer": r["node_id"],
            "status": v["status"],
            "plan": v.get("plan"),
            "scope": self.scope_of(conn.space_id, conn.task),
        }

    def report_change(
        self,
        conn: Connection,
        file: str,
        diff: str,
        reason: str,
        step: str | None,
    ) -> dict:
        from ..kernel.store import Refusal

        task_id, r = self._session_task(conn)
        v = self._task_values(r)
        node = r["node_id"]
        scope = self.scope_of(conn.space_id, task_id)
        try:
            path = clean_path(file)
        except ValueError:
            path = None

        def policy_extra(op: dict, wrote: list[int]):
            if path is None or path not in scope:
                raise Refusal(
                    "task.out_of_scope",
                    f"{file} is outside task {task_id}'s files; ask with request_scope_change",
                )

        added, removed = diff_counts(diff)
        cells = {
            "path": path or file[:300],
            "diff": diff,
            "added": added,
            "removed": removed,
            "reason": reason,
            "task": task_id,
            "step": step,
            "as_of": _now_iso(self.store._clock()),
        }
        source = f"local:clone#task{task_id}"
        existing = self._existing(conn.space_id, DIFF, task_id, "path", path) if path else None
        if existing is not None:
            ops: list = [
                O.SetCell(
                    op="set_cell", record=existing["id"], slot=k, value=cells[k], source=source
                )
                for k in ("diff", "added", "removed", "reason", "step", "as_of")
            ]
            event = self._apply(conn, ops, extra=policy_extra)
            return {"diff_id": existing["id"], "updated": True, "event_id": event["id"]}
        if path is None or path not in scope:
            # Submit it so the refusal is recorded in the event log.
            self._apply(
                conn,
                [
                    O.CreateRecord(
                        op="create_record", node=node, shape=DIFF, cells=cells, source=source
                    )
                ],
                extra=policy_extra,
            )
        section = self._changes_section(conn, task_id, node, v.get("issue"))
        ops = [
            O.CreateRecord(
                op="create_record", ref="d", node=node, shape=DIFF, cells=cells, source=source
            ),
            O.Place(
                op="place",
                canvas=node,
                target=O.Endpoint(type="record", id="$d"),
                section_id=section,
                view="diff",
                made_by=f"Claude Code · task #{v.get('issue') or task_id}"
                + (f" · {step}" if step else ""),
            ),
        ]
        file_node = self.store._one(
            "SELECT id FROM nodes WHERE space_id = ? AND kind = ? AND title = ?",
            (conn.space_id, f"{MOD}.file", path),
        )
        event = self._apply(conn, ops, extra=policy_extra)
        diff_id = event["operations"][0]["id"]
        if file_node is not None:
            with contextlib.suppress(Exception):
                self._apply(
                    conn,
                    [
                        O.Link(
                            op="link",
                            kind=f"{MOD}.touches",
                            from_=O.Endpoint(type="record", id=diff_id),
                            to=O.Endpoint(type="node", id=file_node["id"]),
                            source="self",
                        )
                    ],
                )
        if v["status"] == "approved":
            self._set_task_status(conn, task_id, "running")
        return {
            "diff_id": diff_id,
            "updated": False,
            "added": added,
            "removed": removed,
            "event_id": event["id"],
        }

    def report_test_run(
        self,
        conn: Connection,
        title: str,
        rows: list[dict],
        command: str | None,
        excerpt: str | None,
    ) -> dict:
        task_id, r = self._session_task(conn)
        v = self._task_values(r)
        node = r["node_id"]
        lines = []
        passed = failed = 0
        for row in rows:
            result = row["result"]
            passed += result == "passed"
            failed += result == "failed"
            reason = (row.get("reason") or "").replace("\n", " ")
            lines.append(f"{row['name']} · {result}" + (f" · {reason}" if reason else ""))
        cells = {
            "title": title,
            "rows": "\n".join(lines),
            "passed": passed,
            "failed": failed,
            "command": command,
            "excerpt": excerpt,
            "task": task_id,
            "as_of": _now_iso(self.store._clock()),
        }
        source = f"local:clone#task{task_id}"
        existing = self._existing(conn.space_id, TEST_RUN, task_id, "title", title)
        if existing is not None:
            ops = [
                O.SetCell(
                    op="set_cell", record=existing["id"], slot=k, value=cells[k], source=source
                )
                for k in ("rows", "passed", "failed", "command", "excerpt", "as_of")
            ]
            event = self._apply(conn, ops)
            return {"test_run_id": existing["id"], "updated": True, "event_id": event["id"]}
        section = self._changes_section(conn, task_id, node, v.get("issue"))
        event = self._apply(
            conn,
            [
                O.CreateRecord(
                    op="create_record",
                    ref="t",
                    node=node,
                    shape=TEST_RUN,
                    cells=cells,
                    source=source,
                ),
                O.Place(
                    op="place",
                    canvas=node,
                    target=O.Endpoint(type="record", id="$t"),
                    section_id=section,
                    view="test_run",
                    made_by=f"Tests · task #{v.get('issue') or task_id} · {passed} passed"
                    + (f", {failed} failing" if failed else ""),
                ),
            ],
        )
        return {
            "test_run_id": event["operations"][0]["id"],
            "updated": False,
            "passed": passed,
            "failed": failed,
            "event_id": event["id"],
        }

    def request_scope_change(self, conn: Connection, files: list[str], reason: str) -> dict:
        from .desk import DeskError

        task_id, r = self._session_task(conn)
        try:
            paths = list(dict.fromkeys(clean_path(f) for f in files))
        except ValueError as exc:
            raise DeskError("scope.files", str(exc)) from None
        if not paths or len(paths) > MAX_SCOPE_FILES:
            raise DeskError("scope.files", f"name 1 to {MAX_SCOPE_FILES} files")
        scope = self.scope_of(conn.space_id, task_id)
        new = [p for p in paths if p not in scope]
        if not new:
            return {"status": "approved", "files": paths, "note": "already in the task's scope"}
        event = self._apply(
            conn,
            [
                O.CreateRecord(
                    op="create_record",
                    node=r["node_id"],
                    shape=S.SCOPE_REQUEST,
                    cells={
                        "task": task_id,
                        "files": "\n".join(new),
                        "reason": reason,
                        "status": "pending",
                    },
                    source="self",
                ),
            ],
            conversation=frozenset({S.SCOPE_REQUEST}),
        )
        n = len(new)
        self._card_message(
            conn,
            r["node_id"],
            f"I need to edit {n} file{'s' if n > 1 else ''} outside the task.",
            event["operations"][0]["id"],
        )
        return {
            "request_id": event["operations"][0]["id"],
            "status": "pending",
            "files": new,
            "event_id": event["id"],
        }

    def report_handoff(self, conn: Connection, stat: str, summary: str, branch: str | None) -> dict:
        task_id, r = self._session_task(conn)
        files = stat_files(stat)
        scope = self.scope_of(conn.space_id, task_id)
        outside = [f for f in files if f not in scope]
        event = self._apply(
            conn,
            [
                O.CreateRecord(
                    op="create_record",
                    node=r["node_id"],
                    shape=S.HANDOFF,
                    cells={
                        "task": task_id,
                        "stat": stat,
                        "files": "\n".join(files),
                        "outside": "\n".join(outside),
                        "branch": branch,
                        "summary": summary,
                    },
                    source=f"local:clone#task{task_id}",
                ),
                O.SetCell(
                    op="set_cell", record=task_id, slot="status", value="handed_off", source="self"
                ),
            ],
            conversation=frozenset({S.HANDOFF, S.TASK}),
        )
        self._card_message(conn, r["node_id"], summary, event["operations"][0]["id"])
        return {
            "handoff_id": event["operations"][0]["id"],
            "files": files,
            "outside_scope": outside,
            "event_id": event["id"],
        }

    def _set_task_status(self, conn: Connection, task_id: int, status: str):
        self._apply(
            conn,
            [O.SetCell(op="set_cell", record=task_id, slot="status", value=status, source="self")],
            conversation=frozenset({S.TASK}),
        )

    # ---------- the person's side ----------

    def tasks(self, user: str, space_id: int) -> list[dict]:
        from .desk import marked_cell

        self._space_for_user(user, space_id)
        out = []
        for r in self._records(space_id, S.TASK):
            v = self._task_values(r)
            cells = {c["slot"]: c for c in r["cells"]}
            out.append(
                {
                    "id": r["id"],
                    "layer": r["node_id"],
                    "issue": v.get("issue"),
                    "title": marked_cell(cells["title"]),
                    "status": v["status"],
                    "files": v["files"],
                    "scope": self.scope_of(space_id, r["id"]),
                    "plan": marked_cell(cells["plan"]) if "plan" in cells else None,
                    "connection": v.get("connection"),
                }
            )
        return out

    def decide_task(self, user: str, task_id: int, approve: bool) -> dict:
        from .desk import DeskError

        space_id = self.store.space_of("record", task_id, user)
        v = self._task_values(self._task(space_id, task_id))
        if v["status"] != "proposed":
            raise DeskError("task.decided", f"this task is {v['status']}")
        return self.store.apply(
            user,
            space_id,
            [
                O.SetCell(
                    op="set_cell",
                    record=task_id,
                    slot="status",
                    value="approved" if approve else "declined",
                )
            ],
        )

    def start_task_session(self, user: str, task_id: int) -> dict:
        """The person starts the task session: a connection bound to the task.
        Returns the token once (for scripts/task_session.py) and the scope the
        script turns into Claude Code edit rules."""
        from .desk import DeskError

        space_id = self.store.space_of("record", task_id, user)
        r = self._task(space_id, task_id)
        v = self._task_values(r)
        if v["status"] not in ("approved", "running"):
            raise DeskError("task.not_approved", f"this task is {v['status']}")
        label = f"Claude Code · task #{v.get('issue') or task_id}"
        conn, token = self.connections.create(user, space_id, label, task=task_id)
        self.store.apply(
            user,
            space_id,
            [O.SetCell(op="set_cell", record=task_id, slot="connection", value=conn["id"])],
        )
        return {
            "connection": conn,
            "token": token,
            "task": task_id,
            "issue": v.get("issue"),
            "title": v["title"],
            "scope": self.scope_of(space_id, task_id),
        }

    def decide_scope(self, user: str, request_id: int, approve: bool) -> dict:
        from .desk import DeskError, _values

        space_id = self.store.space_of("record", request_id, user)
        r = self._record_in(space_id, request_id, S.SCOPE_REQUEST)
        if _values(r)["status"] != "pending":
            raise DeskError("scope.decided", f"this request is {_values(r)['status']}")
        return self.store.apply(
            user,
            space_id,
            [
                O.SetCell(
                    op="set_cell",
                    record=request_id,
                    slot="status",
                    value="approved" if approve else "declined",
                )
            ],
        )

    def card(self, actor: str, record_id: int) -> dict[str, Any] | None:
        """The card a message carries (task, scope request, handoff), for the
        thread."""
        from ..kernel.store import NotFound
        from .desk import _values

        try:
            r = self.store.record(actor, record_id)
        except NotFound:
            return None
        v = _values(r)
        cells = {c["slot"]: c for c in r["cells"]}

        def marked(slot):
            c = cells.get(slot)
            return None if c is None else {"value": c["value"], "mark": _mark(c)}

        if r["shape"] == S.TASK:
            space = self.store.space_of("record", record_id, actor)
            return {
                "type": "task",
                "id": record_id,
                "issue": v.get("issue"),
                "title": marked("title"),
                "status": v["status"],
                "files": [f for f in (v.get("files") or "").splitlines() if f],
                "scope": self.scope_of(space, record_id),
                "plan": marked("plan"),
                "reason": marked("reason"),
            }
        if r["shape"] == S.SCOPE_REQUEST:
            return {
                "type": "scope",
                "id": record_id,
                "task": v["task"],
                "files": [f for f in v["files"].splitlines() if f],
                "reason": marked("reason"),
                "status": v["status"],
            }
        if r["shape"] == S.HANDOFF:
            task = self.store.record(actor, int(v["task"]))
            tv = _values(task)
            return {
                "type": "handoff",
                "id": record_id,
                "task": v["task"],
                "issue": tv.get("issue"),
                "stat": marked("stat"),
                "files": [f for f in (v.get("files") or "").splitlines() if f],
                "outside": [f for f in (v.get("outside") or "").splitlines() if f],
                "branch": marked("branch"),
            }
        return None


def _mark(c: dict) -> str:
    from .desk import mark

    return mark(c)


def message_routes(desk, conn: Connection, text: str) -> bool:
    """Whether a person's message goes to this connection. A message that
    names a running task's issue (#12) goes to that task's session; every
    other message goes to the mapping session."""
    from .desk import _values

    running = {}
    for r in desk._records(conn.space_id, S.TASK):
        v = _values(r)
        if v["status"] in ("approved", "running") and v.get("connection") and v.get("issue"):
            running[int(v["issue"])] = int(v["connection"])
    named = {int(n) for n in re.findall(r"#(\d{1,7})\b", text)}
    owners = {running[n] for n in named if n in running}
    live = {c for c in owners if desk.connections.describe(c)["connected"] or c == conn.id}
    if conn.task is not None:
        return conn.id in live
    return not live


__all__ = ["TaskDesk", "clean_path", "diff_counts", "json", "message_routes", "stat_files"]
