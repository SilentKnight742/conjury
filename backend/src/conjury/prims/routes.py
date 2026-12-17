"""The person's side of the primitives, as HTTP routes under /api/prims/{space}.

Every route is the person acting (the visitor header's `user:<id>`): reads
need a view grant on the space, writes go through the same kernel write path
as everything else. Secrets go in and never come out.
"""

import json
from typing import Annotated, Any, Literal

from fastapi import Body, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..kernel import NotFound
from .base import PrimError, SetGrantLevel
from .mcp import Tools
from .viewers import MoveViewer, RemoveViewer


class _B(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WorkspaceIn(_B):
    root: str = Field(min_length=1, max_length=1000)
    autosave: bool = True
    autosave_ms: int = Field(default=1500, ge=200, le=60_000)


class PathIn(_B):
    path: str = Field(min_length=1, max_length=500)


class BufferEditIn(_B):
    path: str = Field(min_length=1, max_length=500)
    version: int = Field(ge=0)
    text: str = Field(max_length=2_000_000)


class SaveIn(_B):
    path: str = Field(min_length=1, max_length=500)
    force: bool = False


class KeepIn(_B):
    keep: bool


class DecideIn(_B):
    accept: bool
    reason: str | None = Field(default=None, max_length=300)


class GrantIn(_B):
    source: str = Field(min_length=1, max_length=80)
    ability: str = Field(min_length=1, max_length=60)
    scope: str = Field(default="*", max_length=500)
    level: Literal["allowed", "confirm", "denied"] | None


class EnvIn(_B):
    vars: dict[str, str] = Field(default_factory=dict)
    commands: dict[str, Any] = Field(default_factory=dict)


class SecretIn(_B):
    value: str | None = Field(default=None, max_length=10_000)


class CallIn(_B):
    inputs: dict[str, Any] = Field(default_factory=dict)
    environment: str | None = Field(default=None, max_length=40)
    confirmed: bool = False


class PlaceIn(_B):
    viewer: str = Field(max_length=31)
    subject: dict
    size: Literal["compact", "full"] = "compact"
    x: float = 0
    y: float = 0
    w: float | None = None
    h: float | None = None


class MoveIn(_B):
    size: Literal["compact", "full"] | None = None
    x: float | None = None
    y: float | None = None
    w: float | None = None
    h: float | None = None


class ReportIn(_B):
    kind: str = Field(max_length=40)
    payload: dict[str, Any] = Field(default_factory=dict)


class FocusIn(_B):
    anchor: dict | None


class InstallIn(_B):
    install: bool


class FireIn(_B):
    confirmed: bool = False


class ChatIn(_B):
    text: str = Field(min_length=1, max_length=4000)
    node: int | None = None


class IndexIn(_B):
    paths: list[str] | None = Field(default=None, max_length=1000)


def register_routes(app: FastAPI, prims, Actor) -> None:
    store = prims.store
    core = prims.core
    tools = Tools(prims)
    base = "/api/prims/{space_id}"

    @app.exception_handler(PrimError)
    async def _prim_error(_: Request, exc: PrimError):
        return JSONResponse({"detail": exc.message, "code": exc.code}, status_code=409)

    def view(who: str, space_id: int) -> int:
        root = store._one("SELECT id FROM nodes WHERE id = ? AND parent_id IS NULL", (space_id,))
        if root is None or not store.can(who, "view", space_id):
            raise NotFound("space")
        return space_id

    def own(who: str, space_id: int) -> int:
        view(who, space_id)
        if not store.can(who, "own", space_id):
            raise NotFound("space")
        return space_id

    # ---------- context, code ----------

    @app.get(base)
    def context(space_id: int, who: Actor):
        return tools.get_context(who, view(who, space_id))

    @app.put(base + "/workspace")
    def set_workspace(space_id: int, body: WorkspaceIn, who: Actor):
        return prims.workspace.set(
            who, own(who, space_id), body.root, body.autosave, body.autosave_ms
        )

    @app.post(base + "/index")
    def index(space_id: int, who: Actor, body: IndexIn | None = None):
        return prims.code.index(own(who, space_id), body.paths if body else None)

    @app.get(base + "/files")
    def files(space_id: int, who: Actor):
        return {"files": prims.code.files(view(who, space_id))}

    @app.get(base + "/anchors")
    def anchors(
        space_id: int, who: Actor, path: str | None = None, name: str | None = None, limit=500
    ):
        return {"anchors": prims.code.anchors(view(who, space_id), path, name, int(limit))}

    @app.get(base + "/code")
    def code(
        space_id: int,
        who: Actor,
        anchor: str | None = None,
        path: str | None = None,
        start: Annotated[int | None, Query(ge=1)] = None,
        end: Annotated[int | None, Query(ge=1)] = None,
    ):
        return tools.read_code(who, view(who, space_id), anchor, path, start, end)

    @app.get(base + "/understanding")
    def understanding(space_id: int, who: Actor, subject: str):
        try:
            anchor = json.loads(subject)
        except ValueError:
            raise PrimError("anchor.format", "subject is an anchor, as JSON") from None
        return {"understanding": prims.knowledge.read(view(who, space_id), anchor)}

    @app.get(base + "/views")
    def views(space_id: int, who: Actor):
        return {"views": prims.knowledge.views(view(who, space_id))}

    @app.get(base + "/views/{name}")
    def view_by_name(space_id: int, name: str, who: Actor, version: int | None = None):
        return prims.knowledge.view(view(who, space_id), name, version)

    # ---------- buffers and edits ----------

    @app.post(base + "/buffers/open")
    def open_buffer(space_id: int, body: PathIn, who: Actor):
        return prims.buffers.open(own(who, space_id), body.path)

    @app.get(base + "/buffers")
    def get_buffer(space_id: int, path: str, who: Actor):
        return prims.buffers.buffer(view(who, space_id), path)

    @app.put(base + "/buffers")
    def edit_buffer(space_id: int, body: BufferEditIn, who: Actor):
        return prims.buffers.edit(who, own(who, space_id), body.path, body.version, body.text)

    @app.post(base + "/buffers/save")
    def save_buffer(space_id: int, body: SaveIn, who: Actor):
        return prims.buffers.save(who, own(who, space_id), body.path, body.force)

    @app.post(base + "/buffers/reload")
    def reload_buffer(space_id: int, body: PathIn, who: Actor):
        return prims.buffers.reload(own(who, space_id), body.path)

    @app.get(base + "/buffers/history")
    def buffer_history(space_id: int, path: str, who: Actor):
        return {"changes": prims.buffers.history(view(who, space_id), path)}

    @app.post(base + "/buffers/changes/{change_id}/undo")
    def undo_change(space_id: int, change_id: int, who: Actor):
        return prims.buffers.undo(who, own(who, space_id), change_id)

    @app.get(base + "/edits")
    def edits(space_id: int, who: Actor, path: str | None = None, status: str | None = "pending"):
        return {"edits": prims.buffers.edits(view(who, space_id), path, status or None)}

    @app.post(base + "/edits/{edit_id}")
    def decide_edit(space_id: int, edit_id: int, body: KeepIn, who: Actor):
        return prims.buffers.decide(who, own(who, space_id), edit_id, body.keep)

    # ---------- proposals and grant levels ----------

    @app.get(base + "/proposals")
    def proposals(space_id: int, who: Actor, status: str | None = "pending"):
        return {"proposals": core.proposals(view(who, space_id), status or None)}

    @app.post(base + "/proposals/{proposal_id}")
    def decide(space_id: int, proposal_id: int, body: DecideIn, who: Actor):
        return core.decide(who, own(who, space_id), proposal_id, body.accept, body.reason)

    @app.get(base + "/grants")
    def grants(space_id: int, who: Actor):
        return {"grants": core.grant_rules(view(who, space_id))}

    @app.put(base + "/grants")
    def set_grant(space_id: int, body: GrantIn, who: Actor):
        space_id = own(who, space_id)
        core.apply(who, space_id, [SetGrantLevel(op="set_grant_level", **body.model_dump())])
        return {"grants": core.grant_rules(space_id)}

    # ---------- environments, secrets, actions, runs ----------

    @app.get(base + "/environments")
    def environments(space_id: int, who: Actor):
        return {"environments": prims.actions.environments(view(who, space_id))}

    @app.put(base + "/environments/{name}")
    def set_environment(space_id: int, name: str, body: EnvIn, who: Actor):
        return prims.actions.set_environment(
            who, own(who, space_id), name, body.vars, body.commands
        )

    @app.put(base + "/environments/{name}/secrets/{secret}")
    def set_secret(space_id: int, name: str, secret: str, body: SecretIn, who: Actor):
        prims.actions.set_secret(who, own(who, space_id), name, secret, body.value)
        return {"name": secret, "set": body.value is not None}

    @app.get(base + "/actions")
    def actions(space_id: int, who: Actor):
        return {"actions": prims.actions.catalog(view(who, space_id))}

    @app.post(base + "/actions/{name}")
    def call(space_id: int, name: str, body: CallIn, who: Actor):
        return prims.actions.call(
            who, own(who, space_id), name, body.inputs, body.environment, confirmed=body.confirmed
        )

    @app.get(base + "/runs")
    def runs(space_id: int, who: Actor, action: str | None = None, limit: int = 20):
        return {"runs": prims.actions.runs(view(who, space_id), action, limit)}

    @app.get(base + "/runs/{run_id}")
    def run(space_id: int, run_id: int, who: Actor):
        return prims.actions.run(view(who, space_id), run_id)

    @app.get(base + "/runs/{run_id}/output")
    def output(space_id: int, run_id: int, who: Actor, after: int = 0, limit: int = 200):
        return prims.actions.output(view(who, space_id), run_id, after, limit)

    @app.post(base + "/runs/{run_id}/cancel")
    def cancel(space_id: int, run_id: int, who: Actor):
        return prims.actions.cancel(who, own(who, space_id), run_id)

    @app.post(base + "/runs/{run_id}/undo")
    def undo_run(space_id: int, run_id: int, who: Actor):
        return prims.actions.undo(who, own(who, space_id), run_id)

    # ---------- viewers, focus ----------

    @app.get(base + "/viewers")
    def viewers(space_id: int, who: Actor):
        space_id = view(who, space_id)
        return {
            "catalog": prims.viewers.catalog(),
            "placements": prims.viewers.placements(space_id),
            "focus": prims.viewers.focus(space_id),
        }

    @app.post(base + "/viewers")
    def place(space_id: int, body: PlaceIn, who: Actor):
        return prims.viewers.place(who, own(who, space_id), **body.model_dump())

    @app.get(base + "/viewers/{placement}")
    def placement(space_id: int, placement: int, who: Actor):
        return prims.viewers.placement(view(who, space_id), placement)

    @app.patch(base + "/viewers/{placement}")
    def move(space_id: int, placement: int, body: MoveIn, who: Actor):
        space_id = own(who, space_id)
        op = MoveViewer(op="move_viewer", placement=placement, **body.model_dump())
        core.apply(who, space_id, [op])
        return prims.viewers.placement(space_id, placement)

    @app.delete(base + "/viewers/{placement}")
    def remove(space_id: int, placement: int, who: Actor):
        space_id = own(who, space_id)
        event = core.apply(who, space_id, [RemoveViewer(op="remove_viewer", placement=placement)])
        return {"event_id": event["id"]}

    @app.put(base + "/viewers/{placement}/state")
    def viewer_state(space_id: int, placement: int, who: Actor, state: dict = Body(...)):  # noqa: B008
        return prims.viewers.save_state(who, own(who, space_id), placement, state)

    @app.post(base + "/viewers/{placement}/report")
    def report(space_id: int, placement: int, body: ReportIn, who: Actor):
        return prims.viewers.report(who, own(who, space_id), placement, body.kind, body.payload)

    @app.put(base + "/focus")
    def focus(space_id: int, body: FocusIn, who: Actor):
        return {"focus": prims.viewers.set_focus(who, own(who, space_id), body.anchor)}

    # ---------- widgets ----------

    @app.get(base + "/widgets")
    def widgets(space_id: int, who: Actor, status: str | None = None):
        return {"widgets": prims.widgets.widgets(view(who, space_id), status)}

    @app.get(base + "/widgets/rows")
    def rows(space_id: int, who: Actor):
        return {"rows": prims.widgets.rows(view(who, space_id))}

    @app.post(base + "/widgets/builtin/{name}")
    def install_builtin(space_id: int, name: str, who: Actor):
        return prims.widgets.install_builtin(who, own(who, space_id), name)

    @app.post(base + "/widgets/{widget_id}")
    def decide_widget(space_id: int, widget_id: int, body: InstallIn, who: Actor):
        return prims.widgets.decide(who, own(who, space_id), widget_id, body.install)

    @app.delete(base + "/widgets/{widget_id}")
    def remove_widget(space_id: int, widget_id: int, who: Actor):
        return prims.widgets.remove(who, own(who, space_id), widget_id)

    @app.post(base + "/widgets/{widget_id}/rules/{index}/fire")
    def fire(space_id: int, widget_id: int, index: int, who: Actor, body: FireIn | None = None):
        confirmed = body.confirmed if body else False
        return prims.widgets.fire(who, own(who, space_id), widget_id, index, confirmed)

    # ---------- chat, undo ----------

    @app.get(base + "/chat")
    def chat_info(space_id: int, who: Actor):
        view(who, space_id)
        return {"available": prims.chat.available()}

    @app.post(base + "/chat")
    def chat(space_id: int, body: ChatIn, who: Actor):
        return prims.chat.send(who, own(who, space_id), body.text, body.node)

    @app.post(base + "/undo/{event_id}")
    def undo_event(space_id: int, event_id: int, who: Actor):
        return prims.undo.undo(who, own(who, space_id), event_id)


__all__ = ["register_routes"]
