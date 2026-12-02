"""Shared fixtures: an in-memory store with a test clock, and API clients."""

import itertools

import pytest
from fastapi.testclient import TestClient

from conjury.api import create_app
from conjury.config import Settings
from conjury.kernel import LinkKind, Store
from conjury.kernel import ops as O

V1 = {"X-Conjury-Visitor": "visitor-one-0000000"}
V2 = {"X-Conjury-Visitor": "visitor-two-0000000"}


def settings() -> Settings:
    return Settings(db_path=":memory:", llm_provider="fake", gemini_api_key=None, gemini_model="x")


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
    register_test_blocks(store)
    return store


@pytest.fixture
def store() -> Store:
    return make_store()


class Space:
    """A space plus helpers for building batches in tests."""

    def __init__(self, store: Store, visitor: str = "visitor-one-0000000"):
        self.store = store
        self.user = store.user_actor(visitor)
        event = store.create_space(self.user, "lumen", "My first contribution.")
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
