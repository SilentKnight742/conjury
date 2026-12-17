"""Conjury's primitives (the Dec 17 spec), built on the kernel.

The 12 blocks: cell, link, expression, operation, event, placement and
render atom are the kernel's (plus `expr`, the expression language); grant
levels, actions (with runs), viewers, environments and sources are here.
Storage has three layers: code on disk (`code`), understanding keyed by
content (`knowledge`) and cheap views (`knowledge`). Saving lives in
`buffers`; widgets (data bundles) in `widgets`; the in-app chat in `chat`.

`Prims(store, settings, connections)` builds the whole layer on a store.
"""

from . import builtin
from .actions import Actions
from .base import Core, PrimError
from .buffers import Buffers
from .chat import Chat
from .code import CodeIndex, Workspace
from .knowledge import Knowledge
from .undo import Undo
from .viewers import Viewers
from .widgets import Widgets


class Prims:
    def __init__(self, store, settings, connections):
        self.store = store
        self.settings = settings
        self.connections = connections
        self.core = Core(store, settings)
        self.workspace = Workspace(self.core)
        self.code = CodeIndex(self.core, self.workspace)
        self.knowledge = Knowledge(self.core, self.code)
        self.actions = Actions(self.core, self.workspace)
        self.buffers = Buffers(self.core, self.workspace, self.code)
        self.viewers = Viewers(self.core, self.code, self.buffers, self.actions, self.knowledge)
        self.widgets = Widgets(self.core, self.actions, self.viewers, self.knowledge)
        self.chat = Chat(self.core, self.actions, connections)
        self.undo = Undo(self.core, self.buffers, self.actions)
        builtin.register(self)

        def label(conn_id: int):
            row = store._one("SELECT label FROM agent_connections WHERE id = ?", (conn_id,))
            return row["label"] if row else None

        self.core.agent_label = label

    def shutdown(self):
        self.widgets.stop_timer()
        self.actions.shutdown()


__all__ = ["PrimError", "Prims"]
