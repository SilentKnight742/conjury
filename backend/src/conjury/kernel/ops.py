"""Operations: the smallest changes. Every write is a batch of these.

Anything that fails to parse here is a plain 422 (no event). Anything that
parses but breaks a rule against the current state is refused by `apply()`,
which records a refused event.

Within a batch, an operation can name something an earlier operation in the
same batch created: give the creating operation `ref: "n1"` and refer to it
as `"$n1"`.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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


class _Op(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CellAddr(_Op):
    """A cell's stable address: a record and one of its slots."""

    record: IdOrRef
    slot: SlotName


class Endpoint(_Op):
    """One end of a link, or a placement's target."""

    type: Literal["node", "record", "cell"]
    id: IdOrRef
    # Only for cells: the slot within the record `id`.
    slot: SlotName | None = None


class CreateNode(_Op):
    op: Literal["create_node"]
    ref: NewRef | None = None
    parent: IdOrRef
    title: Title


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
    source: Source | None = None
    derived_from: list[CellAddr] = Field(default_factory=list, max_length=MAX_DERIVED)


class Unlink(_Op):
    op: Literal["unlink"]
    link: IdOrRef


class Place(_Op):
    op: Literal["place"]
    ref: NewRef | None = None
    canvas: IdOrRef
    target: Endpoint
    x: Coord
    y: Coord
    w: Size = 300
    h: Size = 96
    layer: Annotated[int, Field(ge=0, le=1000, strict=True)] = 0
    section: Annotated[str, StringConstraints(max_length=80)] | None = None


class Unplace(_Op):
    op: Literal["unplace"]
    placement: IdOrRef


Operation = Annotated[
    CreateNode
    | RenameNode
    | MoveNode
    | DeleteNode
    | CreateRecord
    | SetCell
    | DeleteRecord
    | Link
    | Unlink
    | Place
    | Unplace,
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
