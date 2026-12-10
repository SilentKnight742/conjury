"""A scripted lumen run: the reference case (docs/test-case-lumen.md) played
through Conjury's real MCP tools, offline. It is not an agent: every tool
call and every answer is written out below. Every space is composed only
from the blocks in docs/design/blocks.md, so the G3.5 screenshots come from
the real API, never from hand-built screens.

    uv run python scripts/demo_lumen.py --db conjury.db --stages area
    uv run python scripts/demo_lumen.py --db conjury.db --stages root --pace 1.5

Each stage in --stages gets its own space, played up to that stage, so one
database can hold every screen's state. It prints {"stage": space id, ...}
as JSON. Stages, in order:
    brief  questions  outline  root  area  empty  contribute  placed  explain  wrapper
    working  no_agent
- root: the repo mapped wide and shallow (seven areas, Go bindings and the
  others in fog), the bird's-eye canvas: landing card, MAP, how a query
  travels, files at the top, build and run, releases, explanations, people
  and your notes.
- area: you went into Python bindings; its four parts as node cards beside
  what they touch, its files, how a call travels, explanations, recent
  changes, material, the PEP 249 tracker and your notes.
- empty: Python bindings has an Examples part with nothing in it.
- contribute: "I want to contribute" at the root; the agent adds an Issues
  widget (right rail) whose tags land on files and map nodes.
- placed: you placed the good first issues on the root; the agent added a CI
  widget, which you placed too.
- explain: in Python bindings, the Explainer opens cursor.rs as a temporary
  section with marks; a widget built in the chat (open PRs on cursor.rs);
  a request no tested block can do ("Not possible yet").
- wrapper: you went into Rust wrapper; its files are file nodes now.
- working: after area, the agent adds explanations to Python bindings, then
  maps Rust wrapper. Play it with --pace and --start-delay to watch it live
  (the live line, Follow).
- no_agent: the area stage with the agent disconnected.
The person's side (answers, approval, entering, notes) is played through the
same desk and kernel the REST API uses.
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

from conjury import layers
from conjury.blocks import register_blocks
from conjury.config import load_settings
from conjury.kernel import Store
from conjury.kernel import ops as O
from conjury.mcp_server import build_server, services

STAGES = [
    "brief",
    "questions",
    "outline",
    "root",
    "area",
    "empty",
    "contribute",
    "placed",
    "explain",
    "wrapper",
    "working",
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
        self.profiles: dict[str, int] = {}
        # --pace applies from the start, except for "working": only once the
        # agent starts working (so the map arrives at once, then you watch).
        self.pacing = stage != "working"
        self.start_delay = 0.0
        # Record id -> its placement on a canvas (what a message refers to).
        self.pl: dict[int, int] = {}

    # ---------- helpers ----------

    def reached(self, stage: str):
        if stage == self.stage:
            raise Played()

    async def call(self, tool: str, **args) -> dict:
        result = await self.client.call_tool(tool, args)
        if result.is_error:
            raise RuntimeError(f"{tool}: {result.content[0].text}")
        if self.pace and self.pacing:
            await anyio.sleep(self.pace)
        return result.structured_content

    async def person(self):
        """A pause before the person acts, so a watched run reads at human speed."""
        if self.pace and self.pacing:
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
        """A node's profile: made once, then its cells are set."""
        cells.setdefault("as_of", AS_OF)
        if node not in self.profiles:
            self.profiles[node] = await self.record(node, "code.profile", cells, source)
            return
        for slot, value in cells.items():
            await self.call(
                "set_cell", record=self.profiles[node], slot=slot, value=value, source=source
            )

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

    async def section(
        self, node: str, title: str, sub: str, width: int, columns: int, after: int | None = None
    ) -> int:
        args = {"node": self.n[node], "title": title, "sub": sub, "width": width}
        args["columns"] = columns
        if after:
            args["after"] = after
        return (await self.call("create_section", **args))["created"][0]

    async def place(self, section: int, record: int, made_by: str | None = None) -> int:
        item: dict = {"target": {"type": "record", "id": record}}
        if made_by:
            item["made_by"] = made_by
        out = await self.call("add_to_canvas", section=section, items=[item])
        self.pl[record] = out["created"][0]
        return self.pl[record]

    async def explanation(self, node: str, question: str, answer: str) -> int:
        return await self.record(
            node, "code.explanation", {"question": question, "answer": answer}, "self"
        )

    async def notes(self, node: str, after: int, *texts: str):
        """The person's own notes: a Notes section they made, last on the canvas."""
        await self.person()
        ops = [
            O.CreateSection(
                op="create_section",
                ref="s",
                canvas=self.n[node],
                title="Notes",
                sub="yours",
                width=760,
                columns=2,
                after=after,
            )
        ]
        for i, text in enumerate(texts):
            ops.append(
                O.CreateRecord(
                    op="create_record",
                    ref=f"n{i}",
                    node=self.n[node],
                    shape="code.note",
                    cells={"title": text},
                )
            )
            ops.append(
                O.Place(
                    op="place",
                    canvas=self.n[node],
                    target=O.Endpoint(type="record", id=f"$n{i}"),
                    section_id="$s",
                )
            )
        self.store.apply(self.user, self.space, ops)

    async def say(
        self, node: str, text: str, reply_to: int | None = None, refs=None, widget=None, gap=None
    ) -> int:
        args = {"node": self.n[node], "text": text, "source": "self"}
        if reply_to:
            args["reply_to"] = reply_to
        for k, v in (("refs", refs), ("widget", widget), ("gap", gap)):
            if v:
                args[k] = v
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
        self.start_delay = start_delay
        if start_delay and self.stage != "working":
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
                if self.stage == "working":
                    await self.working()
                await self.empty()
                await self.contribute()
                await self.placed()
                await self.explain()
                await self.wrapper()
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
            summary="An embedded SQL database in Rust, with Python, Node and Go bindings.",
            purpose="An embedded SQL database written in Rust. A program opens one file and "
            "runs SQL on it, with no server. Python, Node and Go use it through bindings.",
            core_idea="A query arrives as SQL, becomes a plan, and reads 4 KB pages from one "
            "file. Each area on the MAP is a step of that trip, or a way in.",
            how_used="Pick an area on the MAP to go into its canvas. Around it is what you and "
            "your widgets gathered about the whole project.",
            count=214,
            count_unit="files",
            language="Rust",
            activity=bars(4, 2, 6, 3, 5, base=2),
            commits_30d=71,
        )
        areas = {
            "Python bindings": dict(
                short="Python",
                summary="PyO3 wrapper that turns lumen's Rust core into a Python package.",
                count=9,
                activity=bars(1, 0, 2, 1),
                changed=True,
                change_note="cursor.rs",
            ),
            "Node bindings": dict(short="Node", count=19, activity=bars(0, 1)),
            "Go bindings": dict(
                short="Go",
                count=14,
                activity=bars(1),
                purpose="Not read yet. Conjury has the file list from your fork but hasn't "
                "read the code, so the sections below are only outlines.",
                core_idea="Reading builds this canvas: how a call travels, the files, what "
                "each one does. Nothing is changed in your fork.",
                how_used="Read it to work here; you can keep working elsewhere meanwhile.",
            ),
            "Query layer": dict(
                short="Query",
                count=58,
                activity=bars(2, 5, 3, 4, base=1),
                changed=True,
                change_note="3 files",
            ),
            "Storage engine": dict(
                short="Storage",
                count=71,
                activity=bars(3, 1, 4, base=1),
                failing="fuzz crash · pager",
            ),
            "Docs": dict(short="Docs", count=40, count_unit="pages", activity=bars(0, 2, 1)),
            "Tooling and CI": dict(
                short="CI", count=12, activity=bars(1, 0, 1), failing="fuzz job failing"
            ),
        }
        for title, profile in areas.items():
            out = await self.call(
                "create_node", outline_item=self.items[title], kind="code.area", explored="light"
            )
            self.n[title] = out["created"][0]
            profile.setdefault("count_unit", "files")
            await self.profile(title, GH, **profile)
        await self.change(
            "Query layer", ago(days=2), "planner: push filters down", "@ochen", sha="5a1e0b2"
        )
        await self.change(
            "Python bindings",
            ago(days=1),
            "cursor.rs: fetchone returns None",
            "@tkade",
            sha="9f2c1d4",
        )
        # Connections at the root (drawn on the MAP).
        await self.connect("code.calls", "Python bindings", "Query layer", "execute(sql)")
        await self.connect("code.calls", "Node bindings", "Query layer", "execute(sql)")
        await self.connect("code.calls", "Go bindings", "Query layer", "calls the C API")
        await self.connect(
            "code.reads_writes", "Query layer", "Storage engine", "reads / writes pages"
        )
        await self.connect("code.builds", "Tooling and CI", "Query layer", "builds and tests")

        # What lumen is: Overview and Explainer.
        what = await self.section("lumen", "What lumen is", "Overview and Explainer", 820, 2)
        await self.place(
            what,
            await self.explanation(
                "lumen",
                "lumen in one line",
                "An embedded SQL database in Rust: one file, no server process, bindings for "
                "three languages.",
            ),
            made_by="Explainer · from README.md",
        )
        await self.place(
            what,
            await self.record(
                "lumen",
                "code.snippet",
                {
                    "title": "a program using lumen",
                    "code": 'import lumen\ndb = lumen.open("app.db")\n'
                    'cur = db.execute("SELECT * FROM t")\nrows = cur.fetchmany(2)',
                    "path": "examples/quickstart.py",
                    "start_line": 1,
                },
                f"{GH}/examples/quickstart.py",
            ),
        )
        await self.place(
            what,
            await self.record(
                "lumen",
                "code.list",
                {
                    "title": "At a glance",
                    "rows": "Language · Rust 1.78\nLicense · Apache-2.0\nStars · 4.1k\n"
                    "Latest · v0.8.3\nContributors · 61\nBindings · Py, Node, Go",
                },
                f"{GH}/README.md",
            ),
            made_by="Overview · README.md, Cargo.toml",
        )
        await self.place(
            what,
            await self.record(
                "lumen",
                "code.list",
                {
                    "title": "Used by",
                    "rows": "notes-sync · desktop app\nferrite · CLI\nshelf · offline web app",
                },
                f"{GH}/network/dependents",
            ),
            made_by="Overview · GitHub dependents",
        )

        # How a query travels: one row of steps.
        travels = await self.section(
            "lumen", "How a query travels", "Explainer · how the areas fit", 1200, 5
        )
        for i, (title, line, where) in enumerate(
            [
                (
                    "SQL comes in",
                    "A binding hands your SQL string to the query layer.",
                    "bindings/*",
                ),
                ("Parsed", "The parser turns the text into a syntax tree.", "parser.rs"),
                ("Planned", "The planner picks indexes and the join order.", "planner.rs"),
                (
                    "Executed",
                    "The executor pulls rows in batches with next_rows(n).",
                    "executor.rs",
                ),
                ("Pages read", "Storage reads 4 KB pages from the one file.", "pager.rs"),
            ],
            start=1,
        ):
            step = await self.record(
                "lumen",
                "code.step",
                {"number": i, "title": title, "description": line, "where": where},
                f"{GH}/docs/architecture.md",
            )
            await self.place(travels, step, made_by=f"Explainer · {where}")

        # The MAP: the areas and how they connect.
        the_map = await self.section(
            "lumen",
            "MAP",
            "7 areas of lumen · click one to go into its canvas",
            1100,
            1,
            after=travels,
        )
        await self.call(
            "add_to_canvas",
            section=the_map,
            items=[{"target": {"type": "node", "id": self.space}, "block": "map"}],
        )

        # Files at the top.
        top = await self.section(
            "lumen", "Files at the top", "Files · repository root", 820, 2, after=what
        )
        for name, kind, role, extra in (
            ("README.md", "md", "what lumen is, install, first query", {}),
            ("CONTRIBUTING.md", "md", "tests to run, sign-off, review", {}),
            ("Cargo.toml", "toml", "the Rust workspace: 6 crates", {}),
            ("Makefile", "make", "build, test, docs, wheels", {}),
            ("CHANGELOG.md", "md", "v0.8.3 and the v0.9 draft", {}),
            ("LICENSE", "txt", "Apache-2.0", {}),
            (
                ".github/workflows/ci.yml",
                "yml",
                "7 jobs, nightly fuzz",
                {"changed_on_main": True, "change_note": "Tue"},
            ),
        ):
            await self.place(
                top,
                await self.record(
                    "lumen",
                    "code.code_reference",
                    {"path": name, "name": name, "kind": kind, "role": role, **extra},
                    f"{GH}/{name}",
                ),
            )

        # Build and run: commands from the Makefile.
        build = await self.section(
            "lumen", "Build and run", "Files · from the Makefile", 820, 2, after=top
        )
        for title, cmd in (
            ("Build everything", "cargo build --workspace"),
            ("Run all tests", "make test"),
            ("Python bindings only", "make test-python"),
            ("Docs site", "make docs-serve"),
        ):
            await self.place(
                build,
                await self.record(
                    "lumen",
                    "code.guide",
                    {"title": title, "kind": "command", "detail": cmd},
                    f"{GH}/Makefile",
                ),
            )
        await self.place(
            build,
            await self.record(
                "lumen",
                "code.list",
                {
                    "title": "Other make targets",
                    "rows": "bench · criterion\nfuzz · cargo-fuzz\nlint · clippy + ruff\n"
                    "wheels · maturin",
                },
                f"{GH}/Makefile",
            ),
            made_by="Files · from the Makefile",
        )

        # Releases.
        releases = await self.section(
            "lumen", "Releases", "Release tracker · v0.9", 560, 1, after=the_map
        )
        await self.place(
            releases,
            await self.record(
                "lumen",
                "code.tracker",
                {
                    "title": "v0.9 milestone",
                    "progress": 0.7,
                    "meta": "7 of 10",
                    "rows": "WAL checkpoints · done\nplanner cost model · done\n"
                    "fetchmany size (#431) · open\npager fuzz crash (#445) · blocked\n"
                    "Windows ARM wheels · open",
                },
                f"{GH}/milestone/9",
            ),
            made_by="Release tracker · v0.9 milestone",
        )
        await self.place(
            releases,
            await self.record(
                "lumen",
                "code.list",
                {
                    "title": "Changelog draft",
                    "rows": "Added · WAL checkpoints\nChanged · planner costs\n"
                    "Fixed · fetchall (#402)\nFixed · Go close (#418)",
                },
                f"{GH}/CHANGELOG.md",
            ),
            made_by="Release tracker · CHANGELOG.md",
        )
        await self.place(
            releases,
            await self.explanation(
                "lumen",
                "When is v0.9?",
                "Friday 18 December. @tkade cuts it; the merge freeze is Wednesday.",
            ),
            made_by="Explainer · asked yesterday",
        )

        # Explanations you asked for.
        expl = await self.section("lumen", "Explanations", "Explainer · asked by you", 820, 2)
        for q, a, when in (
            (
                "What is a cursor?",
                "It walks the result of a query. fetchone gives one row, fetchmany(n) gives "
                "n, fetchall gives the rest.",
                "2 d ago",
            ),
            (
                "Why one file?",
                "Tables, indexes and the log live in one file of 4 KB pages, like SQLite. "
                "Copying the file copies the database.",
                "2 d ago",
            ),
            (
                "What does the planner decide?",
                "Which index to use and in what order to join tables. Its costs come from "
                "table statistics.",
                "yesterday",
            ),
            (
                "What is WAL?",
                "Write-ahead logging: changes go to a log first, so readers are never "
                "blocked by a writer.",
                "yesterday",
            ),
        ):
            await self.place(
                expl, await self.explanation("lumen", q, a), made_by=f"Explainer · asked {when}"
            )

        # People.
        people = await self.section(
            "lumen", "People", "Overview · maintainers", 1100, 3, after=expl
        )
        for handle, role in (
            ("@tkade", "Lead. Storage, Python, releases."),
            ("@jlin", "Query layer and the planner."),
            ("@okafor", "Go and Node bindings, CI."),
        ):
            await self.place(
                people,
                await self.record(
                    "lumen", "code.person", {"handle": handle, "role": role}, f"{GH}/CODEOWNERS"
                ),
                made_by="Overview · CODEOWNERS",
            )
        await self.notes(
            "lumen",
            people,
            "Start with Python: it's the only binding I use.",
            "Ask @tkade before touching pager.rs (fuzz crash).",
            "v0.9 freeze is Wednesday. Aim to land #431 before then.",
            "Read the PEP 249 part about fetchmany.",
        )
        await self.say(
            "lumen",
            "lumen is mapped from above: seven areas on the MAP, how a query travels through "
            "them, and how to build it. Go into any area and I'll map its next layer.",
        )
        self.reached("root")

    async def area(self):
        await self.person()
        py = "Python bindings"
        self.desk.enter(self.user, self.n[py])
        await self.heard("entered")
        src = f"{GH}/bindings/python"
        await self.profile(
            py,
            src,
            purpose="Lets Python programs use lumen: import lumen, open a file, run SQL, read "
            "rows. It follows PEP 249, Python's standard database API.",
            core_idea="A thin Rust layer built with PyO3 wraps lumen's Cursor and Connection, "
            "so Python sees ordinary objects. Most behaviour lives in cursor.rs.",
            how_used="Read How a call travels first. Go into Rust wrapper to change behaviour "
            "and Tests to check it. #431 is a good first fix.",
        )
        parts = {
            "Python API": dict(short="API", count=3, activity=bars(0, 1)),
            "Rust wrapper": dict(
                short="Wrapper",
                count=3,
                activity=bars(1, 0, 2),
                changed=True,
                change_note="cursor.rs",
            ),
            "Tests": dict(short="Tests", count=2, activity=bars(0, 0, 1), watch="3.13 · 1 flaky"),
            "Build": dict(
                short="Build",
                count=1,
                count_unit="file",
                activity=bars(0),
                failing="windows wheels failing",
            ),
        }
        for title, profile in parts.items():
            await self.child(py, title, "code.part")
            profile.setdefault("count_unit", "files")
            await self.profile(title, src, **profile)
        await self.connect("code.checks", "Tests", "Python API", "uses")
        await self.connect("code.calls", "Python API", "Rust wrapper", "PyO3")
        await self.connect("code.builds", "Build", "Rust wrapper", "builds")
        await self.connect("code.calls", "Rust wrapper", "Query layer", "next_rows(n)")

        # Files: what each part holds, read from GitHub (file nodes come when you go in).
        files = await self.section(py, "Files", "Files widget · 9 files", 1100, 3)
        for part, path, kind, role, extra in (
            ("Python API", "lumen/__init__.py", "py", "the package entry point", {}),
            (
                "Python API",
                "lumen/cursor.pyi",
                "pyi",
                "types for Cursor",
                {
                    "excerpt": "class Cursor:\n    arraysize: int\n"
                    "    def fetchone(self) -> Row | None: ...\n"
                    "    def fetchmany(self, size: int | None = None) -> list[Row]: ...\n"
                    "    def fetchall(self) -> list[Row]: ...",
                    "excerpt_start": 38,
                    "hot_lines": "41",
                },
            ),
            ("Python API", "lumen/connection.pyi", "pyi", "types for Connection", {}),
            (
                "Rust wrapper",
                "src/lib.rs",
                "rs",
                "PyO3 module setup",
                {
                    "excerpt": "#[pymodule]\nfn lumen(m: &Bound<'_, PyModule>) -> PyResult<()> {\n"
                    "    m.add_class::<Connection>()?;\n    m.add_class::<Cursor>()?;\n"
                    "    Ok(())\n}",
                    "excerpt_start": 12,
                    "hot_lines": "15",
                },
            ),
            (
                "Rust wrapper",
                "src/cursor.rs",
                "rs",
                "Cursor · fetchone, fetchmany",
                {
                    "changed_on_main": True,
                    "change_note": "yesterday",
                    "excerpt": "    #[pyo3(signature = (size=None))]\n"
                    "    fn fetchmany(&mut self, py: Python<'_>, size: Option<usize>)\n"
                    "        -> PyResult<Vec<PyObject>> {\n"
                    "        let mut rows = Vec::new();\n"
                    "        let n = self.arraysize;\n"
                    "        while rows.len() < n {\n"
                    "            match self.next_batch(py)? {\n"
                    "                Some(batch) => rows.extend(batch),\n"
                    "                None => break,\n"
                    "            }\n"
                    "        }\n"
                    "        Ok(rows)\n"
                    "    }",
                    "excerpt_start": 135,
                    "hot_lines": "139-141",
                },
            ),
            (
                "Rust wrapper",
                "src/connection.rs",
                "rs",
                "open, execute, timeout",
                {
                    "excerpt": "    fn cursor(&self) -> PyResult<Cursor> {\n"
                    "        Ok(Cursor::new(self.inner.clone(), DEFAULT_ARRAYSIZE))\n    }",
                    "excerpt_start": 58,
                    "hot_lines": "59",
                },
            ),
            (
                "Tests",
                "tests/test_cursor.py",
                "py",
                "14 tests for Cursor",
                {
                    "watch": "1 flaky on 3.13",
                    "results": "test_fetchone · passed\ntest_fetchmany_default · passed\n"
                    "test_fetchall · passed\ntest_arraysize · flaky · 3.13, 1 in 12 runs\n"
                    "10 others · passed",
                },
            ),
            ("Tests", "tests/test_connection.py", "py", "9 tests for Connection", {}),
            (
                "Build",
                "pyproject.toml",
                "toml",
                "build with maturin",
                {"failing": "windows wheels failing"},
            ),
        ):
            name = path.rsplit("/", 1)[-1]
            rid = await self.record(
                part,
                "code.code_reference",
                {"path": f"bindings/python/{path}", "name": name, "kind": kind, "role": role}
                | extra,
                f"{src}/{path}",
                key=name,
            )
            await self.place(files, rid)
        # How the files connect (the peek's related chips).
        await self.connect("code.calls", "cursor.pyi", "cursor.rs", "PyO3")
        await self.connect("code.uses", "lib.rs", "cursor.rs", "registers Cursor")
        await self.connect("code.creates", "connection.rs", "cursor.rs", "cursor()")
        await self.connect("code.checks", "test_cursor.py", "cursor.pyi", None)
        await self.connect("code.checks", "test_cursor.py", "cursor.rs", None)

        # How a call travels.
        travels = await self.section(
            py, "How a call travels", "Python → Rust → query layer", 1200, 5
        )
        for i, (title, line, where) in enumerate(
            [
                ("Your program", "Calls cur.fetchmany(2) on a lumen Cursor.", "your code"),
                (
                    "Python API",
                    "cursor.pyi declares fetchmany(size=None) for type checkers.",
                    "cursor.pyi:41",
                ),
                (
                    "PyO3",
                    "Turns the Python call into a Rust call; None becomes Option::None.",
                    "lib.rs",
                ),
                ("Rust Cursor", "fetchmany asks next_batch(n) for n rows.", "cursor.rs:138"),
                (
                    "Query layer",
                    "next_rows(n) pulls the rows from the executor.",
                    "query/src/executor.rs",
                ),
            ],
            start=1,
        ):
            step = await self.record(
                py,
                "code.step",
                {"number": i, "title": title, "description": line, "where": where},
                f"{src}/README.md",
            )
            await self.place(travels, step, made_by=f"Explainer · {where}")

        # Explanations.
        expl = await self.section(py, "Explanations", "Explainer · asked by you", 820, 2)
        for q, a, when in (
            (
                "What does PyO3 do?",
                "It writes the glue that makes Rust structs look like Python classes. "
                "#[pymethods] marks what Python may call.",
                "3 d ago",
            ),
            (
                "arraysize vs size",
                "arraysize is the cursor's default batch. PEP 249 says fetchmany(size) should "
                "use size when it's given.",
                "yesterday",
            ),
            (
                "What is PEP 249?",
                "Python's standard database API: connect, cursor, execute, fetchone, "
                "fetchmany, fetchall.",
                "4 d ago",
            ),
            (
                "Why maturin?",
                "It builds the Rust code into a Python wheel. pip install -e . runs it for you.",
                "3 d ago",
            ),
        ):
            await self.place(
                expl, await self.explanation(py, q, a), made_by=f"Explainer · asked {when}"
            )

        # Recent changes.
        recent = await self.section(
            py, "Recent changes", "History · last 7 days", 560, 1, after=files
        )
        for when, what, who, sha in (
            (ago(days=1), "cursor.rs: fetchone returns None at the end", "@tkade", "9f2c1d4"),
            (ago(days=2), "connection.rs: timeout in seconds", "@mira", "71a0c2e"),
            (ago(days=3), "fetchall: one batch per call (#402)", "@jlin", "402aa10"),
            (ago(days=5), "pyproject: maturin 1.7", "@okafor", "e81d9f0"),
            (ago(days=6), "test_cursor.py: arraysize default", "@jlin", "5c3b7a1"),
        ):
            rid = await self.record(
                py,
                "code.change",
                {"when": when, "what": what, "who": who, "kind": "commit", "sha": sha},
                f"{GH}/commit/{sha}",
            )
            await self.place(recent, rid)

        # Material.
        material = await self.section(py, "Material", "about this area", 820, 2, after=travels)
        for title, text, path in (
            (
                "bindings/python/README.md",
                "Built with PyO3 and maturin. Cursor follows PEP 249: fetchmany(size) should "
                "default to arraysize.",
                "bindings/python/README.md",
            ),
            (
                "CONTRIBUTING.md",
                "Run make test-python before a PR. Sign off every commit with -s.",
                "CONTRIBUTING.md",
            ),
            (
                "docs/python/cursor.md",
                "fetchone, fetchmany and fetchall, with examples.",
                "docs/python/cursor.md",
            ),
            (
                "peps.python.org/pep-0249",
                "The spec Cursor follows. Section on fetchmany.",
                "https://peps.python.org/pep-0249/",
            ),
        ):
            rid = await self.record(
                py, "code.excerpt", {"title": title, "text": text, "path": path}, f"{GH}/{path}"
            )
            await self.place(material, rid)

        # The PEP 249 tracker.
        pep = await self.section(py, "PEP 249 tracker", "tracker · 8 of 10", 560, 1, after=expl)
        await self.place(
            pep,
            await self.record(
                py,
                "code.tracker",
                {
                    "title": "PEP 249 compliance",
                    "progress": 0.8,
                    "meta": "8 of 10",
                    "rows": "connect() · done\ncursor() · done\nexecute() · done\n"
                    "fetchone() · done\nfetchmany(size) · blocked\nfetchall() · done\n"
                    "arraysize · done\ndescription · done\ncallproc() · open",
                },
                f"{GH}/docs/python/pep249.md",
            ),
            made_by="PEP 249 tracker · docs/python/pep249.md",
        )
        await self.place(
            pep,
            await self.record(
                py,
                "code.list",
                {
                    "title": "Test coverage",
                    "rows": "cursor.rs · 82%\nconnection.rs · 74%\nlib.rs · 91%",
                },
                f"{GH}/actions",
            ),
            made_by="Tests widget · last CI run",
        )
        await self.notes(
            py,
            recent,
            "fetchmany: check what happens with size=0.",
            "Don't touch pager.rs (fuzz crash).",
            "Push to my fork, not upstream, before pushing.",
            "Ask @tkade whether #440 can go in the same PR.",
        )

        # The parts, beside what they touch.
        await self.call("place_node_card", node=self.n["Rust wrapper"], touches=[files, travels])
        await self.call("place_node_card", node=self.n["Python API"], touches=[files])
        await self.call("place_node_card", node=self.n["Tests"], touches=[files])
        await self.call("place_node_card", node=self.n["Build"], touches=[files])
        await self.call("set_node", node=self.n[py], explored="mapped")
        await self.say(
            py,
            "Python bindings: four parts, beside the files they hold. Calls go from the Python "
            "API through the PyO3 wrapper to the Query layer.",
        )
        # A question in the General thread, answered with the objects it's about.
        await self.person()
        asked = self.desk.send_message(self.user, self.n[py], "How does fetchmany get its rows?")[
            "message_id"
        ]
        await self.heard("message")
        refs = [
            self.pl[self.r[k]]
            for k in ("cursor.rs", "cursor.pyi", "test_cursor.py", "lib.rs", "connection.rs")
        ]
        await self.say(
            py,
            "fetchmany is declared in cursor.pyi [1] and written in Rust in cursor.rs [2]: it "
            "asks next_batch for rows until it has n. lib.rs [3] registers the Cursor with "
            "PyO3; connection.rs [4] makes it. test_cursor.py [5] checks only the default "
            "size, which is why #431 slipped through.",
            reply_to=asked,
            refs=[refs[1], refs[0], refs[3], refs[4], refs[2]],
        )
        self.reached("area")

    async def empty(self):
        """An Examples part with nothing in it yet."""
        py = "Python bindings"
        await self.child(py, "Examples", "code.part", explored="mapped")
        await self.profile(
            "Examples",
            f"{GH}/bindings/python/examples",
            count=0,
            purpose="Nothing here yet. examples/ is empty in your fork, and no widgets were "
            "asked here.",
            core_idea="A part gets a canvas as soon as it has files or a widget. Until then "
            "this card is all there is.",
            how_used='Go up to Python bindings, or ask: "What should go in examples/?"',
        )
        self.reached("empty")

    async def contribute(self):
        await self.person()
        asked = self.desk.send_message(self.user, self.space, "I want to contribute")["message_id"]
        await self.heard("message")
        issues = [
            ("Python bindings", 431, "fetchmany ignores size", "cursor.rs"),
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
        labels = {"Python bindings": "python", "Docs": "docs", "Node bindings": "node"}
        # One line each: the problem, never the title again.
        summaries = {
            431: "cursor.fetchmany(2) returns 100 rows: it always reads arraysize.",
            440: "Type checkers reject fetchmany() without an argument.",
            436: "Calling close() on a closed connection raises instead of doing nothing.",
            444: "Nothing checks that changing arraysize changes what fetchmany returns.",
            447: "description is None until the first execute, so tools that read it fail.",
            449: "After executemany, rowcount says -1 instead of the rows changed.",
            452: "The Quickstart's connect() call has a stray argument and doesn't run.",
            455: "fetchmany has no entry in the API reference at all.",
            456: "Nobody explains when WAL mode helps or how to turn it on.",
            458: "The install page still says Python 3.8 and pip install lumen-py.",
            461: "Cursor has no TypeScript types, so editors show any.",
        }
        firsts = {431, 440, 436, 444, 452, 455}
        for area, number, title, file in issues:
            label = labels[area] + (", good first issue" if number in firsts else "")
            cells = {
                "number": number,
                "title": title,
                "state": "open",
                "labels": label,
                "summary": summaries[number],
                "url": f"https://github.com/lumen-db/lumen/issues/{number}",
            }
            if number == 431:
                cells |= {
                    "byline": "#431 · opened 5 d ago by @mira",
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
        out = await self.call(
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
            config={"main": "title", "meta": "number", "sub": "labels", "filter": "labels"},
            badge="count",
            overlay={"link_kind": "code.touches", "tag": "#{number}", "badge": "{n} issue{s}"},
            in_reply_to=asked,
        )
        self.issues_widget = out["created"][0]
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
        await self.wrapper_files()
        self.reached("wrapper")

    async def wrapper_files(self):
        src = f"{GH}/bindings/python/src"
        files = await self.section("Rust wrapper", "Files", "Files widget · 3 files", 1100, 3)
        for title, lines, role, extra in (
            ("lib.rs", 64, "PyO3 module setup", {}),
            (
                "cursor.rs",
                212,
                "Cursor · fetchone, fetchmany",
                {"changed": True, "change_note": "yesterday"},
            ),
            ("connection.rs", 96, "open, execute, timeout", {}),
        ):
            await self.child("Rust wrapper", title, "code.file")
            await self.profile(
                title,
                f"{src}/{title}",
                count=lines,
                count_unit="lines",
                summary=role,
                path=f"bindings/python/src/{title}",
                language="rs",
                **extra,
            )
            await self.call(
                "add_to_canvas",
                section=files,
                items=[{"target": {"type": "node", "id": self.n[title]}, "block": "file"}],
            )
        await self.connect("code.creates", "connection.rs", "cursor.rs", "cursor()")
        await self.connect("code.calls", "cursor.rs", "Query layer", "next_rows(n)")
        await self.call("set_node", node=self.n["Rust wrapper"], explored="mapped")

    async def placed(self):
        """You placed the good first issues on the root; the agent added CI,
        which you placed too (W1Placed, W2CI)."""
        await self.person()
        layers.place_widget(
            self.store,
            self.user,
            self.issues_widget,
            self.space,
            "Good first issues",
            "good first issue",
        )
        asked = self.desk.send_message(self.user, self.space, "Show me CI on main")["message_id"]
        await self.heard("message")
        ci = await self.record(
            "lumen",
            "code.ci_runs",
            {
                "title": "main · latest runs",
                "live": "live · 20 s ago",
                "jobs": "rs py js go fz bn wh",
                "runs": "e5a90b · Bump pyo3 to 0.22 · dddrnnn · running\n"
                "9f2c1d · cursor.rs: fetchone returns None at the end · ddddddd · 4m 12s\n"
                "c2e9f8 · Add the pager corpus to fuzz · ddddfdd · fuzz\n"
                "a41b07 · Planner: cost model for two indexes · ddddddw · bench 6% slower\n"
                "77d0e1 · WAL checkpoint every 1000 pages · ddddddd · 4m 40s",
                "failing": "fuzz · nightly failed · crash in pager.rs · 2 h ago",
                "failing_issue": 445,
            },
            f"{GH}/actions",
        )
        out = await self.call(
            "add_widget",
            title="CI",
            icon="tests",
            view="list",
            binding={"records": [ci]},
            config={"main": "title", "sub": "live"},
            badge="count",
            in_reply_to=asked,
        )
        self.ci_widget = out["created"][0]
        await self.say(
            "lumen",
            "I added a CI widget: the latest runs on main, live. The nightly fuzz job is failing "
            "(a crash in pager.rs, #445).",
            reply_to=asked,
            widget=self.ci_widget,
        )
        await self.person()
        layers.place_widget(self.store, self.user, self.ci_widget, self.space, "CI · main", None)
        self.reached("placed")

    async def explain(self):
        """In Python bindings: the Explainer on cursor.rs (a temporary
        section with marks), a widget built in the chat, and one no tested
        block can build (W4, W5)."""
        py = "Python bindings"
        await self.person()
        asked = self.desk.send_message(self.user, self.n[py], "Explain fetchmany in cursor.rs")[
            "message_id"
        ]
        await self.heard("message")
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
                "        Ok(rows)",
            ]
        )
        snippet = await self.record(
            py,
            "code.snippet",
            {
                "title": "fetchmany",
                "code": code,
                "path": "bindings/python/src/cursor.rs",
                "start_line": 134,
                "marks": "135:1,139:2,140:3",
            },
            f"{GH}/bindings/python/src/cursor.rs",
        )
        entries = []
        for q, a in (
            (
                "1 · size=None",
                "PyO3 lets Python call fetchmany() or fetchmany(2): size is optional.",
            ),
            ("2 · n = self.arraysize", "Here size is ignored: n is always arraysize. That's #431."),
            ("3 · next_batch", "Pulls one batch from the executor until there are n rows."),
        ):
            entries.append(await self.explanation(py, q, a))
        out = await self.call(
            "add_widget",
            title="Explainer",
            icon="explain",
            view="list",
            scope="layer",
            node=self.n[py],
            binding={"records": entries},
            config={"main": "question", "sub": "answer"},
            in_reply_to=asked,
        )
        explainer = out["created"][0]
        await self.call(
            "show_on_canvas",
            widget=explainer,
            node=self.n[py],
            title="cursor.rs · lines 134–146",
            items=[
                {
                    "target": {"type": "record", "id": snippet},
                    "block": "codefile",
                    "made_by": "Explainer · cursor.rs",
                }
            ],
            width=860,
            columns=1,
        )
        await self.say(
            py,
            "Opened cursor.rs at fetchmany with three marks; the Explainer lists them.",
            reply_to=asked,
            widget=explainer,
        )
        # A widget built in the chat from tested blocks.
        await self.person()
        asked = self.desk.send_message(
            self.user, self.n[py], "Track open PRs that touch cursor.rs"
        )["message_id"]
        await self.heard("message")
        prs = []
        for number, title, rel in (
            (452, "cursor: honour size in fetchmany", "same file · fixes #431 differently"),
            (460, "cursor: arraysize setter validates", "same file · touches arraysize"),
        ):
            rid = await self.record(
                py,
                "code.pull_request",
                {"number": number, "title": title, "state": "open", "relation": rel},
                f"{GH}/pull/{number}",
            )
            await self.call(
                "link",
                kind="code.touches",
                from_end={"type": "record", "id": rid},
                to_end=self.end("cursor.rs"),
                source=f"{GH}/pull/{number}",
            )
            prs.append(rid)
        out = await self.call(
            "add_widget",
            title="Open PRs on cursor.rs",
            icon="link",
            view="list",
            scope="layer",
            node=self.n[py],
            binding={"records": prs},
            config={
                "main": "title",
                "meta": "number",
                "sub": "relation",
                "made_from": ["GitHub pull requests", "files touched", "list", "tag on a file"],
            },
            badge="count",
            overlay={"link_kind": "code.touches", "tag": "PR #{number}", "badge": "{n} open PR{s}"},
            in_reply_to=asked,
        )
        await self.say(
            py,
            "Built it from tested blocks: GitHub pull requests, filtered to the files they "
            "touch, as a list, with a tag on cursor.rs. 2 are open now.",
            reply_to=asked,
            widget=out["created"][0],
        )
        # One no tested block can build.
        await self.person()
        asked = self.desk.send_message(
            self.user, self.n[py], "Show benchmark results per function"
        )["message_id"]
        await self.heard("message")
        gap = await self.call(
            "report_gap",
            asked_for="benchmark results per function",
            missing="connector",
            words="There is no tested block for benchmark results.",
            did_instead="The CI widget shows the bench job and how much slower it got.",
            node=self.n[py],
        )
        await self.say(
            py,
            "Not possible yet: no tested block reads benchmark results. The CI widget can show "
            "the bench job and how much slower it got.",
            reply_to=asked,
            gap=gap["gap_id"],
        )
        self.reached("explain")

    async def working(self):
        """The agent at work while you watch Python bindings: explanations
        land on this canvas, then it maps Rust wrapper (another canvas)."""
        py = "Python bindings"
        if self.start_delay:
            # Say which space this is, then wait for a viewer to open it.
            print(json.dumps({"space": self.space, "node": self.n[py]}), flush=True)
            await anyio.sleep(self.start_delay)
        self.pacing = True
        expl = self.store._one(
            "SELECT id FROM sections WHERE canvas_id = ? AND title = 'Explanations'",
            (self.n[py],),
        )["id"]
        self.desk.enter(self.user, self.n["Rust wrapper"])
        for q, a in (
            ("What is next_batch?", "A batch of rows from the executor; fetchmany loops on it."),
            ("Why Option<usize>?", "Python's None becomes Rust's None: no size given."),
            ("Where is arraysize set?", "Cursor.arraysize, default 1, set from Python."),
        ):
            rid = await self.explanation(py, q, a)
            await self.place(expl, rid, made_by="Explainer · cursor.rs")
        await self.heard("entered")
        await self.wrapper_files()
        self.reached("working")


def play(db: str, stage: str, pace: float, start_delay: float = 0.0) -> int:
    settings = load_settings()
    store = Store(db)
    register_blocks(store)
    target = "area" if stage == "no_agent" else stage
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
    parser.add_argument("--stages", default="area", help="comma-separated; see the module doc")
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
