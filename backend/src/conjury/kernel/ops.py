"""Operations: the smallest changes. Every write is a batch of these.

Anything that fails to parse here is a plain 422 (no event). Anything that
parses but breaks a rule against the current state is refused by `apply()`,
which records a refused event.

Within a batch, an operation can name something an earlier operation in the
same batch created: give the creating operation `ref: "n1"` and refer to it
as `"$n1"`.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

MAX_ID = 2**63 - 1
MAX_OPS = 200
MAX_CELLS = 64
MAX_DERIVED = 50
COORD = 1_000_000

Id = Annotated[int, Field(ge=1, le=MAX_ID, strict=True)]
Ref = Annotated[str, StringConstraints(pattern=r"^\$[A-Za-z0-9_]{1,32}$")]
IdOrRef = Id | Ref
NewRef = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_]{1,32}$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
SlotName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
# "mod.name", optionally pinned: "mod.name@2"
ShapeKey = Annotated[
    str,
    StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}\.[a-z][a-z0-9_]{0,39}(@[1-9][0-9]{0,5})?$"),
]
KindKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}\.[a-z][a-z0-9_]{0,39}$")]
# Where an outside value came from, e.g. "github:owner/repo#431".
Source = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Coord = Annotated[int, Field(ge=-COORD, le=COORD, strict=True)]
Size = Annotated[int, Field(ge=1, le=100_000, strict=True)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class _Op(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CellAddr(_Op):
    """A cell's stable address: a record and one of its slots."""

    record: IdOrRef
    slot: SlotName


class Endpoint(_Op):
    """One end of a link, or a placement's target (only placements take widgets)."""

    type: Literal["node", "record", "cell", "widget"]
    id: IdOrRef
    # Only for cells: the slot within the record `id`.
    slot: SlotName | None = None


# Fog: a `light` node is mapped by name and counts only; `mapped` has its
# next layer.
Explored = Literal["light", "mapped"]


class CreateNode(_Op):
    op: Literal["create_node"]
    ref: NewRef | None = None
    parent: IdOrRef
    title: Title
    # A node kind a mod registered ("code.area"); none means "core.node".
    kind: KindKey | None = None
    explored: Explored | None = None


class SetNode(_Op):
    """Change a node's kind or how far it is mapped."""

    op: Literal["set_node"]
    node: IdOrRef
    kind: KindKey | None = None
    explored: Explored | None = None

    @model_validator(mode="after")
    def _some(self):
        if self.kind is None and self.explored is None:
            raise ValueError("set_node changes kind, explored or both")
        return self


class RenameNode(_Op):
    op: Literal["rename_node"]
    node: IdOrRef
    title: Title


class MoveNode(_Op):
    op: Literal["move_node"]
    node: IdOrRef
    parent: IdOrRef


class DeleteNode(_Op):
    op: Literal["delete_node"]
    node: IdOrRef


class CreateRecord(_Op):
    op: Literal["create_record"]
    ref: NewRef | None = None
    node: IdOrRef
    shape: ShapeKey
    cells: dict[SlotName, Any] = Field(default_factory=dict, max_length=MAX_CELLS)
    source: Source | None = None
    derived_from: list[CellAddr] = Field(default_factory=list, max_length=MAX_DERIVED)


class SetCell(_Op):
    op: Literal["set_cell"]
    record: IdOrRef
    slot: SlotName
    value: Any = None
    source: Source | None = None
    derived_from: list[CellAddr] = Field(default_factory=list, max_length=MAX_DERIVED)


class DeleteRecord(_Op):
    op: Literal["delete_record"]
    record: IdOrRef


class Link(_Op):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    op: Literal["link"]
    ref: NewRef | None = None
    kind: KindKey
    from_: Endpoint = Field(alias="from")
    to: Endpoint
    # What flows along it, shown on the map: "execute(sql)", "calls (PyO3)".
    label: Label | None = None
    source: Source | None = None
    derived_from: list[CellAddr] = Field(default_factory=list, max_length=MAX_DERIVED)


class Unlink(_Op):
    op: Literal["unlink"]
    link: IdOrRef


# A canvas object's block (docs/design/blocks.md): which block draws it. Mods
# register their blocks; the store checks the key and the block's fields.
BlockKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
# The footer of an object that isn't code: which widget made it.
MadeBy = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
SECTION_MAX_OBJECTS = 12
SECTION_MIN_W, SECTION_MAX_W = 240, 2400
COLUMNS_MAX = 6
# The narrowest an object may be: (width - 32 - (columns - 1) * 12) / columns.
OBJECT_MIN_W = 180


