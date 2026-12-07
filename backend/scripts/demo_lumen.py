"""A scripted lumen run: the reference case (docs/test-case-lumen.md) played
through Conjury's real MCP tools, offline. It is not an agent: every tool
call and every answer is written out below. It feeds the G3.5 screenshots
and lets you watch a map arrive live in the UI.

    uv run python scripts/demo_lumen.py --db conjury.db --stages file
    uv run python scripts/demo_lumen.py --db conjury.db --stages root --pace 1.5

Each stage in --stages gets its own space, played up to that stage, so one
database can hold every screen's state. It prints {"stage": space id, ...}
as JSON. Stages, in order:
    brief  questions  outline  root  area  contribute  wrapper  file  no_agent
- root: the repo mapped wide and shallow (seven areas in fog), its
  connections and the bird's-eye canvas.
- area: the person entered Python bindings; its parts, connections, stubs
  and canvas (files, call path, material) are mapped lightly.
- contribute: "I want to contribute" at the root; the agent adds an Issues
  widget (right rail) whose tags land on files and map nodes.
- wrapper, file: the person went into Rust wrapper, then cursor.rs.
- no_agent: the file stage with the agent disconnected.
The map, minimap and full map are views of the same data; any stage serves
them. The person's side (answers, approval, entering, chat) is played through
the same desk the REST API uses.
"""

import argparse
import contextlib
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anyio
from mcp import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from conjury.blocks import register_blocks
from conjury.config import load_settings
from conjury.kernel import Store
from conjury.mcp_server import build_server, services

STAGES = [
    "brief",
    "questions",
    "outline",
    "root",
    "area",
    "contribute",
    "wrapper",
    "file",
    "no_agent",
]
VISITOR = "lumen-demo-visitor-000001"
GH = "github:lumen-db/lumen"
BRIEF = (
    "I'm new to lumen. Map it so I can understand how it works. "
    "I know Python well and a bit of Rust."
)
NOW = datetime.now(UTC).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds")


AS_OF = iso(NOW - timedelta(minutes=12))


def ago(**kw) -> str:
    return iso(NOW - timedelta(**kw))


