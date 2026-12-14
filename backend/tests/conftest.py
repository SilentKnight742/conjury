"""Shared fixtures: an in-memory store with a test clock, and API clients."""

import itertools

import anyio
import pytest
from fastapi.testclient import TestClient

from conjury.api import create_app
from conjury.blocks import register_blocks
from conjury.config import Settings
from conjury.kernel import LinkKind, Store
from conjury.kernel import ops as O

V1 = {"X-Conjury-Visitor": "visitor-one-0000000"}
V2 = {"X-Conjury-Visitor": "visitor-two-0000000"}


def settings() -> Settings:
    return Settings(
        db_path=":memory:",
        llm_provider="fake",
        gemini_api_key=None,
        gemini_model="x",
        # TestClient sends Host: testserver.
        allowed_hosts=("testserver", "127.0.0.1:8000", "localhost:8000"),
    )


def ticking_clock(start: int = 1_764_590_400_000):
    """A clock that advances 1 s per call, so times are distinct and stable."""
    counter = itertools.count()
    return lambda: start + 1000 * next(counter)


# Shapes and link kinds the tests use; registered the same way on every store
# (so a replay store gets the same shape ids).
def register_test_blocks(store: Store):
    store.register_shape(
        "t",
        "all",
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 50},
            {"name": "count", "kind": "number", "min": 0, "max": 100, "unit": "files"},
            {"name": "when", "kind": "date"},
            {"name": "at", "kind": "datetime"},
            {"name": "took", "kind": "duration"},
            {"name": "done", "kind": "boolean"},
            {"name": "status", "kind": "choice", "choices": ["open", "closed"]},
            {"name": "link", "kind": "url"},
            {"name": "mail", "kind": "email"},
            {"name": "snippet", "kind": "code", "language": "rust"},
            {"name": "nothing", "kind": "empty"},
        ],
    )
    store.register_shape("t", "issue", [{"name": "title", "kind": "text", "required": True}])
    store.register_shape(
        "t",
        "issue",
        [
            {"name": "title", "kind": "text", "required": True},
            {"name": "number", "kind": "number"},
        ],
        version=2,
    )
    store.register_link_kind(LinkKind("t", "part_of", acyclic=True, max_out=1))
    store.register_link_kind(LinkKind("t", "touches", from_types=("record",), to_types=("cell",)))


def make_store() -> Store:
    store = Store(":memory:", clock=ticking_clock())
    register_blocks(store)
    register_test_blocks(store)
    return store


@pytest.fixture
def store() -> Store:
    return make_store()


class Space:
    """A space plus helpers for building batches in tests."""

    def __init__(self, store: Store, visitor: str = "visitor-one-0000000", kind: str | None = None):
        self.store = store
        self.user = store.user_actor(visitor)
        event = store.create_space(self.user, "lumen", "My first contribution.", kind=kind)
        self.id = event["operations"][0]["id"]
        self.brief = event["operations"][2]["id"]

    def apply(self, *ops, actor=None, **kw):
        return self.store.apply(actor or self.user, self.id, list(ops), **kw)

    def node(self, title="Node", parent=None, **kw) -> int:
        ev = self.apply(O.CreateNode(op="create_node", parent=parent or self.id, title=title), **kw)
        return ev["operations"][0]["id"]

    def record(self, node, shape="core.note", cells=None, **kw) -> int:
        op = O.CreateRecord(
            op="create_record",
            node=node,
            shape=shape,
            cells=cells if cells is not None else {"title": "A note"},
            **{k: v for k, v in kw.items() if k in ("source", "derived_from")},
        )
        ev = self.apply(op, **{k: v for k, v in kw.items() if k in ("actor", "on_behalf_of")})
        return ev["operations"][0]["id"]


@pytest.fixture
def space(store) -> Space:
    return Space(store)


def make_client():
    store = make_store()
    app = create_app(store=store, settings=settings())
    # 500s come back as responses, not raised exceptions, so sweeps can see them.
    return TestClient(app, raise_server_exceptions=False), store


@pytest.fixture
def client():
    return make_client()[0]


def op(**kw):
    """A parsed operation from keyword arguments (as a client would send it)."""
    return O.Batch(operations=[kw]).operations[0]


# ---------- MCP: an agent connected to a space, through an in-process client ----------


class ToolFailed(Exception):
    """A tool returned an error result (the text the agent would read)."""


class Agent:
    """A space, a connection to it, and an MCP server fixed to that connection."""

    def __init__(
        self,
        store: Store | None = None,
        cfg: Settings | None = None,
        visitor: str = "visitor-one-0000000",
        kind: str | None = None,
    ):
        from conjury.mcp_server import build_server, services

        self.store = store or make_store()
        self.settings = cfg or settings()
        self.connections, self.desk = services(self.store, self.settings)
        self.space = Space(self.store, visitor, kind=kind)
        self.user = self.space.user
        _info, self.token = self.connections.create(self.user, self.space.id)
        self.conn = self.connections.authenticate(self.token)
        self.actor = self.conn.actor
        self.server = build_server(
            self.store, self.settings, self.connections, self.desk, token=self.token
        )

    async def acall(self, name: str, **args):
        from mcp import Client

        async with Client(self.server) as client:
            return await client.call_tool(name, args)

    def raw(self, name: str, **args):
        return anyio.run(lambda: self.acall(name, **args))

    def call(self, name: str, **args) -> dict:
        result = self.raw(name, **args)
        if result.is_error:
            raise ToolFailed(result.content[0].text)
        return result.structured_content

    def fails(self, name: str, **args) -> str:
        result = self.raw(name, **args)
        assert result.is_error, result.structured_content
        return result.content[0].text

    # The person's side, straight on the desk.
    def approve(self, outline_id: int, removed=(), notes=None):
        return self.desk.approve(self.user, outline_id, list(removed), notes or {})

    def outline(self, items, kind="initial", left_out=None):
        return self.call("propose_outline", kind=kind, items=items, left_out=left_out or [])[
            "outline"
        ]

    def build(self, items, **kw):
        """Propose, approve and build every item; returns {title: node id}."""
        outline = self.outline(items, **kw)
        self.approve(outline["id"])
        nodes = {}
        for item in outline["items"]:
            if item["root"] or item["deferred"]:
                continue
            nodes[item["title"]] = self.call("create_node", outline_item=item["id"])["created"][0]
        return nodes


@pytest.fixture
def agent() -> Agent:
    return Agent()
