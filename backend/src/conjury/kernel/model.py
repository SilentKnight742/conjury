"""Cell kinds, shapes (record recipes) and link kinds.

A cell holds one value of one kind. A shape names a record's slots, each a
cell kind with constraints. Shapes and link kinds are blocks: registered in
code by us (mods add theirs in G4), never by agents.
"""

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

KINDS = (
    "text",
    "number",
    "date",
    "datetime",
    "duration",
    "boolean",
    "choice",
    "url",
    "email",
    "code",
    "empty",
)
Kind = Literal[
    "text",
    "number",
    "date",
    "datetime",
    "duration",
    "boolean",
    "choice",
    "url",
    "email",
    "code",
    "empty",
]
ENDPOINT_TYPES = ("node", "record", "cell")

TEXT_MAX = 20_000
CODE_MAX_BYTES = 64 * 1024
URL_MAX = 2048
EMAIL_MAX = 254
SLOT_NAME = r"^[a-z][a-z0-9_]{0,39}$"
NAME = r"^[a-z][a-z0-9_]{0,39}$"

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URL = re.compile(r"^https?://[^\s/?#]+[^\s]*$")


class InvalidValue(ValueError):
    """A value that does not fit its slot; `code` names the rule."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class Slot(BaseModel):
    """One named cell in a shape."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(pattern=SLOT_NAME)
    kind: Kind
    required: bool = False
    choices: tuple[str, ...] | None = None
    min: float | None = None
    max: float | None = None
    max_len: int | None = Field(default=None, ge=1, le=TEXT_MAX)
    unit: str | None = Field(default=None, max_length=20)
    language: str | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def _check(self):
        if (self.kind == "choice") != bool(self.choices):
            raise ValueError("choices are required for, and only for, choice slots")
        return self


@dataclass(frozen=True)
class Shape:
    id: int
    mod: str
    name: str
    version: int
    slots: tuple[Slot, ...]

    @property
    def key(self) -> str:
        return f"{self.mod}.{self.name}"

    def slot(self, name: str) -> Slot | None:
        return next((s for s in self.slots if s.name == name), None)

    def public(self) -> dict:
        return {
            "id": self.id,
            "key": self.key,
            "version": self.version,
            "slots": [s.model_dump(exclude_none=True) for s in self.slots],
        }


@dataclass(frozen=True)
class LinkKind:
    mod: str
    name: str
    from_types: tuple[str, ...] = ENDPOINT_TYPES
    to_types: tuple[str, ...] = ENDPOINT_TYPES
    acyclic: bool = False
    # At most this many links of this kind from one endpoint (None: no limit).
    max_out: int | None = None
    description: str = field(default="", compare=False)
    # A connection drawn on the map: "code" (solid) or "tooling" (dashed).
    # None: not drawn (touches, related, ...).
    style: Literal["code", "tooling"] | None = None

    @property
    def key(self) -> str:
        return f"{self.mod}.{self.name}"

    def public(self) -> dict:
        return {
            "key": self.key,
            "from_types": list(self.from_types),
            "to_types": list(self.to_types),
            "acyclic": self.acyclic,
            "max_out": self.max_out,
            "description": self.description,
            "style": self.style,
        }


ROOT = ""  # in NodeKind.under: the node may be a space's root


@dataclass(frozen=True)
class NodeKind:
    """A kind of node a mod declares (repo, area, part, file, item). `under`
    lists the kinds its parent may have (ROOT: it may be the root itself);
    None means anywhere."""

    mod: str
    name: str
    under: tuple[str, ...] | None = None
    # Display names: {"one": "area", "many": "areas"}.
    label: dict = field(default_factory=dict, compare=False)

    @property
    def key(self) -> str:
        return f"{self.mod}.{self.name}"

    def allows_parent(self, parent_kind: str | None) -> bool:
        if self.under is None:
            return True
        return (ROOT if parent_kind is None else parent_kind) in self.under

    def public(self) -> dict:
        return {
            "key": self.key,
            "under": list(self.under) if self.under is not None else None,
            "label": self.label or {"one": self.name, "many": self.name + "s"},
        }


CORE_NODE = NodeKind("core", "node")


def check_value(slot: Slot, value: Any) -> Any:
    """Validate `value` for `slot`; return it normalised, or raise InvalidValue."""
    name = slot.name
    if value is None:
        if slot.required:
            raise InvalidValue("cell.required", f"{name}: required")
        return None
    k = slot.kind
    if k == "empty":
        raise InvalidValue("cell.kind", f"{name}: must be empty (null)")
    if k == "boolean":
        if not isinstance(value, bool):
            raise InvalidValue("cell.kind", f"{name}: must be true or false")
        return value
    if k in ("number", "duration"):
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise InvalidValue("cell.kind", f"{name}: must be a number")
        if not math.isfinite(value) or abs(value) > 1e15:
            raise InvalidValue("cell.kind", f"{name}: must be a finite number")
        if k == "duration" and value < 0:
            raise InvalidValue("cell.range", f"{name}: a duration (seconds) cannot be negative")
        if slot.min is not None and value < slot.min:
            raise InvalidValue("cell.range", f"{name}: must be at least {slot.min:g}")
        if slot.max is not None and value > slot.max:
            raise InvalidValue("cell.range", f"{name}: must be at most {slot.max:g}")
        return value
    if not isinstance(value, str):
        raise InvalidValue("cell.kind", f"{name}: must be a string")
    if k == "text":
        limit = slot.max_len or TEXT_MAX
        if len(value) > limit:
            raise InvalidValue("cell.too_long", f"{name}: at most {limit} characters")
        if slot.required and not value.strip():
            raise InvalidValue("cell.required", f"{name}: required")
        return value
    if k == "code":
        if len(value.encode("utf-8")) > CODE_MAX_BYTES:
            raise InvalidValue("cell.too_long", f"{name}: code is limited to 64 KB")
        return value
    if k == "choice":
        if value not in (slot.choices or ()):
            raise InvalidValue("cell.choice", f"{name}: must be one of {', '.join(slot.choices)}")
        return value
    if k == "url":
        if len(value) > URL_MAX or not _URL.match(value):
            raise InvalidValue("cell.kind", f"{name}: must be an http(s) URL")
        return value
    if k == "email":
        if len(value) > EMAIL_MAX or not _EMAIL.match(value):
            raise InvalidValue("cell.kind", f"{name}: must be an email address")
        return value
    if k == "date":
        try:
            if not _DATE.match(value):
                raise ValueError
            return date.fromisoformat(value).isoformat()
        except ValueError:
            raise InvalidValue("cell.kind", f"{name}: must be a date (YYYY-MM-DD)") from None
    if k == "datetime":
        try:
            if not _DATETIME.match(value):
                raise ValueError
            return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
        except ValueError:
            raise InvalidValue(
                "cell.kind",
                f"{name}: must be an ISO date-time with a time zone, e.g. 2026-12-12T09:30:00Z",
            ) from None
    raise InvalidValue("cell.kind", f"{name}: unknown kind {k}")  # pragma: no cover


# ---------- the core blocks every space has ----------

CORE_SHAPES: list[tuple[str, str, list[dict]]] = [
    (
        "core",
        "brief",
        [
            {"name": "text", "kind": "text", "required": True, "max_len": 4000},
            {"name": "repo", "kind": "url"},
        ],
    ),
    (
        "core",
        "note",
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "body", "kind": "text"},
        ],
    ),
]

CORE_LINK_KINDS = [
    LinkKind(
        "core", "related", description="Two things are related; direction carries no meaning."
    ),
    LinkKind("core", "references", description="The source refers to the target."),
]