class Place(_Op):
    op: Literal["place"]
    ref: NewRef | None = None
    canvas: IdOrRef
    target: Endpoint
    # A node on its parent's map (no section). Canvas objects (with a section)
    # have no coordinates: the app lays them out in order.
    x: Coord = 0
    y: Coord = 0
    w: Size = 300
    h: Size = 96
    layer: Annotated[int, Field(ge=0, le=1000, strict=True)] = 0
    # G3's free-text section name (the G3 frame only; replaced by section_id).
    section: Annotated[str, StringConstraints(max_length=80)] | None = None
    # A canvas object: a node or record shown in a section of `canvas`, drawn
    # by `view` (a block key), with `made_by` as its footer.
    section_id: IdOrRef | None = None
    view: BlockKey | None = None
    made_by: MadeBy | None = None


class PlaceNodeCard(_Op):
    """A child node's card on its parent's canvas, beside the sections it
    touches (drawn with dashed connectors to them)."""

    op: Literal["place_node_card"]
    canvas: IdOrRef
    node: IdOrRef
    touches: list[IdOrRef] = Field(default_factory=list, max_length=6)


class CreateSection(_Op):
    """A dotted region on a node's canvas, stored as intent: its width and
    columns, and the section it comes `after` (growth pushes the sections
    below down). The app lays it out; only the person moves or sizes it.
    `temporary` sections (a widget's result) go when their widget does."""

    op: Literal["create_section"]
    ref: NewRef | None = None
    canvas: IdOrRef
    title: Title
    # What made it: "Files widget · 9 files", "Explainer · how the areas fit".
    sub: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    width: Annotated[int, Field(ge=SECTION_MIN_W, le=SECTION_MAX_W, strict=True)] = 820
    columns: Annotated[int, Field(ge=1, le=COLUMNS_MAX, strict=True)] = 2
    after: IdOrRef | None = None
    temporary: bool = False
    widget: IdOrRef | None = None

    @model_validator(mode="after")
    def _columns_fit(self):
        if (self.width - 32 - (self.columns - 1) * 12) / self.columns < OBJECT_MIN_W:
            raise ValueError(f"{self.columns} columns don't fit in {self.width} px")
        return self


class MoveSection(_Op):
    """The person moved a section (x, y), or sized it (w, h), or pressed Grow
    to fit (grow: drop their size)."""

    op: Literal["move_section"]
    section: IdOrRef
    x: Coord | None = None
    y: Coord | None = None
    w: Annotated[int, Field(ge=SECTION_MIN_W, le=20_000, strict=True)] | None = None
    h: Annotated[int, Field(ge=60, le=100_000, strict=True)] | None = None
    grow: bool = False
    # Keep on canvas: a temporary section becomes a lasting one.
    keep: bool = False

    @model_validator(mode="after")
    def _one_change(self):
        moved = (self.x is None) != (self.y is None)
        sized = (self.w is None) != (self.h is None)
        if moved or sized:
            raise ValueError("x and y come together, and so do w and h")
        if self.x is None and self.w is None and not self.grow and not self.keep:
            raise ValueError("move (x, y), size (w, h), grow or keep")
        if self.grow and self.w is not None:
            raise ValueError("grow drops your size; don't give one")
        return self


class DeleteSection(_Op):
    op: Literal["delete_section"]
    section: IdOrRef


class Unplace(_Op):
    op: Literal["unplace"]
    placement: IdOrRef


# The kit's views (docs/design): what a widget can render.
VIEWS = ("card", "list", "checklist", "map", "notes", "table", "metric")
View = Literal["card", "list", "checklist", "map", "notes", "table", "metric"]
Scalar = (
    Annotated[str, StringConstraints(max_length=500)]
    | Annotated[int, Field(ge=-(10**15), le=10**15)]
    | Annotated[float, Field(allow_inf_nan=False)]
    | bool
    | None
)
QUERY_MAX = 200


class QuerySpec(_Op):
    """Records by shape, node (with or without descendants) or link; with
    equality filters, an order, a limit, or counts. No expressions yet."""

    node: IdOrRef
    descendants: bool = False
    shape: ShapeKey | None = None
    linked_to: Endpoint | None = None
    link_kind: KindKey | None = None
    where: dict[SlotName, Scalar] = Field(default_factory=dict, max_length=10)
    order_by: SlotName | None = None
    desc: bool = False
    limit: Annotated[int, Field(ge=1, le=QUERY_MAX, strict=True)] = 50
    count: bool = False
    group_by: SlotName | None = None