def bars(*recent: int, base: int = 0) -> str:
    """30 days of commit counts, oldest first, ending with `recent`."""
    days = [base + (i * 7 % 3 if base else 0) for i in range(30 - len(recent))]
    return ",".join(str(d) for d in [*days, *recent])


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
        self.n: dict[str, int] = {"lumen": self.space}
        self.r: dict[str, int] = {}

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

    async def person(self):
        """A pause before the person acts, so a watched run reads at human speed."""
        if self.pace:
            await anyio.sleep(self.pace * 4)

    async def record(self, node: str, shape: str, cells: dict, source: str, key=None) -> int:
        out = await self.call(
            "create_record", node=self.n[node], shape=shape, cells=cells, source=source
        )
        rid = out["created"][0]
        if key:
            self.r[key] = rid
        return rid

    async def profile(self, node: str, source: str, **cells):
        cells.setdefault("as_of", AS_OF)
        await self.record(node, "code.profile", cells, source)

    async def change(self, node: str, when: str, what: str, who: str, kind="commit", sha=None):
        cells = {"when": when, "what": what, "who": who, "kind": kind, "as_of": AS_OF}
        if sha:
            cells["sha"] = sha
        await self.record(node, "code.change", cells, GH)

    async def child(self, parent: str, title: str, kind: str, explored="light") -> int:
        out = await self.call(
            "create_node", parent=self.n[parent], title=title, kind=kind, explored=explored
        )
        self.n[title] = out["created"][0]
        return self.n[title]

    def end(self, name: str) -> dict:
        if name in self.n:
            return {"type": "node", "id": self.n[name]}
        return {"type": "record", "id": self.r[name]}

    async def connect(self, kind: str, a: str, b: str, label: str | None, source: str = GH):
        args = {"kind": kind, "from_end": self.end(a), "to_end": self.end(b), "source": source}
        if label:
            args["label"] = label
        await self.call("link", **args)

    async def section(self, node: str, title: str, size: str, *items) -> int:
        out = await self.call("create_section", node=self.n[node], title=title, size=size)
        sid = out["created"][0]
        await self.call(
            "add_to_canvas",
            section=sid,
            items=[
                {"target": self.end(name), **({"view": view} if view else {})}
                for name, view in items
            ],
        )
        return sid

    async def say(self, node: str, text: str, reply_to: int | None = None) -> int:
        args = {"node": self.n[node], "text": text, "source": "self"}
        if reply_to:
            args["reply_to"] = reply_to
        return (await self.call("post_message", **args))["message_id"]

    async def heard(self, kind: str) -> dict:
        for _ in range(4):
            items = (await self.call("wait_for_user", timeout_s=2))["items"]
            found = next((i for i in items if i["type"] == kind), None)
            if found:
                return found
        raise RuntimeError(f"no {kind} item")

    # ---------- the run ----------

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
                await self.questions()
                await self.outline()
                await self.root()
                await self.area()
                await self.contribute()
                await self.wrapper()
                await self.file()
            except Played:
                return

    async def questions(self):
        q = await self.call(
            "ask_questions",
            questions=[
                {
                    "text": "Go deep into the bindings first, since you know Python?",
                    "why": "lumen is mostly Rust; the Python bindings are where you can read most.",
                    "choices": ["Yes, the bindings first", "No, the core first"],
                }
            ],
        )
        self.reached("questions")
        await self.person()
        self.desk.answer(self.user, q["question_ids"][0], "Yes, the bindings first")
        await self.heard("answer")

    async def outline(self):
        areas = [
            ("Storage engine", "pages, WAL and compaction: where data lives.", "storage"),
            ("Query layer", "parser, planner and executor: every query passes here.", "query"),
            (
                "Python bindings",
                "you know Python; the bindings first, as you said.",
                "bindings/python",
            ),
            ("Node bindings", "the same core for Node; to compare.", "bindings/node"),
            ("Go bindings", "the same core for Go; to compare.", "bindings/go"),
            ("Docs", "the user guide and the API reference.", "docs"),
            ("Tooling and CI", "how lumen is built and tested.", ".github"),
        ]
        out = await self.call(
            "propose_outline",
            kind="initial",
            items=[
                {
                    "title": "lumen",
                    "root": True,
                    "reason": "what lumen is, how the areas fit together, how to build it.",
                    "sources": [f"{GH}/README.md"],
                },
                *[
                    {
                        "title": t,
                        "reason": why,
                        "contents": "lightly: names, counts and connections; deeper when you go in",
                        "sources": [f"{GH}/{path}"],
                    }
                    for t, why, path in areas
                ],
            ],
            left_out=[
                {"title": "Benchmarks", "reason": "not needed to understand how it works."},
                {"title": "Releases", "reason": "ask for it if you want the history."},
            ],
        )
        self.items = {i["title"]: i["id"] for i in out["outline"]["items"]}
        self.reached("outline")
        await self.person()
        self.desk.approve(self.user, out["outline"]["id"], [], {})
        await self.heard("outline_decision")

    async def root(self):
        await self.call("set_node", node=self.space, kind="code.repo")
        await self.profile(
            "lumen",
            f"{GH}/README.md",
            short="lumen",
            summary="An embedded SQL database in Rust, with Python, Node and Go bindings "
            "· the whole repo from above",
            count=214,
            count_unit="files",
            language="Rust",
            activity=bars(4, 2, 6, 3, 5, base=2),
            commits_30d=71,
        )
        await self.record(
            "lumen",
            "code.repository",
            {
                "name": "What lumen is",
                "url": "https://github.com/lumen-db/lumen",
                "lines": "lumen is an embedded SQL database: a library you link into your "
                "program, with no server. The core is Rust; Python, Node and Go call it "
                "through thin bindings.",
                "facts": "Rust\n214 files\n7 areas\nv0.8.1\nCI passing\nMIT",
                "as_of": AS_OF,
            },
            f"{GH}/README.md",
            key="repo",
        )
        areas = {
            "Storage engine": dict(short="Storage", count=61, activity=bars(3, 1, 4, base=1)),
            "Query layer": dict(
                short="Query",
                count=48,
                activity=bars(2, 5, 3, 4, base=1),
                changed=True,
                change_note="3 files since Tue",
            ),
            "Python bindings": dict(
                short="Python",
                summary="PyO3 wrapper that turns lumen's Rust core into a Python package "
                "· 23 files, 4 parts",
                count=23,
                activity=bars(1, 0, 2, 1),
                changed=True,
                change_note="cursor.rs",
            ),
            "Node bindings": dict(short="Node", count=19, activity=bars(0, 1)),
            "Go bindings": dict(short="Go", count=17, activity=bars(1)),
            "Docs": dict(short="Docs", count=31, activity=bars(0, 2, 1)),
            "Tooling and CI": dict(
                short="CI", count=15, activity=bars(1, 0, 1), changed=True, change_note="CI config"
            ),
        }
        for title, profile in areas.items():
            out = await self.call(
                "create_node", outline_item=self.items[title], kind="code.area", explored="light"
            )
            self.n[title] = out["created"][0]
            await self.profile(title, GH, count_unit="files", **profile)
        await self.change(
            "Query layer", ago(days=2), "planner: push filters down", "@ochen", sha="5a1e0b2"
        )
        await self.change(
            "Python bindings", ago(days=1), "@tkade changed cursor.rs", "@tkade", sha="9f2c1d4"
        )
        await self.change(
            "Python bindings", ago(days=3), "PR #402 merged: fetchall", "@jlin", kind="pr"
        )
        await self.change(
            "Storage engine", ago(days=5), "wal: fsync batching", "@mira", sha="77b0e19"
        )
        await self.change(
            "Tooling and CI", ago(days=1), "ci: cache maturin builds", "@tkade", sha="c0ffee1"
        )
        # Connections at the root.
        await self.connect("code.calls", "Python bindings", "Query layer", "execute(sql)")
        await self.connect("code.calls", "Node bindings", "Query layer", "execute(sql)")
        await self.connect("code.calls", "Go bindings", "Query layer", "calls the C API")
        await self.connect(
            "code.reads_writes", "Query layer", "Storage engine", "reads / writes pages"
        )
        await self.connect("code.builds", "Tooling and CI", "Query layer", "builds and tests")
        # The bird's-eye canvas.
        await self.record(
            "lumen",
            "code.flow",
            {
                "title": "How a query travels",
                "steps": "a program using lumen\nBindings\nQuery layer\nStorage engine\none file on disk",
                "outside_first": True,
                "outside_last": True,
            },
            f"{GH}/docs/architecture.md",
            key="flow",
        )
        for cmd, why in (
            ("cargo build --release", "the Rust core"),
            ("maturin develop", "the Python bindings, into your venv"),
            ("make test", "every test"),
            ("python examples/quickstart.py", "a first query"),
        ):
            await self.record(
                "lumen",
                "code.guide",
                {"title": cmd, "kind": "command", "detail": why},
                f"{GH}/README.md",
                key=cmd,
            )
        await self.record(
            "lumen",
            "code.excerpt",
            {
                "title": "Contributing",
                "text": "Sign commits with -s. Run make test-python for binding changes. "
                "One issue per PR. Comment on an issue before starting work on it.",
                "path": "CONTRIBUTING.md",
            },
            f"{GH}/CONTRIBUTING.md",
            key="contributing",
        )
        await self.section("lumen", "What lumen is", "s", ("repo", None))
        await self.section("lumen", "How a query travels", "m", ("flow", None))
        await self.section(
            "lumen",
            "Build and run",
            "m",
            *[(c, None) for c in ("cargo build --release", "maturin develop", "make test")],
            ("python examples/quickstart.py", None),
        )
        await self.section(
            "lumen",
            "Around the code",
            "m",
            ("Docs", "node"),
            ("Tooling and CI", "node"),
            ("contributing", None),
        )
        await self.say(
            "lumen",
            "lumen is mapped from above: seven areas, how a query travels through them, and how "
            "to build it. Go into any area and I'll map its next layer.",
        )
        self.reached("root")

    async def area(self):
        await self.person()
        self.desk.enter(self.user, self.n["Python bindings"])
        await self.heard("entered")
        py = "Python bindings"
        src = f"{GH}/bindings/python"
        for title, short, count, unit, bars_ in (
            ("Python API", "API", 2, "files", bars(0, 1)),
            ("Rust wrapper", "Wrapper", 3, "files", bars(1, 0, 2)),
            ("Tests", "Tests", 1, "file", bars(0, 0, 1)),
            ("Build", "Build", 1, "file", bars(0)),
        ):
            await self.child(py, title, "code.part")
            await self.profile(
                title, src, short=short, count=count, count_unit=unit, activity=bars_
            )
        await self.change(
            "Rust wrapper", ago(days=1), "@tkade changed cursor.rs", "@tkade", sha="9f2c1d4"
        )
        await self.change("Rust wrapper", ago(days=3), "PR #402 merged", "@jlin", kind="pr")
        await self.change("Tests", ago(days=3), "test_fetchall added", "@jlin", sha="402aa10")
        # Files, as code references in their parts (file nodes come when you go in).
        files = {
            "__init__.py": ("Python API", "lumen/__init__.py", "py", "connect() and the module"),
            "cursor.pyi": ("Python API", "lumen/cursor.pyi", "pyi", "the Cursor signature"),
            "connection.rs": ("Rust wrapper", "src/connection.rs", "rs", "Connection, PyO3"),
            "cursor.rs (ref)": ("Rust wrapper", "src/cursor.rs", "rs", "Cursor, PyO3"),
            "test_cursor.py": ("Tests", "tests/python/test_cursor.py", "py", "cursor tests"),
            "pyproject.toml": ("Build", "pyproject.toml", "toml", "maturin build"),
        }
        for key, (part, path, kind, role) in files.items():
            name = key.removesuffix(" (ref)")
            cells = {"path": f"bindings/python/{path}", "name": name, "kind": kind, "role": role}
            if key == "cursor.rs (ref)":
                cells |= {"changed_on_main": True, "change_note": "changed yesterday"}
            await self.record(part, "code.code_reference", cells, f"{src}/{path}", key=key)
        await self.record(
            "lumen",
            "code.outside",
            {"title": "a program using lumen", "detail": "import lumen"},
            f"{GH}/examples/quickstart.py",
            key="program",
        )
        # Connections in this layer, and leaving it.
        await self.connect("code.calls", "Python API", "Rust wrapper", "calls (PyO3)")
        await self.connect("code.checks", "Tests", "Python API", None)
        await self.connect("code.builds", "Build", "Rust wrapper", "compiles (maturin)")
        await self.connect("code.calls", "Rust wrapper", "Query layer", "next_rows(n)")
        await self.connect("code.calls", "program", "Python API", "import lumen")
        # The call path between files on the canvas.
        await self.connect("code.calls", "program", "__init__.py", "import lumen")
        await self.connect("code.uses", "__init__.py", "cursor.pyi", None)
        await self.connect("code.calls", "cursor.pyi", "cursor.rs (ref)", "PyO3")
        await self.connect("code.creates", "connection.rs", "cursor.rs (ref)", None)
        await self.connect("code.checks", "test_cursor.py", "cursor.pyi", None)
        # Material.
        await self.record(
            py,
            "code.excerpt",
            {
                "title": "README",
                "text": "lumen's Python package follows PEP 249 (DB-API 2.0): connect(), "
                "cursors, execute(), fetchone(), fetchmany(size), fetchall().",
                "path": "bindings/python/README.md",
            },
            f"{src}/README.md",
            key="readme",
        )
        await self.record(
            py,
            "code.excerpt",
            {
                "title": "CONTRIBUTING",
                "text": "Binding changes need make test-python. Add a test next to "
                "tests/python/test_cursor.py for cursor changes.",
                "path": "CONTRIBUTING.md",
            },
            f"{GH}/CONTRIBUTING.md",
            key="contrib_py",
        )
        await self.section(
            py,
            "Python API",
            "m",
            ("program", None),
            ("__init__.py", "file"),
            ("cursor.pyi", "file"),
        )
        await self.section(
            py, "Rust wrapper", "m", ("cursor.rs (ref)", "file"), ("connection.rs", "file")
        )
        await self.section(py, "Tests", "s", ("test_cursor.py", "file"))
        await self.section(py, "Build", "s", ("pyproject.toml", "file"))
        await self.section(py, "Calls", "s", ("Query layer", "stub"))
        await self.section(py, "Material", "m", ("readme", None), ("contrib_py", None))
        await self.call("set_node", node=self.n[py], explored="mapped")
        await self.say(
            py,
            "Python bindings: four parts. Calls go from the Python API through the PyO3 wrapper to the Query layer.",
        )
        self.reached("area")

    async def contribute(self):
        await self.person()
        asked = self.desk.send_message(self.user, self.space, "I want to contribute")["message_id"]
        await self.heard("message")
        issues = [
            ("Python bindings", 431, "fetchmany ignores size", "cursor.rs (ref)"),
            ("Python bindings", 440, "cursor.pyi: fetchmany size is not Optional", "cursor.pyi"),
            ("Python bindings", 436, "connection.rs: close() twice raises", "connection.rs"),
            ("Python bindings", 444, "test_cursor.py: no test for arraysize", "test_cursor.py"),
            ("Python bindings", 447, "Cursor.description is empty before execute", None),
            ("Python bindings", 449, "rowcount is -1 after executemany", None),
            ("Docs", 452, "Quickstart: typo in connect()", None),
            ("Docs", 455, "API reference: fetchmany is missing", None),
            ("Docs", 456, "Explain WAL mode", None),
            ("Docs", 458, "Python install page is out of date", None),
            ("Node bindings", 461, "Node: types for Cursor", None),
        ]
        for area, number, title, file in issues:
            cells = {
                "number": number,
                "title": title,
                "state": "open",
                "labels": "good first issue",
                "url": f"https://github.com/lumen-db/lumen/issues/{number}",
            }
            if number == 431:
                cells |= {
                    "byline": "#431 · opened 5 d ago by @mira",
                    "summary": "fetchmany(2) returns 100 rows.",
                    "maintainer": "@tkade",
                    "maintainer_reply": "size should win over arraysize, per PEP 249",
                    "why_fits": "Python, one Rust file, about a weekend",
                }
            rid = await self.record(area, "code.issue", cells, f"{GH}#{number}", key=f"#{number}")
            target = self.end(file) if file else self.end(area)
            await self.call(
                "link",
                kind="code.touches",
                from_end={"type": "record", "id": rid},
                to_end=target,
                source=f"{GH}#{number}",
            )
        await self.call(
            "add_widget",
            title="Issues",
            icon="issues",
            view="list",
            binding={
                "query": {
                    "node": self.space,
                    "descendants": True,
                    "shape": "code.issue",
                    "where": {"state": "open"},
                }
            },
            config={"main": "title", "meta": "number"},
            badge="count",
            overlay={"link_kind": "code.touches", "tag": "#{number}", "badge": "{n} issue{s}"},
            in_reply_to=asked,
        )
        await self.say(
            "lumen",
            "I added an Issues widget to the right rail. It shows open issues next to the code "
            "they touch. For Python and a weekend, the best fits are in Python bindings: "
            "6 good first issues. Docs has 4.",
            reply_to=asked,
        )
        self.reached("contribute")

    async def wrapper(self):
        await self.person()
        self.desk.enter(self.user, self.n["Rust wrapper"])
        await self.heard("entered")
        src = f"{GH}/bindings/python/src"
        for title, lines, changed in (
            ("connection.rs", 96, False),
            ("cursor.rs", 212, True),
            ("types.rs", 140, False),
        ):
            await self.child("Rust wrapper", title, "code.file")
            await self.profile(
                title,
                f"{src}/{title}",
                count=lines,
                count_unit="lines",
                changed=changed,
                change_note="yesterday" if changed else None,
                summary="The Python Cursor, written in Rust with PyO3 · 212 lines · fetchone, "
                "fetchmany, fetchall"
                if title == "cursor.rs"
                else None,
            )
        await self.connect("code.creates", "connection.rs", "cursor.rs", "cursor()")
        await self.connect("code.uses", "cursor.rs", "types.rs", "to_py()")
        await self.connect("code.calls", "cursor.rs", "Query layer", "next_rows(n)")
        await self.change(
            "cursor.rs", ago(days=1), "@tkade changed cursor.rs", "@tkade", sha="9f2c1d4"
        )
        await self.change(
            "cursor.rs", ago(days=3), "PR #402 merged: fetchall", "@jlin", kind="pr", sha="402aa10"
        )
        await self.change(
            "cursor.rs", ago(days=40), "cursor: arraysize property", "@mira", sha="1b7e0c3"
        )
        await self.change(
            "cursor.rs", ago(days=95), "cursor: first PyO3 version", "@tkade", sha="0e44a21"
        )
        await self.section(
            "Rust wrapper",
            "Files",
            "m",
            ("connection.rs", "file"),
            ("cursor.rs", "file"),
            ("types.rs", "file"),
        )
        await self.call("set_node", node=self.n["Rust wrapper"], explored="mapped")
        self.reached("wrapper")

    async def file(self):
        await self.person()
        self.desk.enter(self.user, self.n["cursor.rs"])
        await self.heard("entered")
        src = f"{GH}/bindings/python/src/cursor.rs"
        for title in (
            "struct Cursor",
            "fn fetchone",
            "fn fetchmany",
            "fn next_batch",
            "fn fetchall",
        ):
            await self.child("cursor.rs", title, "code.item", explored="mapped")
        await self.profile("fn fetchall", src, changed=True, change_note="yesterday")
        for caller in ("fn fetchone", "fn fetchmany", "fn fetchall"):
            await self.connect("code.calls", caller, "fn next_batch", "calls", src)
        await self.connect("code.uses", "fn fetchmany", "struct Cursor", "reads arraysize", src)
        await self.connect("code.calls", "fn next_batch", "Query layer", "next_rows(n)", src)
        await self.connect("code.calls", "cursor.pyi", "fn fetchmany", "fetchmany()", src)
        code = "\n".join(
            [
                "    /// Fetch the next set of rows (PEP 249).",
                "    #[pyo3(signature = (size=None))]",
                "    fn fetchmany(&mut self, py: Python<'_>, size: Option<usize>)",
                "        -> PyResult<Vec<PyObject>> {",
                "        let mut rows = Vec::new();",
                "        let n = self.arraysize;",
                "        while rows.len() < n {",
                "            match self.next_batch(py)? {",
                "                Some(batch) => rows.extend(batch),",
                "                None => break,",
                "            }",
                "        }",
                "        rows.truncate(n);",
                "        Ok(rows)",
                "    }",
            ]
        )
        await self.record(
            "cursor.rs",
            "code.code_reference",
            {
                "path": "bindings/python/src/cursor.rs",
                "name": "cursor.rs",
                "symbol": "Cursor::fetchmany",
                "excerpt": code,
                "excerpt_start": 136,
                "hot_line": 141,
                "line": 138,
                "kind": "rs",
            },
            src,
            key="code",
        )
        await self.record(
            "cursor.rs",
            "code.code_reference",
            {
                "path": "bindings/python/lumen/cursor.pyi",
                "name": "cursor.pyi",
                "line": 41,
                "excerpt": "def fetchmany(self, size: int | None = None) -> list[Row]: ...",
                "excerpt_start": 41,
                "kind": "pyi",
            },
            f"{GH}/bindings/python/lumen/cursor.pyi",
            key="signature",
        )
        await self.record(
            "cursor.rs",
            "code.outside",
            {"title": "a program using lumen", "detail": "rows = cur.fetchmany(2)"},
            f"{GH}/examples/quickstart.py",
            key="caller",
        )
        await self.connect("code.calls", "caller", "signature", "fetchmany(2)")
        await self.connect("code.calls", "signature", "code", "PyO3")
        await self.connect("code.checks", "test_cursor.py", "code", "checks only the default size")
        await self.connect("code.calls", "code", "Query layer", "Executor::next_rows")
        await self.section("cursor.rs", "cursor.rs · lines 136–150", "l", ("code", "code"))
        await self.section("cursor.rs", "Called from", "m", ("signature", "card"), ("caller", None))
        await self.section("cursor.rs", "Checked by", "s", ("test_cursor.py", "file"))
        await self.section("cursor.rs", "Calls", "s", ("Query layer", "stub"))
        await self.call("set_node", node=self.n["cursor.rs"], explored="mapped")
        self.reached("file")


def play(db: str, stage: str, pace: float, start_delay: float = 0.0) -> int:
    settings = load_settings()
    store = Store(db)
    register_blocks(store)
    target = "file" if stage == "no_agent" else stage
    run = Run(store, settings, target, pace)
    with contextlib.suppress(Played):
        anyio.run(run.play, start_delay)
    if stage == "no_agent":
        run.connections.remove(run.user, run.conn.id)
    store.close()
    return run.space


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", required=True)
    parser.add_argument("--stages", default="file", help="comma-separated; see the module doc")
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
