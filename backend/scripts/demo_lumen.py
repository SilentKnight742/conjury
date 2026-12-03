"""A scripted lumen run: the reference case (docs/test-case-lumen.md) played
through Conjury's real MCP tools, offline. It is not an agent: every tool
call and every answer is written out below. It feeds the G3 screenshots and
lets you watch a build arrive live in the UI.

    uv run python scripts/demo_lumen.py --db conjury.db --stages done
    uv run python scripts/demo_lumen.py --db conjury.db --stages done --pace 1.5

Each stage in --stages gets its own space, played up to that stage, so one
database can hold every screen's state. It prints {"stage": space id, ...}
as JSON. Stages, in order:
    brief connected questions answered outline approved building pick done
    working more more_approved refused disconnected no_agent
The person's side (answers, approval, the pick, ticks) is played through the
same desk the REST API uses.
"""

import argparse
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anyio
from mcp import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import contextlib

from conjury.blocks import register_blocks
from conjury.config import load_settings
from conjury.kernel import Store
from conjury.kernel import ops as O
from conjury.mcp_server import build_server, services

STAGES = [
    "brief",
    "connected",
    "questions",
    "answered",
    "outline",
    "approved",
    "building",
    "pick",
    "done",
    "no_agent",
    "disconnected",
    "working",
    "more",
    "more_approved",
    "refused",
]
VISITOR = "lumen-demo-visitor-000001"
REPO = "github:lumen-db/lumen"
BRIEF = (
    "I want to make my first contribution to lumen. I know Python well and a bit of Rust. "
    "Find me something I can finish in a weekend, ideally in the Python bindings or the "
    "docs, and help me understand the code around it."
)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds")


class Played(Exception):
    """The run reached the stage it was asked for."""


