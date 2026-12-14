"""The conversation between a person and their agent, stored as records of
reserved `core.*` shapes, so every question, outline, decision, message,
gap and delete request is an event like any other change.

Agents never write these shapes through the general tools; only the
dedicated MCP tools write them, and only in the forms those tools allow.
"""

from ..kernel import LinkKind, Store

QUESTION = "core.question"
OUTLINE = "core.outline"
ITEM = "core.outline_item"
MESSAGE = "core.message"
GAP = "core.gap"
DELETE_REQUEST = "core.delete_request"
BUILT = "core.built"
# The person entered a node: their go-ahead to map its next layer lightly.
VISIT = "core.visit"
MAPPED = "core.mapped"
# Working on code: a task the person approved, an edit outside its files the
# agent asks for, and the handoff (what changed, checked against the scope).
TASK = "core.task"
SCOPE_REQUEST = "core.scope_request"
HANDOFF = "core.handoff"

RESERVED_SHAPES = {
    QUESTION,
    OUTLINE,
    ITEM,
    MESSAGE,
    GAP,
    DELETE_REQUEST,
    VISIT,
    TASK,
    SCOPE_REQUEST,
    HANDOFF,
}
RESERVED_LINKS = {BUILT, MAPPED}

SHAPES: list[tuple[str, list[dict]]] = [
    (
        "question",
        [
            {"name": "text", "kind": "text", "required": True, "max_len": 300},
            {"name": "why", "kind": "text", "max_len": 200},
            # One choice per line (cells hold one value).
            {"name": "choices", "kind": "text", "max_len": 600},
            {"name": "free_text", "kind": "boolean"},
            {"name": "round", "kind": "number", "min": 0},
            {"name": "answer", "kind": "text", "max_len": 1000},
        ],
    ),
    (
        "outline",
        [
            {"name": "kind", "kind": "choice", "choices": ["initial", "addition"]},
            {
                "name": "status",
                "kind": "choice",
                "required": True,
                "choices": ["proposed", "approved", "declined", "superseded"],
            },
            # JSON: [{"title", "reason"}]
            {"name": "left_out", "kind": "text", "max_len": 6000},
            {"name": "note", "kind": "text", "max_len": 1000},
        ],
    ),
    (
        "outline_item",
        [
            # Items belong to the outline created in the same event.
            {"name": "position", "kind": "number", "min": 0},
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            # The root itself (its own row: "what the repo is").
            {"name": "root", "kind": "boolean"},
            # Where it goes: an existing node, or an earlier item (its position).
            {"name": "parent_node", "kind": "number"},
            {"name": "parent_item", "kind": "number"},
            {"name": "reason", "kind": "text", "required": True, "max_len": 200},
            {"name": "contents", "kind": "text", "max_len": 400},
            # JSON list of sources
            {"name": "sources", "kind": "text", "max_len": 2000},
            {"name": "deferred", "kind": "boolean"},
            {
                "name": "status",
                "kind": "choice",
                "required": True,
                "choices": ["proposed", "approved", "removed"],
            },
            {"name": "note", "kind": "text", "max_len": 1000},
        ],
    ),
    (
        "message",
        [
            {"name": "text", "kind": "text", "required": True, "max_len": 4000},
            {"name": "kind", "kind": "choice", "choices": ["user", "reply", "action"]},
            {"name": "reply_to", "kind": "number"},
            # What it refers to: canvas objects (placement ids, JSON list),
            # drawn as numbered wing cards when the thread is open.
            {"name": "refs", "kind": "text", "max_len": 400},
            # A card under the reply: the widget it built, or the gap it hit.
            {"name": "widget", "kind": "number"},
            {"name": "gap", "kind": "number"},
            # A task, scope request or handoff this message carries as a card.
            {"name": "card", "kind": "number"},
        ],
    ),
    (
        "gap",
        [
            {"name": "asked_for", "kind": "text", "required": True, "max_len": 300},
            {
                "name": "missing",
                "kind": "choice",
                "required": True,
                "choices": ["view", "tool", "write", "expr", "connector"],
            },
            {"name": "node", "kind": "number"},
            {"name": "words", "kind": "text", "max_len": 1000},
            {"name": "did_instead", "kind": "text", "max_len": 500},
            {"name": "status", "kind": "choice", "choices": ["open", "wont_do", "done"]},
        ],
    ),
    (
        "visit",
        [
            # The node entered (the record's home is that node too).
            {"name": "node", "kind": "number", "required": True},
        ],
    ),
    (
        "delete_request",
        [
            {
                "name": "target_type",
                "kind": "choice",
                "required": True,
                "choices": ["node", "record", "link"],
            },
            {"name": "target_id", "kind": "number", "required": True},
            {"name": "summary", "kind": "text", "max_len": 300},
            {"name": "reason", "kind": "text", "required": True, "max_len": 500},
            {
                "name": "status",
                "kind": "choice",
                "required": True,
                "choices": ["pending", "confirmed", "declined"],
            },
        ],
    ),
]


SHAPES += [
    (
        "task",
        [
            {"name": "issue", "kind": "number", "min": 1},
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            # The files the task may change, one repo path per line.
            {"name": "files", "kind": "text", "required": True, "max_len": 4000},
            {"name": "plan", "kind": "text", "max_len": 2000},
            {"name": "reason", "kind": "text", "max_len": 500},
            {
                "name": "status",
                "kind": "choice",
                "required": True,
                "choices": ["proposed", "approved", "declined", "running", "handed_off"],
            },
            # The task session's connection, once the person starts it.
            {"name": "connection", "kind": "number"},
        ],
    ),
    (
        "scope_request",
        [
            {"name": "task", "kind": "number", "required": True},
            {"name": "files", "kind": "text", "required": True, "max_len": 2000},
            {"name": "reason", "kind": "text", "required": True, "max_len": 500},
            {
                "name": "status",
                "kind": "choice",
                "required": True,
                "choices": ["pending", "approved", "declined"],
            },
        ],
    ),
    (
        "handoff",
        [
            {"name": "task", "kind": "number", "required": True},
            # `git diff --stat` as the agent reported it.
            {"name": "stat", "kind": "text", "required": True, "max_len": 6000},
            # Conjury's check: changed files outside the scope, one per line.
            {"name": "outside", "kind": "text", "max_len": 4000},
            {"name": "files", "kind": "text", "max_len": 4000},
            {"name": "branch", "kind": "text", "max_len": 120},
            {"name": "summary", "kind": "text", "max_len": 1000},
        ],
    ),
]


def register(store: Store):
    for name, slots in SHAPES:
        store.register_shape("core", name, slots)
    store.register_link_kind(
        LinkKind(
            "core",
            "built",
            from_types=("node",),
            to_types=("record",),
            max_out=1,
            description="This node was built from that approved outline item.",
        )
    )
    store.register_link_kind(
        LinkKind(
            "core",
            "mapped",
            from_types=("node",),
            to_types=("record",),
            max_out=1,
            description="This node was mapped when the person entered its parent (a visit).",
        )
    )
    store.hidden_shapes |= RESERVED_SHAPES
    store.shape_labels.setdefault("core.note", {"one": "note", "many": "notes"})
