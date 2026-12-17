"""HTTP API for the kernel.

Visitors are anonymous: the browser generates a random token once and sends
it as the `X-Conjury-Visitor` header; it maps to a `user:<id>` actor. Every
read checks a view grant; a missing thing and someone else's thing are the
same 404.

Every write route is a thin wrapper that builds operations and calls
`Store.apply()`. A body that fails to parse is a plain 422 (no event); a
batch that breaks a rule is a 422 with `code` and the refused event's id.
"""

import json
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from starlette.types import ASGIApp, Receive, Scope, Send

from . import layers, views
from .agent import AgentOffline, DeskError, Unauthorised
from .attention import node_attention
from .blocks import register_blocks
from .config import Settings, load_settings
from .kernel import BadInput, NotFound, Refused, Store
from .kernel import ops as O
from .kernel.query import run_query
from .kernel.sources import canonical_repo
from .mcp_server import build_server, services
from .prims import Prims
from .prims.mcp import build_prims_server
from .prims.routes import register_routes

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
    kind: O.KindKey | None = None
    explored: O.Explored | None = None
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
    type: str = Field(pattern=r"^(node|record|cell|widget)$")
    id: O.Id
    slot: O.SlotName | None = None


class NewLink(_Body):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    kind: O.KindKey
    from_: IntEndpoint = Field(alias="from")
    to: IntEndpoint
    label: O.Label | None = None
    source: O.Source | None = None


class Position(_Body):
    x: O.Coord
    y: O.Coord


class SectionChange(_Body):
    """The person moved a section (x, y), sized it (w, h), or pressed Grow to
    fit (grow)."""

    x: O.Coord | None = None
    y: O.Coord | None = None
    w: int | None = None
    h: int | None = None
    grow: bool = False


class Answer(_Body):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


# JSON object keys are always strings: an id used as a key ("12") is parsed
# as an int (lax), where O.Id is strict and would refuse it.
KeyId = Annotated[int, Field(ge=1, le=O.MAX_ID)]


class Approval(_Body):
    removed: list[O.Id] = Field(default_factory=list, max_length=20)
    # Outline item id -> the person's note on it.
    notes: dict[KeyId, Annotated[str, StringConstraints(max_length=1000)]] = Field(
        default_factory=dict, max_length=20
    )


class Decline(_Body):
    note: Annotated[str, StringConstraints(max_length=1000)] | None = None


class Message(_Body):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    # Canvas objects you attached (placement ids).
    refs: list[Id] = Field(default_factory=list, max_length=12)


class PlaceWidget(_Body):
    """Place a widget's list on a canvas as a lasting section."""

    node: Id
    title: O.Title | None = None
    # Only the records whose filter slot has this value (a flyout chip).
    value: Annotated[str, StringConstraints(max_length=100)] | None = None


class NewConnection(_Body):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] = (
        "Claude Code"
    )


class OriginGate:
    """Two checks on every HTTP request, /api and /mcp alike.

    Host: only the hosts the server is reached by (127.0.0.1:<port>,
    localhost:<port>). A DNS-rebinding page reaches us under its own name,
    and a same-origin GET from it carries no Origin header, so the Host is
    what gives it away.

    Origin: browsers send it on cross-site requests; refuse any not on the
    list. Local clients without an Origin (Claude Code, curl) pass."""

    def __init__(self, app: ASGIApp, allowed: tuple[str, ...], hosts: tuple[str, ...]):
        self.app = app
        self.allowed = set(allowed)
        self.hosts = {h.lower() for h in hosts}

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            host = headers.get(b"host", b"").decode("latin-1").strip().lower()
            if host not in self.hosts:
                await _send(send, 403, {"detail": "Host not allowed."})
                return
            origin = headers.get(b"origin")
            if origin is not None and origin.decode("latin-1") not in self.allowed:
                await _send(send, 403, {"detail": "Origin not allowed."})
                return
        await self.app(scope, receive, send)


MCP_PATHS = ("/mcp", "/mcp/prims")


class McpRouter:
    """/mcp/prims to the primitive tools, everything else to the old tools."""

    def __init__(self, legacy: ASGIApp, prims: ASGIApp):
        self.legacy = legacy
        self.prims = prims

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp/prims":
            await self.prims(scope, receive, send)
            return
        await self.legacy(scope, receive, send)