class Run:
    def __init__(self, store: Store, settings, stage: str, pace: float):
        self.store, self.settings, self.stage, self.pace = store, settings, stage, pace
        self.connections, self.desk = services(store, settings)
        self.user = store.user_actor(VISITOR)
        event = store.create_space(self.user, "lumen", BRIEF, "https://github.com/lumen-db/lumen")
        self.space = event["operations"][0]["id"]
        _, self.token = self.connections.create(self.user, self.space)
        self.conn = self.connections.authenticate(self.token)
        self.server = build_server(store, settings, self.connections, self.desk, token=self.token)
        self.client: Client | None = None
        self.nodes: dict[str, int] = {}

    # ---------- helpers ----------

    def reached(self, stage: str):
        if stage == self.stage:
            raise Played()

    async def call(self, tool: str, **args) -> dict:
        result = await self.client.call_tool(tool, args)
        if result.is_error:
            raise RuntimeError(f"{tool}: {result.content[0].text}")
        if self.pace:
            await anyio.sleep(self.pace)
        return result.structured_content

    async def refused(self, tool: str, **args) -> str:
        result = await self.client.call_tool(tool, args)
        assert result.is_error, f"{tool} should have been refused"
        return result.content[0].text

    async def record(self, node: str, shape: str, cells: dict, source: str, **kw) -> int:
        out = await self.call(
            "create_record", node=self.nodes[node], shape=shape, cells=cells, source=source, **kw
        )
        return out["created"][0]

    async def widget(
        self,
        node: str,
        view: str,
        title: str,
        binding: dict,
        config: dict,
        x: int,
        y: int,
        w: int = 380,
        h: int = 300,
    ):
        await self.call(
            "place",
            canvas=self.nodes[node],
            x=x,
            y=y,
            w=w,
            h=h,
            widget={"view": view, "title": title, "binding": binding, "config": config},
        )

    async def act(self, node: str, *lines: str, source: str = "self"):
        for line in lines:
            await self.call(
                "post_message", node=self.nodes[node], text=line, kind="action", source=source
            )

    async def say(self, node: str, text: str, source: str = "self", reply_to: int | None = None):
        args = {"node": self.nodes[node], "text": text, "source": source}
        if reply_to:
            args["reply_to"] = reply_to
        return (await self.call("post_message", **args))["message_id"]

    def person_says(self, node: str, text: str) -> int:
        return self.desk.send_message(self.user, self.nodes[node], text)["message_id"]

    def person_ticks(self, record: int, note: str | None = None):
        ops = [O.SetCell(op="set_cell", record=record, slot="done", value=True)]
        if note:
            ops.append(O.SetCell(op="set_cell", record=record, slot="done_note", value=note))
        self.store.apply(self.user, self.space, ops)

    # ---------- the run ----------

    async def person(self):
        """A pause before the person acts, so a watched run reads at human speed."""
        if self.pace:
            await anyio.sleep(self.pace * 4)

    async def play(self, start_delay: float = 0.0):
        if start_delay:
            # Say which space this is, then wait for a viewer to open it.
            print(json.dumps({"space": self.space}), flush=True)
            await anyio.sleep(start_delay)
        self.reached("brief")
        async with Client(self.server) as client:
            self.client = client
            try:
                await self.call("get_brief")
                self.reached("connected")
                await self.questions()
                await self.outline()
                await self.build()
                await self.working()
                await self.more()
                await self.refused_write()
            except Played:
                return

    async def questions(self):
        q = await self.call(
            "ask_questions",
            questions=[
                {
                    "text": "Do docs-only fixes count?",
                    "why": "9 of the 23 issues that fit are docs only.",
                    "choices": ["Yes", "No, code only"],
                },
                {
                    "text": "How much Rust are you happy to touch?",
                    "why": "The Python bindings are a thin PyO3 layer over the Rust core.",
                    "choices": [
                        "None",
                        "A little, in the binding layer",
                        "Happy to work in the core",
                    ],
                },
            ],
        )
        self.reached("questions")
        a, b = q["question_ids"]
        await self.person()
        self.desk.answer(self.user, a, "Yes")
        self.desk.answer(self.user, b, "A little, in the binding layer")
        self.reached("answered")
        await self.call("wait_for_user", timeout_s=1)

    async def outline(self):
        out = await self.call(
            "propose_outline",
            kind="initial",
            items=[
                {
                    "title": "lumen",
                    "root": True,
                    "reason": "every space starts with what it is about.",
                    "contents": "What the repo is, in three lines",
                    "sources": [f"{REPO}/README.md"],
                },
                {
                    "title": "Getting started",
                    "reason": "you need to build and test the Python bindings before changing anything.",
                    "contents": "Build steps, the test command, the 3 contribution rules that apply to you",
                    "sources": [f"{REPO}/CONTRIBUTING.md", f"{REPO}/Makefile"],
                },
                {
                    "title": "Python bindings",
                    "reason": "your brief points here, and you know Python well.",
                    "contents": "Main files and how each maps to the Rust core",
                    "sources": [f"{REPO}/bindings/python"],
                },
                {
                    "title": "Candidate issues",
                    "reason": "you want something you can finish in a weekend.",
                    "contents": "5 issues ranked for you: Python or docs, small, no assignee, no open PR",
                    "sources": [REPO],
                },
                {
                    "title": "My issue",
                    "deferred": True,
                    "reason": "to keep everything about the one you pick in one place.",
                    "contents": "The issue, a code map, related work, a plan and your notes",
                },
            ],
            left_out=[
                {"title": "Storage engine", "reason": "your brief does not ask for it."},
                {"title": "Query planner", "reason": "your brief does not ask for it."},
                {"title": "Releases", "reason": "not needed for a first contribution."},
                {"title": "CI history", "reason": "not needed for a first contribution."},
                {"title": "Community", "reason": "not needed for a first contribution."},
                {"title": "Node and Go bindings", "reason": "you asked for Python or docs."},
            ],
        )
        self.outline_items = {i["title"]: i["id"] for i in out["outline"]["items"]}
        self.reached("outline")
        await self.person()
        self.desk.approve(self.user, out["outline"]["id"], [], {})
        self.reached("approved")
        await self.call("wait_for_user", timeout_s=1)

    async def build_node(self, title: str, x: int, y: int) -> int:
        out = await self.call("create_node", outline_item=self.outline_items[title], x=x, y=y)
        self.nodes[title] = out["created"][0]
        return self.nodes[title]

    async def build(self):
        self.nodes["lumen"] = self.space
        repo = await self.record(
            "lumen",
            "contrib.repository",
            {
                "name": "lumen",
                "url": "https://github.com/lumen-db/lumen",
                "lines": "An embedded database written in Rust, with Python, Node and Go bindings.\n"
                "About 180 open issues, 40 open PRs, 60 contributors.\n"
                "You're here for a first contribution in the Python bindings or the docs.",
            },
            f"{REPO}/README.md",
        )
        await self.widget(
            "lumen",
            "card",
            "lumen, in three lines",
            {"records": [repo]},
            {"body": "lines"},
            x=20,
            y=60,
            w=420,
            h=200,
        )

        await self.build_node("Getting started", 20, 330)
        for i, (title, kind, detail, important) in enumerate(
            [
                (
                    "Build the bindings with maturin develop",
                    "step",
                    "inside bindings/python",
                    False,
                ),
                (
                    "Run make test-python",
                    "command",
                    "the whole Python suite, from the repo root",
                    False,
                ),
                (
                    "Commits must be signed off",
                    "rule",
                    "git commit -s · from CONTRIBUTING.md",
                    True,
                ),
                ("Comment on the issue before you start", "rule", "so nobody else takes it", False),
                ("One issue per PR", "rule", "keep the change small", False),
            ]
        ):
            await self.record(
                "Getting started",
                "contrib.guide",
                {"title": title, "kind": kind, "detail": detail, "important": important},
                f"{REPO}/CONTRIBUTING.md",
            )
            if i == 1:
                self.reached("building")
        await self.widget(
            "Getting started",
            "list",
            "Build, test and the rules",
            {"query": {"node": self.nodes["Getting started"], "shape": "contrib.guide"}},
            {"main": "title", "sub": "detail", "badge": "kind"},
            x=20,
            y=20,
            w=460,
        )

        await self.build_node("Python bindings", 360, 300)
        files = [
            (
                "bindings/python/src/cursor.rs",
                "cursor.rs",
                "rs",
                "Cursor: fetchone, fetchmany, fetchall",
                True,
                "commit 9f2c1d · near fetchmany",
            ),
            (
                "bindings/python/src/connection.rs",
                "connection.rs",
                "rs",
                "Connection and transactions",
                False,
                None,
            ),
            (
                "bindings/python/src/row.rs",
                "row.rs",
                "rs",
                "Row: keys, values, indexing",
                False,
                None,
            ),
            (
                "bindings/python/lumen/__init__.pyi",
                "__init__.pyi",
                "pyi",
                "type stubs",
                False,
                None,
            ),
            ("bindings/python/lumen/cursor.pyi", "cursor.pyi", "pyi", "Cursor stub", False, None),
            (
                "bindings/python/pyproject.toml",
                "pyproject.toml",
                "toml",
                "maturin build config",
                False,
                None,
            ),
        ]
        for path, name, kind, role, changed, note in files:
            await self.record(
                "Python bindings",
                "contrib.code_reference",
                {
                    "path": path,
                    "name": name,
                    "kind": kind,
                    "role": role,
                    "changed_on_main": changed,
                    "change_note": note,
                },
                f"{REPO}/{path}",
            )
        await self.widget(
            "Python bindings",
            "map",
            "Files and their Rust side",
            {"query": {"node": self.nodes["Python bindings"], "shape": "contrib.code_reference"}},
            {"main": "path", "sub": "role", "badge": "kind"},
            x=20,
            y=20,
            w=520,
        )

        await self.build_node("Candidate issues", 700, 330)
        self.reached("disconnected")
        await self.act(
            "Candidate issues",
            "Read 182 open issues · lumen-db/lumen",
            "Kept 23 that fit your brief",
            source=REPO,
        )
        issues = [
            (
                431,
                "Python: Cursor.fetchmany() ignores the size argument",
                "Python · 1 file · maintainer active this week",
                False,
                None,
            ),
            (
                409,
                "Docs: examples for Cursor methods",
                "docs only · no Rust · 2–3 hours",
                False,
                None,
            ),
            (
                415,
                "Python: Row.keys() missing from the stub",
                "Python · type stub only · small",
                False,
                None,
            ),
            (
                377,
                "Docs: explain isolation levels",
                "docs only · a longer read",
                True,
                "no longer a good pick · 4 others left",
            ),
            (
                420,
                "Python: better error for closed cursors",
                "Python · touches the core a little",
                False,
                None,
            ),
        ]
        self.issue_ids = {}
        for rank, (num, title, why, _has_pr, pr_note) in enumerate(issues, start=1):
            self.issue_ids[num] = await self.record(
                "Candidate issues",
                "contrib.issue",
                {
                    "number": num,
                    "title": title,
                    "state": "open",
                    "why_fits": why,
                    "rank": rank,
                    "has_pr": False,
                    "pr_note": pr_note,
                    "labels": "good first issue",
                },
                f"{REPO}#{num}",
            )
        await self.widget(
            "Candidate issues",
            "list",
            "Ranked for your weekend",
            {
                "query": {
                    "node": self.nodes["Candidate issues"],
                    "shape": "contrib.issue",
                    "order_by": "rank",
                }
            },
            {"meta": "number", "main": "title", "sub": "why_fits"},
            x=20,
            y=20,
            w=520,
        )
        pick = await self.call(
            "ask_questions",
            questions=[
                {
                    "text": "Pick one to create My issue",
                    "why": "The top 3 of 5. The rest of the build waits for this.",
                    "choices": [
                        "#431 Python: Cursor.fetchmany() ignores size",
                        "#409 Docs: examples for Cursor methods",
                        "#415 Python: Row.keys() missing from the stub",
                    ],
                }
            ],
        )
        self.reached("pick")
        await self.person()
        self.desk.answer(
            self.user, pick["question_ids"][0], "#431 Python: Cursor.fetchmany() ignores size"
        )
        await self.call("wait_for_user", timeout_s=1)
        await self.my_issue()
        # Attention lands: #377 got a PR (an outside change the agent recorded).
        await self.call(
            "set_cell", record=self.issue_ids[377], slot="has_pr", value=True, source=f"{REPO}#377"
        )
        await self.call(
            "report_gap",
            asked_for="diff view of PR #402",
            missing="view",
            words="I wanted to show PR #402's diff next to cursor.rs.",
            did_instead="Linked the PR and summarised the change.",
            node=self.nodes["My issue"],
        )
        self.reached("done")
        self.reached("no_agent")

    async def my_issue(self):
        await self.build_node("My issue", 1040, 300)
        await self.call(
            "set_cell", record=self.issue_ids[431], slot="picked", value=True, source="self"
        )
        now = datetime.now(UTC)
        issue = await self.record(
            "My issue",
            "contrib.issue",
            {
                "number": 431,
                "title": "Python: Cursor.fetchmany() ignores the size argument",
                "state": "open",
                "byline": "#431 · open · by @jlin, 9 days ago",
                "labels": "python, good first issue, no assignee",
                "summary": "fetchmany(2) returns 100 rows: whatever arraysize is.\n"
                "Two people confirmed it on 0.8.0 and 0.8.1.",
                "maintainer": "@tkade",
                "maintainer_reply": "Probably in the PyO3 wrapper; a test in "
                "tests/python/test_cursor.py would be great.",
                "replied_at": iso(now - timedelta(hours=2)),
                "reply_gist": "2 h ago · suggests a test in test_cursor.py",
                "url": "https://github.com/lumen-db/lumen/issues/431",
            },
            f"{REPO}#431",
        )
        excerpt = "\n".join(
            [
                "    #[pyo3(signature = (size=None))]",
                "    fn fetchmany(&mut self, size: Option<usize>) -> PyResult<Vec<Row>> {",
                "        let mut out = Vec::new();",
                "        let n = self.arraysize;",
                "        while out.len() < n {",
                "            match self.inner.next_row()? {",
                "                Some(row) => out.push(Row::from(row)),",
                "                None => break,",
                "            }",
                "        }",
                "        Ok(out)",
                "    }",
            ]
        )
        files = [
            {
                "path": "bindings/python/src/cursor.rs",
                "name": "cursor.rs",
                "kind": "rs",
                "role": "fetchmany, around line 140 · where the bug is",
                "symbol": "fetchmany",
                "line": 140,
                "excerpt": excerpt,
                "excerpt_start": 139,
                "hot_line": 142,
                "changed_on_main": True,
                "change_note": "commit 9f2c1d · lines 108–112",
                "url": "https://github.com/lumen-db/lumen/blob/main/bindings/python/src/cursor.rs",
            },
            {
                "path": "bindings/python/lumen/cursor.pyi",
                "name": "cursor.pyi",
                "kind": "pyi",
                "role": "type stub · says size: int | None = None",
            },
            {
                "path": "tests/python/test_cursor.py",
                "name": "test_cursor.py",
                "kind": "py",
                "role": "Cursor tests · 14 tests, none for size",
            },
        ]
        refs = []
        for f in files:
            refs.append(
                await self.record("My issue", "contrib.code_reference", f, f"{REPO}/{f['path']}")
            )
        # The agent's reading of line 142, worked out from the excerpt: marked derived.
        await self.call(
            "set_cell",
            record=refs[0],
            slot="reading",
            value="Line 142 reads self.arraysize; size is never read.",
            source="self",
            derived_from=[{"record": refs[0], "slot": "excerpt"}],
        )
        related = [
            await self.record(
                "My issue",
                "contrib.pull_request",
                {
                    "number": 402,
                    "title": "fetchall returns every row after a partial fetch",
                    "state": "merged",
                    "relation": "same file · a pattern to copy: one branch plus one test",
                },
                f"{REPO}#402",
            ),
            await self.record(
                "My issue",
                "contrib.issue",
                {
                    "number": 388,
                    "title": "fetchone after close() raises the wrong error",
                    "state": "closed",
                    "why_fits": "same class · shows how errors are raised to Python",
                },
                f"{REPO}#388",
            ),
        ]
        steps = [
            (
                "Claim it: comment on #431 that you are taking it",
                "you post this · Conjury never writes to GitHub",
            ),
            ("Reproduce: fetchmany(2) on a 100-row table", "expect 2 rows; today it returns 100"),
            (
                "Write a failing test in tests/python/test_cursor.py",
                "copy the shape of the test in PR #402",
            ),
            ("Fix fetchmany in cursor.rs", "read size, fall back to arraysize"),
            ("Run make test-python", "the whole Python suite, not just your test"),
            ("Update the stub in lumen/cursor.pyi", "only if the signature changes"),
            (
                "Sign off (git commit -s) and open the PR",
                "you open it, or Claude Code after you confirm",
            ),
        ]
        self.steps = []
        for i, (title, detail) in enumerate(steps):
            self.steps.append(
                await self.record(
                    "My issue",
                    "contrib.plan_step",
                    {"title": title, "detail": detail, "position": i, "done": False},
                    f"{REPO}/CONTRIBUTING.md",
                )
            )
        await self.call(
            "link",
            kind="contrib.related",
            from_end={"type": "record", "id": related[0]},
            to_end={"type": "record", "id": refs[0]},
            source=f"{REPO}#402",
        )
        await self.widget(
            "My issue",
            "card",
            "The issue",
            {"records": [issue]},
            {
                "meta": "byline",
                "main": "title",
                "badge": "labels",
                "body": "summary",
                "quote": "maintainer_reply",
            },
            x=20,
            y=20,
            w=420,
        )
        await self.widget(
            "My issue",
            "map",
            "Code map",
            {"records": refs},
            {
                "main": "path",
                "sub": "role",
                "badge": "kind",
                "code": "excerpt",
                "hot_line": "hot_line",
            },
            x=460,
            y=20,
            w=420,
        )
        await self.widget(
            "My issue",
            "checklist",
            "Plan",
            {
                "query": {
                    "node": self.nodes["My issue"],
                    "shape": "contrib.plan_step",
                    "order_by": "position",
                }
            },
            {"main": "title", "sub": "detail", "done": "done"},
            x=900,
            y=20,
            w=440,
        )
        await self.widget(
            "My issue",
            "list",
            "Related",
            {"records": related},
            {"meta": "number", "main": "title", "sub": "relation", "badge": "state"},
            x=20,
            y=470,
            w=420,
        )
        await self.widget(
            "My issue",
            "notes",
            "Notes",
            {"query": {"node": self.nodes["My issue"], "shape": "core.note"}},
            {"main": "title", "sub": "body"},
            x=460,
            y=360,
            w=420,
        )
        self.store.apply(
            self.user,
            self.space,
            [
                O.CreateRecord(
                    op="create_record",
                    node=self.nodes["My issue"],
                    shape="core.note",
                    cells={
                        "title": "Check if size=None and size=0 behave like sqlite3 before writing "
                        "the fix."
                    },
                )
            ],
        )
        # The node chat the preview shows.
        await self.say(
            "My issue",
            "@tkade points at the PyO3 wrapper. In cursor.rs, fetchmany "
            "reads self.arraysize and never looks at size (line 142).",
            source=f"{REPO}/bindings/python/src/cursor.rs",
        )
        asked = self.person_says("My issue", "Is this really a weekend fix?")
        await self.act(
            "My issue",
            "Read bindings/python/src/cursor.rs, lines 120–170",
            "Read PR #402 (merged, same file)",
            source=f"{REPO}/bindings/python/src/cursor.rs",
        )
        await self.say(
            "My issue",
            "Yes. It is one branch in fetchmany plus a test. PR #402 did the "
            "same for fetchall, so you can copy its shape. The plan is in "
            "this node; nothing is ticked yet.",
            reply_to=asked,
        )
        await self.say(
            "Getting started",
            "Build with maturin develop inside bindings/python, then "
            "run make test-python from the repo root. Commit with "
            "git commit -s.",
            source=f"{REPO}/CONTRIBUTING.md",
        )

    async def working(self):
        self.person_ticks(self.steps[0], "comment posted by you on GitHub")
        for i, note in (
            (1, "got 100 rows"),
            (2, "test_fetchmany_respects_size fails, as expected"),
            (3, "1 line changed; your new test passes"),
        ):
            await self.call(
                "set_cell", record=self.steps[i], slot="done", value=True, source="self"
            )
            await self.call(
                "set_cell", record=self.steps[i], slot="done_note", value=note, source="self"
            )
        await self.act("My issue", "Running make test-python · 212 tests so far")
        await self.record(
            "My issue",
            "core.note",
            {"title": "size=0 returns [] in sqlite3, and @tkade agreed. Added a case to the test."},
            "url:https://docs.python.org/3/library/sqlite3.html",
        )
        for asked_for, missing, words, instead in [
            (
                "CODEOWNERS parsing",
                "expr",
                "I wanted to say who owns bindings/ from CODEOWNERS.",
                "Wrote 'missing: no CODEOWNERS entry' on the file.",
            ),
            (
                "post the claim comment on #431",
                "write",
                "You asked me to comment on #431 to claim it.",
                "Drafted the comment in the chat for you to post.",
            ),
            (
                "streaming test output",
                "view",
                "I wanted to show make test-python's output as it runs.",
                "Logged the running step as an action line.",
            ),
            (
                "maintainer reply speed",
                "expr",
                "I wanted to rank issues by how fast @tkade replies.",
                "Used 'maintainer active this week' instead.",
            ),
        ]:
            await self.call(
                "report_gap",
                asked_for=asked_for,
                missing=missing,
                words=words,
                did_instead=instead,
                node=self.nodes["My issue"],
            )
        # A guide item written twice: the agent asks you to delete the copy.
        copy = await self.record(
            "Getting started",
            "contrib.guide",
            {
                "title": "Run make test-python",
                "kind": "command",
                "detail": "the whole Python suite, from the repo root",
            },
            f"{REPO}/CONTRIBUTING.md",
        )
        await self.call(
            "request_delete",
            target_type="record",
            target_id=copy,
            reason="A copy of 'Run make test-python' in Getting started.",
            source="self",
        )
        # Two undesigned views: a metric on the root, a table of the candidates.
        await self.widget(
            "lumen",
            "metric",
            "Plan steps done",
            {"query": {"node": self.nodes["My issue"], "shape": "contrib.plan_step"}},
            {"done": "done"},
            x=460,
            y=60,
            w=240,
            h=120,
        )
        await self.widget(
            "Candidate issues",
            "table",
            "All five, by rank",
            {
                "query": {
                    "node": self.nodes["Candidate issues"],
                    "shape": "contrib.issue",
                    "order_by": "rank",
                }
            },
            {"meta": "number", "main": "title", "sub": "why_fits", "badge": "state"},
            x=560,
            y=20,
            w=640,
        )
        self.reached("working")

    async def more(self):
        asked = self.person_says(
            "lumen", "Also map the Node bindings. I might do a second fix there after #431."
        )
        await self.call("wait_for_user", timeout_s=1)
        await self.act(
            "lumen",
            "Read bindings/node/ · 9 files",
            "Checked the outline: no Node bindings",
            source=f"{REPO}/bindings/node",
        )
        await self.say(
            "lumen",
            "That is a new node, so it needs your approval first. Here is the "
            "addition. I won't write anything until you approve it.",
            reply_to=asked,
        )
        out = await self.call(
            "propose_outline",
            kind="addition",
            items=[
                {
                    "title": "Node bindings",
                    "reason": "you asked for it just now, for a second fix after #431.",
                    "contents": "Main files and how each maps to the Rust core · about 9 records",
                    "sources": [f"{REPO}/bindings/node"],
                }
            ],
        )
        self.reached("more")
        self.desk.approve(self.user, out["outline"]["id"], [], {})
        await self.call("wait_for_user", timeout_s=1)
        self.outline_items["Node bindings"] = out["outline"]["items"][0]["id"]
        await self.build_node("Node bindings", 380, 500)
        await self.act("lumen", "Created node Node bindings")
        self.reached("more_approved")

    async def refused_write(self):
        await self.refused("create_node", title="Query planner")
        self.reached("refused")


