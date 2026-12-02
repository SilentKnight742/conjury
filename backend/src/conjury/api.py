"""HTTP API for the kernel.

Visitors are anonymous: the browser generates a random token once and sends
it as the `X-Conjury-Visitor` header; it maps to a `user:<id>` actor. Every
read checks a view grant; a missing thing and someone else's thing are the
same 404.

Every write route is a thin wrapper that builds operations and calls
`Store.apply()`. A body that fails to parse is a plain 422 (no event); a
batch that breaks a rule is a 422 with `code` and the refused event's id.
"""

from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .config import Settings, load_settings
from .kernel import BadInput, NotFound, Refused, Store
from .kernel import ops as O

Id = Annotated[int, Path(ge=1, le=O.MAX_ID)]
OptId = Annotated[int | None, Query(ge=1, le=O.MAX_ID)]
Brief = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewSpace(_Body):
    title: O.Title
    brief: Brief
    repo: Annotated[str, StringConstraints(max_length=2048)] | None = None


class NewChild(_Body):
    title: O.Title
    x: O.Coord | None = None
    y: O.Coord | None = None
    w: O.Size = 300
    h: O.Size = 96


class Rename(_Body):
    title: O.Title


class Move(_Body):
    parent_id: O.Id


class NewRecord(_Body):
    shape: O.ShapeKey
    cells: dict[O.SlotName, Any] = Field(default_factory=dict, max_length=O.MAX_CELLS)
    source: O.Source | None = None


class CellValue(_Body):
    value: Any = None
    source: O.Source | None = None


class IntEndpoint(_Body):
    type: str = Field(pattern=r"^(node|record|cell)$")
    id: O.Id
    slot: O.SlotName | None = None


class NewLink(_Body):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    kind: O.KindKey
    from_: IntEndpoint = Field(alias="from")
    to: IntEndpoint
    source: O.Source | None = None


class NewPlacement(_Body):
    target: IntEndpoint
    x: O.Coord
    y: O.Coord
    w: O.Size = 300
    h: O.Size = 96
    layer: Annotated[int, Field(ge=0, le=1000, strict=True)] = 0
    section: Annotated[str, StringConstraints(max_length=80)] | None = None