class BearerGate:
    """/mcp and /mcp/prims need a connection token; anything else is a 401
    before MCP runs."""

    def __init__(self, app: ASGIApp, connections):
        self.app = app
        self.connections = connections

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http" and scope["path"].rstrip("/") in MCP_PATHS:
            auth = dict(scope.get("headers") or []).get(b"authorization", b"").decode("latin-1")
            token = auth[7:].strip() if auth.lower().startswith("bearer ") else None
            try:
                self.connections.authenticate(token)
            except Unauthorised:
                await _send(send, 401, {"detail": "A valid connection token is required."})
                return
        await self.app(scope, receive, send)


async def _send(send: Send, status: int, body: dict):
    payload = json.dumps(body).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json")],
        }
    )
    await send({"type": "http.response.body", "body": payload})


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
    if store is None:
        store = Store(settings.db_path)
        register_blocks(store)
    connections, desk = services(store, settings)
    mcp = build_server(store, settings, connections, desk)
    mcp_http = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        # The Origin and token gates below do this job for the whole app.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    prims = Prims(store, settings, connections)
    prims_mcp = build_prims_server(prims, connections)
    prims_http = prims_mcp.streamable_http_app(
        streamable_http_path="/mcp/prims",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @asynccontextmanager
    async def lifespan(_app):
        prims.widgets.start_timer()
        try:
            async with mcp.session_manager.run(), prims_mcp.session_manager.run():
                yield
        finally:
            prims.shutdown()

    app = FastAPI(title="Conjury", version="0.4.0", lifespan=lifespan)
    app.state.store = store
    app.state.connections = connections
    app.state.desk = desk
    app.state.prims = prims
    app.add_middleware(OriginGate, allowed=settings.allowed_origins, hosts=settings.allowed_hosts)

    @app.exception_handler(NotFound)
    async def _not_found(_: Request, exc: NotFound):
        return JSONResponse({"detail": "Not found."}, status_code=404)

    @app.exception_handler(BadInput)
    async def _bad_input(_: Request, exc: BadInput):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(DeskError)
    async def _desk_error(_: Request, exc: DeskError):
        return JSONResponse({"detail": exc.message, "code": exc.code}, status_code=409)

    @app.exception_handler(AgentOffline)
    async def _offline(_: Request, exc: AgentOffline):
        return JSONResponse(
            {
                "detail": "No agent connected. Connect Claude Code to chat.",
                "code": "agent.offline",
            },
            status_code=409,
        )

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
        repo = None
        if body.repo and body.repo.strip():
            repo = canonical_repo(body.repo)
            if repo is None:
                raise BadInput("repo: a GitHub repository, as owner/name or its URL")
        # A space for a repo starts as the code mod's repo node: the agent's
        # areas then sit straight inside it.
        kinds = {k["key"] for k in store.node_kinds()}
        kind = "code.repo" if repo and "code.repo" in kinds else None
        event = store.create_space(who, body.title, body.brief, repo, kind=kind)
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
        ops: list = [
            O.CreateNode(
                op="create_node",
                ref="n",
                parent=node_id,
                title=body.title,
                kind=body.kind,
                explored=body.explored,
            )
        ]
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
            label=body.label,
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

    # ---------- agents (connections) ----------

    @app.post("/api/spaces/{space_id}/agents", status_code=201)
    def connect_agent(space_id: Id, who: Actor, body: NewConnection | None = None):
        conn, token = connections.create(who, space_id, (body or NewConnection()).label)
        url = f"{settings.public_url}/mcp"
        # docs/run.md: the mapping session runs from run/mapping, whose
        # .mcp.json reads the token from ${CONJURY_TOKEN}: pasted, never saved.
        # printf + read -rs works in zsh and bash (read -p is bash only). Claude
        # Code starts with no prompt: it would look /mcp__conjury__map up before
        # its MCP servers connect. The person types `start` once they have.
        # CONJURY_URL: run/mapping/.mcp.json reads it (default port 8000), so
        # it must name this server. --permission-mode default: whatever the
        # person's own default is, every tool outside the allow list asks.
        command = (
            f"cd run/mapping && export CONJURY_URL={settings.public_url} && "
            "printf 'Conjury token: ' && read -rs CONJURY_TOKEN && echo && "
            "export CONJURY_TOKEN && claude --permission-mode default"
        )
        start = "/mcp__conjury__map"
        # The token is shown once; only its hash is kept.
        return {"connection": conn, "token": token, "url": url, "command": command, "start": start}

    @app.get("/api/spaces/{space_id}/agents")
    def list_agents(space_id: Id, who: Actor):
        return connections.list(who, space_id)

    @app.delete("/api/agents/{connection_id}")
    def remove_agent(connection_id: Id, who: Actor):
        return connections.remove(who, connection_id)

    @app.get("/api/spaces/{space_id}/agent")
    def agent_presence(space_id: Id, who: Actor):
        store.space(who, space_id)
        return connections.presence(space_id)

    # ---------- the conversation ----------

    @app.get("/api/spaces/{space_id}/questions")
    def questions(space_id: Id, who: Actor):
        return desk.questions(who, space_id)

    @app.post("/api/questions/{question_id}/answer")
    def answer(question_id: Id, body: Answer, who: Actor):
        return {"event": desk.answer(who, question_id, body.answer)}

    @app.get("/api/spaces/{space_id}/outlines")
    def outlines(space_id: Id, who: Actor):
        return desk.outlines(who, space_id)

    @app.post("/api/outlines/{outline_id}/approve")
    def approve(outline_id: Id, body: Approval, who: Actor):
        return {"event": desk.approve(who, outline_id, body.removed, body.notes)}

    @app.post("/api/outlines/{outline_id}/decline")
    def decline(outline_id: Id, body: Decline, who: Actor):
        return {"event": desk.decline(who, outline_id, body.note)}

    @app.get("/api/nodes/{node_id}/messages")
    def messages(node_id: Id, who: Actor):
        return desk.messages(who, node_id)

    @app.post("/api/nodes/{node_id}/messages", status_code=201)
    def send_message(node_id: Id, body: Message, who: Actor):
        return desk.send_message(who, node_id, body.text, body.refs)

    @app.get("/api/spaces/{space_id}/thread")
    def thread(space_id: Id, who: Actor):
        return layers.thread(store, who, space_id, desk)

    @app.post("/api/widgets/{widget_id}/place", status_code=201)
    def place_widget(widget_id: Id, body: PlaceWidget, who: Actor):
        return {
            "event": layers.place_widget(store, who, widget_id, body.node, body.title, body.value)
        }

    @app.post("/api/sections/{section_id}/keep")
    def keep_section(section_id: Id, who: Actor):
        space_id = store.space_of("section", section_id, who)
        op = O.MoveSection(op="move_section", section=section_id, keep=True)
        return {"event": apply(who, space_id, [op])}

    @app.get("/api/spaces/{space_id}/gaps")
    def gaps(space_id: Id, who: Actor):
        return desk.gaps(who, space_id)

    @app.get("/api/spaces/{space_id}/delete-requests")
    def delete_requests(space_id: Id, who: Actor):
        return desk.delete_requests(who, space_id)

    @app.post("/api/delete-requests/{request_id}/confirm")
    def confirm_delete(request_id: Id, who: Actor):
        return {"event": desk.confirm_delete(who, request_id)}

    @app.post("/api/delete-requests/{request_id}/decline")
    def decline_delete(request_id: Id, who: Actor):
        return {"event": desk.decline_delete(who, request_id)}

    # ---------- working on code (tasks) ----------

    @app.get("/api/spaces/{space_id}/tasks")
    def tasks(space_id: Id, who: Actor):
        return desk.tasks(who, space_id)

    @app.post("/api/tasks/{task_id}/approve")
    def approve_task(task_id: Id, who: Actor):
        return {"event": desk.decide_task(who, task_id, True)}

    @app.post("/api/tasks/{task_id}/decline")
    def decline_task(task_id: Id, who: Actor):
        return {"event": desk.decide_task(who, task_id, False)}

    @app.post("/api/tasks/{task_id}/session", status_code=201)
    def start_task_session(task_id: Id, who: Actor):
        # The token is returned once, for scripts/task_session.py; only its
        # hash is kept.
        out = desk.start_task_session(who, task_id)
        out["url"] = f"{settings.public_url}/mcp"
        return out

    @app.get("/api/agent/task")
    def agent_task(authorization: str = Header(default="", max_length=300)):
        """For scripts/task_session.py: the task a task token is bound to and
        its scope. Authenticated by the agent token, like /mcp."""
        token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else None
        try:
            conn = connections.authenticate(token)
        except Unauthorised:
            raise HTTPException(401, "unknown or removed token") from None
        brief = desk.task_brief(conn)
        if brief is None:
            raise HTTPException(404, "this token is not a task session")
        return brief

    @app.post("/api/scope-requests/{request_id}/approve")
    def approve_scope(request_id: Id, who: Actor):
        return {"event": desk.decide_scope(who, request_id, True)}

    @app.post("/api/scope-requests/{request_id}/decline")
    def decline_scope(request_id: Id, who: Actor):
        return {"event": desk.decide_scope(who, request_id, False)}

    # ---------- queries and attention ----------

    @app.post("/api/spaces/{space_id}/query")
    def query(space_id: Id, body: O.QuerySpec, who: Actor):
        return run_query(store, who, space_id, body)

    # ---------- the live UI (G3) ----------

    @app.get("/api/nodes/{node_id}/canvas")
    def node_canvas(node_id: Id, who: Actor):
        return views.canvas(store, desk, who, node_id)

    @app.get("/api/spaces/{space_id}/status")
    def space_status(space_id: Id, who: Actor):
        return views.status(store, desk, connections, who, space_id)

    @app.get("/api/records/{record_id}/history")
    def record_history(record_id: Id, who: Actor):
        return views.record_history(store, who, record_id)

    @app.get("/api/spaces/{space_id}/stream")
    def space_stream(
        space_id: Id,
        who: Actor,
        after: Annotated[int, Query(ge=0, le=O.MAX_ID)] = 0,
        timeout: Annotated[int, Query(ge=1, le=3600)] = 3600,
        last_event_id: Annotated[str | None, Header(max_length=20)] = None,
    ):
        store.space(who, space_id)  # 404 unless visible
        if last_event_id and last_event_id.isdigit():
            after = max(after, int(last_event_id))
        return StreamingResponse(
            views.stream(store, connections, space_id, after, timeout),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---------- the three spaces (G3.5): map, canvas, rails ----------

    @app.get("/api/node-kinds")
    def node_kinds():
        return store.node_kinds()

    @app.get("/api/nodes/{node_id}/layer")
    def node_layer(node_id: Id, who: Actor):
        return layers.layer(store, who, node_id)

    @app.get("/api/nodes/{node_id}/layer/canvas")
    def layer_canvas(node_id: Id, who: Actor):
        return layers.canvas(store, who, node_id)

    @app.get("/api/nodes/{node_id}/layer/widgets")
    def layer_widgets(node_id: Id, who: Actor):
        return layers.widgets(store, desk, who, node_id)

    @app.post("/api/nodes/{node_id}/enter")
    def enter(node_id: Id, who: Actor):
        layers.layer_node(store, who, node_id)
        return desk.enter(who, node_id)

    @app.post("/api/nodes/{node_id}/seen")
    def seen(node_id: Id, who: Actor):
        return layers.mark_seen(store, who, node_id)

    @app.get("/api/spaces/{space_id}/search")
    def search(
        space_id: Id,
        who: Actor,
        q: Annotated[str, Query(max_length=100)] = "",
        limit: Annotated[int, Query(ge=1, le=layers.SEARCH_MAX)] = 20,
    ):
        return layers.search(store, who, space_id, q, limit)

    @app.patch("/api/placements/{placement_id}")
    def move_placement(placement_id: Id, body: Position, who: Actor):
        """Move a canvas object, or a node on the full map (the person only)."""
        space_id = store.space_of("placement", placement_id, who)
        row = store._one("SELECT * FROM placements WHERE id = ?", (placement_id,))
        op = O.Place(
            op="place",
            canvas=row["canvas_id"],
            target=O.Endpoint(type=row["target_type"], id=row["target_id"]),
            x=body.x,
            y=body.y,
            w=row["w"],
            h=row["h"],
            layer=row["layer"],
            section=row["section"],
            section_id=row["section_id"],
            view=row["view"],
        )
        return {"event": apply(who, space_id, [op])}

    @app.patch("/api/sections/{section_id}")
    def move_section(section_id: Id, body: SectionChange, who: Actor):
        space_id = store.space_of("section", section_id, who)
        try:
            op = O.MoveSection(op="move_section", section=section_id, **body.model_dump())
        except ValidationError as e:
            raise BadInput(e.errors(include_url=False, include_context=False)[0]["msg"]) from None
        return {"event": apply(who, space_id, [op])}

    @app.delete("/api/sections/{section_id}")
    def delete_section(section_id: Id, who: Actor):
        space_id = store.space_of("section", section_id, who)
        return {
            "event": apply(
                who, space_id, [O.DeleteSection(op="delete_section", section=section_id)]
            )
        }

    @app.delete("/api/widgets/{widget_id}")
    def delete_widget(widget_id: Id, who: Actor):
        space_id = store.space_of("widget", widget_id, who)
        return {
            "event": apply(who, space_id, [O.DeleteWidget(op="delete_widget", widget=widget_id)])
        }

    @app.get("/api/nodes/{node_id}/attention")
    def attention(node_id: Id, who: Actor):
        return node_attention(store, who, node_id)

    # The primitives' routes for the person (/api/prims/{space}/...).
    register_routes(app, prims, Actor)

    # MCP (streamable HTTP) at /mcp and /mcp/prims, behind the connection token.
    app.mount("/", BearerGate(McpRouter(mcp_http, prims_http), connections))
    return app