def play(db: str, stage: str, pace: float, start_delay: float = 0.0) -> int:
    settings = load_settings()
    store = Store(db)
    register_blocks(store)
    run = Run(store, settings, stage, pace)
    with contextlib.suppress(Played):
        anyio.run(run.play, start_delay)
    if stage == "disconnected":
        # The agent was last seen long ago: presence lapses mid-build.
        with store.atomic():
            store._x("UPDATE agent_connections SET last_seen = 1 WHERE id = ?", (run.conn.id,))
    if stage == "no_agent":
        run.connections.remove(run.user, run.conn.id)
    store.close()
    return run.space


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", required=True)
    parser.add_argument("--stages", default="done", help="comma-separated; see the module doc")
    parser.add_argument("--pace", type=float, default=0.0, help="seconds between agent calls")
    parser.add_argument(
        "--start-delay",
        type=float,
        default=0.0,
        help="print the space id, then wait this long before the agent starts (for a recording)",
    )
    args = parser.parse_args()
    out = {}
    for stage in args.stages.split(","):
        if stage not in STAGES:
            raise SystemExit(f"unknown stage {stage!r}; one of {', '.join(STAGES)}")
        started = time.time()
        out[stage] = play(args.db, stage, args.pace, args.start_delay)
        print(f"{stage}: space {out[stage]} ({time.time() - started:.1f} s)", file=sys.stderr)
    print(json.dumps({"visitor": VISITOR, "spaces": out}))


if __name__ == "__main__":
    main()