def create_app(store: Store | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    store = store or Store(settings.db_path)
    app = FastAPI(title="Conjury", version="0.3.0")
    app.state.store = store

    @app.exception_handler(NotFound)
    async def _not_found(_: Request, exc: NotFound):
        return JSONResponse({"detail": "Not found."}, status_code=404)

    @app.exception_handler(BadInput)
    async def _bad_input(_: Request, exc: BadInput):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(Refused)
    async def _refused(_: Request, exc: Refused):
        refusal = exc.event["refusal"]
        return JSONResponse(
            {
                "detail": refusal["message"],
                "code": refusal["code"],
                "index": refusal["index"],
                "event_id": exc.event["id"],
            },
            status_code=422,
        )

    def actor(x_conjury_visitor: str = Header(min_length=16, max_length=128)) -> str:
        return store.user_actor(x_conjury_visitor)

    Actor = Annotated[str, Depends(actor)]

    def apply(who: str, space_id: int, operations: list) -> dict:
        return store.apply(who, space_id, operations)

    def created(event: dict, op: str) -> int | None:
        return next((o["id"] for o in event["operations"] if o["op"] == op and "id" in o), None)

    # ---------- spaces ----------

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/spaces")
    def list_spaces(who: Actor):
        return store.spaces(who)

    @app.post("/api/spaces", status_code=201)
    def create_space(body: NewSpace, who: Actor):
        event = store.create_space(who, body.title, body.brief, body.repo)
        space_id = created(event, "create_space")
        return {**store.space(who, space_id), "event": event}

    @app.get("/api/spaces/{space_id}")
    def get_space(space_id: Id, who: Actor):
        return store.space(who, space_id)

    @app.post("/api/spaces/{space_id}/apply", status_code=201)
    def apply_batch(space_id: Id, body: O.Batch, who: Actor):
        return store.apply(who, space_id, body.operations, cause=body.cause)

    @app.get("/api/spaces/{space_id}/events")
    def space_events(
        space_id: Id,
        who: Actor,
        before: OptId = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        include_refused: bool = False,
    ):
        return store.events(
            who, space_id=space_id, before=before, limit=limit, include_refused=include_refused
        )

    # ---------- nodes ----------

    @app.get("/api/nodes/{node_id}")
    def get_node(node_id: Id, who: Actor):
        return store.node(who, node_id)

    @app.get("/api/nodes/{node_id}/tree")
    def get_tree(node_id: Id, who: Actor, depth: Annotated[int, Query(ge=0, le=20)] = 20):
        return store.tree(who, node_id, depth)

    @app.post("/api/nodes/{node_id}/children", status_code=201)
    def create_child(node_id: Id, body: NewChild, who: Actor):
        space_id = store.space_of("node", node_id, who)
        ops: list = [O.CreateNode(op="create_node", ref="n", parent=node_id, title=body.title)]
        if body.x is not None and body.y is not None:
            ops.append(
                O.Place(
                    op="place",
                    canvas=node_id,
                    target=O.Endpoint(type="node", id="$n"),
                    x=body.x,
                    y=body.y,
                    w=body.w,
                    h=body.h,
                )
            )
        event = apply(who, space_id, ops)
        return {"id": created(event, "create_node"), "event": event}

    @app.patch("/api/nodes/{node_id}")
    def rename_node(node_id: Id, body: Rename, who: Actor):
        space_id = store.space_of("node", node_id, who)
        event = apply(
            who, space_id, [O.RenameNode(op="rename_node", node=node_id, title=body.title)]
        )
        return {"id": node_id, "event": event}

    @app.post("/api/nodes/{node_id}/move")
    def move_node(node_id: Id, body: Move, who: Actor):
        space_id = store.space_of("node", node_id, who)
        op = O.MoveNode(op="move_node", node=node_id, parent=body.parent_id)
        return {"id": node_id, "event": apply(who, space_id, [op])}

    @app.delete("/api/nodes/{node_id}")
    def delete_node(node_id: Id, who: Actor):
        space_id = store.space_of("node", node_id, who)
        return {"event": apply(who, space_id, [O.DeleteNode(op="delete_node", node=node_id)])}

    @app.get("/api/nodes/{node_id}/records")
    def node_records(
        node_id: Id,
        who: Actor,
        shape: Annotated[str | None, Query(max_length=100)] = None,
    ):
        return store.records(who, node_id, shape)

    @app.post("/api/nodes/{node_id}/records", status_code=201)
    def create_record(node_id: Id, body: NewRecord, who: Actor):
        space_id = store.space_of("node", node_id, who)
        op = O.CreateRecord(
            op="create_record", node=node_id, shape=body.shape, cells=body.cells, source=body.source
        )
        event = apply(who, space_id, [op])
        record_id = created(event, "create_record")
        return {"id": record_id, "record": store.record(who, record_id), "event": event}

    @app.get("/api/nodes/{node_id}/events")
    def node_events(
        node_id: Id,
        who: Actor,
        descendants: bool = False,
        before: OptId = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ):
        return store.events(
            who, node_id=node_id, descendants=descendants, before=before, limit=limit
        )

    @app.put("/api/nodes/{node_id}/placements")
    def place(node_id: Id, body: NewPlacement, who: Actor):
        space_id = store.space_of("node", node_id, who)
        op = O.Place(
            op="place",
            canvas=node_id,
            target=O.Endpoint(type=body.target.type, id=body.target.id, slot=body.target.slot),
            x=body.x,
            y=body.y,
            w=body.w,
            h=body.h,
            layer=body.layer,
            section=body.section,
        )
        event = apply(who, space_id, [op])
        return {"id": created(event, "place"), "event": event}

    @app.delete("/api/placements/{placement_id}")
    def unplace(placement_id: Id, who: Actor):
        space_id = store.space_of("placement", placement_id, who)
        op = O.Unplace(op="unplace", placement=placement_id)
        return {"event": apply(who, space_id, [op])}

    # ---------- records and cells ----------

    @app.get("/api/records/{record_id}")
    def get_record(record_id: Id, who: Actor):
        return store.record(who, record_id)

    @app.patch("/api/records/{record_id}/cells/{slot}")
    def set_cell(
        record_id: Id,
        slot: Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]{0,39}$")],
        body: CellValue,
        who: Actor,
    ):
        space_id = store.space_of("record", record_id, who)
        op = O.SetCell(
            op="set_cell", record=record_id, slot=slot, value=body.value, source=body.source
        )
        event = apply(who, space_id, [op])
        return {"record": store.record(who, record_id), "event": event}

    @app.delete("/api/records/{record_id}")
    def delete_record(record_id: Id, who: Actor):
        space_id = store.space_of("record", record_id, who)
        return {
            "event": apply(who, space_id, [O.DeleteRecord(op="delete_record", record=record_id)])
        }

    # ---------- links ----------

    @app.post("/api/links", status_code=201)
    def create_link(body: NewLink, who: Actor):
        kind = {"cell": "record"}.get(body.from_.type, body.from_.type)
        space_id = store.space_of(kind, body.from_.id, who)
        op = O.Link(
            op="link",
            kind=body.kind,
            from_=O.Endpoint(**body.from_.model_dump()),
            to=O.Endpoint(**body.to.model_dump()),
            source=body.source,
        )
        event = apply(who, space_id, [op])
        link_id = created(event, "link")
        return {"id": link_id, "link": store.link(who, link_id), "event": event}

    @app.delete("/api/links/{link_id}")
    def delete_link(link_id: Id, who: Actor):
        space_id = store.space_of("link", link_id, who)
        return {"event": apply(who, space_id, [O.Unlink(op="unlink", link=link_id)])}

    # ---------- events and blocks ----------

    @app.get("/api/events/{event_id}")
    def get_event(event_id: Id, who: Actor):
        return store.event(who, event_id)

    @app.get("/api/shapes")
    def shapes():
        return store.shapes()

    @app.get("/api/link-kinds")
    def link_kinds():
        return store.link_kinds()

    return app