class Binding(_Op):
    """What a widget shows: a query, or chosen records."""

    query: QuerySpec | None = None
    records: list[IdOrRef] | None = Field(default=None, min_length=1, max_length=50)

    @model_validator(mode="after")
    def _one(self):
        if (self.query is None) == (self.records is None):
            raise ValueError("a binding is either a query or a list of records")
        return self


class WidgetConfig(_Op):
    """Which slot fills which part of a view. A slot left out falls back to
    the slot-name conventions (title/path/name, reason/detail/summary, done,
    kind, code, hot_line); mods set this map explicitly."""

    main: SlotName | None = None  # the row's or card's main line
    sub: SlotName | None = None  # the line under it
    meta: SlotName | None = None  # a small mono line above (e.g. "#431 · open")
    body: SlotName | None = None  # longer text (a card's bullets: one per line)
    done: SlotName | None = None  # checklist tick (boolean)
    badge: SlotName | None = None  # a small tag (map: file kind; list: state)
    code: SlotName | None = None  # a code excerpt (record window)
    hot_line: SlotName | None = None  # the excerpt line that matters
    quote: SlotName | None = None  # a quoted outside line (card)
    # The flyout's filter chips: one per value of this slot (comma-separated
    # values count once each), plus "All".
    filter: SlotName | None = None
    # A widget built in the chat: the tested blocks it is made from.
    made_from: list[Label] | None = Field(default=None, max_length=8)


# A widget's rail icon: one of these names, drawn by the app (never a URL or
# markup from an agent).
ICONS = (
    "issues",
    "plan",
    "tests",
    "search",
    "navigator",
    "activity",
    "overview",
    "guide",
    "path",
    "file",
    "explain",
    "history",
    "gather",
    "list",
    "note",
    "flag",
    "chart",
    "link",
    "people",
    "package",
)
Icon = Literal[
    "issues",
    "plan",
    "tests",
    "search",
    "navigator",
    "activity",
    "overview",
    "guide",
    "path",
    "file",
    "explain",
    "history",
    "gather",
    "list",
    "note",
    "flag",
    "chart",
    "link",
    "people",
    "package",
]
# Where a widget is available: everywhere in the space, inside its node (and
# deeper), or while a resource is selected. Task scope arrives with tasks (G3.5b).
Scope = Literal["universal", "layer", "resource"]
Badge = Literal["count", "steps"]


class Overlay(_Op):
    """What an asked widget draws on the map and canvas while it exists: a tag
    on each thing its records link to with `link_kind` ("#{number}"), and a
    badge on the map node that holds them ("{n} issue{s}")."""

    link_kind: KindKey
    tag: Label
    badge: Label | None = None


class CreateWidget(_Op):
    op: Literal["create_widget"]
    ref: NewRef | None = None
    node: IdOrRef
    view: View
    title: Title
    binding: Binding
    config: WidgetConfig | None = None
    scope: Scope = "layer"
    # Only in layers of this node kind ("code.file"); none: any kind.
    layer_kind: KindKey | None = None
    # For resource scope: the node or record it belongs to.
    resource: Endpoint | None = None
    icon: Icon = "list"
    badge: Badge | None = None
    overlay: Overlay | None = None
    # The chat message (a record) that asked for it.
    asked_in: IdOrRef | None = None

    @model_validator(mode="after")
    def _resource(self):
        if (self.scope == "resource") != (self.resource is not None):
            raise ValueError("a resource is given for, and only for, resource scope")
        if self.resource is not None and self.resource.type not in ("node", "record"):
            raise ValueError("a widget's resource is a node or a record")
        return self


class UpdateWidget(_Op):
    op: Literal["update_widget"]
    widget: IdOrRef
    title: Title | None = None
    binding: Binding | None = None
    config: WidgetConfig | None = None


class DeleteWidget(_Op):
    op: Literal["delete_widget"]
    widget: IdOrRef


Operation = Annotated[
    CreateNode
    | RenameNode
    | MoveNode
    | DeleteNode
    | CreateRecord
    | SetCell
    | DeleteRecord
    | SetNode
    | Link
    | Unlink
    | Place
    | PlaceNodeCard
    | Unplace
    | CreateSection
    | MoveSection
    | DeleteSection
    | CreateWidget
    | UpdateWidget
    | DeleteWidget,
    Field(discriminator="op"),
]


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operations: list[Operation] = Field(min_length=1, max_length=MAX_OPS)
    # The event that led to this batch (same space).
    cause: Id | None = None


def dump(op: BaseModel) -> dict:
    """An operation as stored in an event (submitted form)."""
    return op.model_dump(mode="json", by_alias=True, exclude_none=True)
