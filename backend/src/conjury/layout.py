"""Where things go on a canvas when the agent adds them. The agent never
gives coordinates: it names a section (or a size for a new one), and these
functions pick the first free place on the 20 px grid, row by row, so
sections spread out and objects never overlap. Nothing here moves what is
already placed; only the person moves things.
"""

from dataclasses import dataclass

GRID = 20
GAP = 20  # between objects in a section
PAD = 20  # inside a section's border
HEAD = 40  # a section's title row
SECTION_GAP = 60  # between sections
ROW_WIDTH = 2000  # sections wrap to a new row past this width
TEMP_OFFSET = 120  # a temporary section sits this far right of everything

# A section's size is fixed when it is made.
# s: one card; m: three tiles a row, two rows; l and xl: a code card and more.
SECTION_SIZES = {"s": (340, 240), "m": (680, 300), "l": (1000, 480), "xl": (1000, 900)}

# Each canvas view's size (docs/design/rules.md section 6).
OBJECT_SIZES = {
    "card": (300, 160),
    "flow": (600, 120),
    "command": (300, 60),
    "node": (200, 80),
    "file": (200, 80),
    "excerpt": (300, 140),
    "outside": (200, 80),
    "stub": (200, 80),
    "code": (560, 420),
    "list": (300, 200),
}


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    def clashes(self, other: "Rect", gap: int) -> bool:
        return (
            self.x < other.x + other.w + gap
            and other.x < self.x + self.w + gap
            and self.y < other.y + other.h + gap
            and other.y < self.y + self.h + gap
        )


def _snap(v: int) -> int:
    return -(-v // GRID) * GRID  # up to the grid


def _first_free(
    taken: list[Rect], w: int, h: int, gap: int, x0: int, y0: int, max_x: int, max_y: int | None
) -> tuple[int, int] | None:
    xs = sorted({x0} | {_snap(r.x + r.w + gap) for r in taken})
    ys = sorted({y0} | {_snap(r.y + r.h + gap) for r in taken})
    for y in ys:
        for x in xs:
            if x + w > max_x or (max_y is not None and y + h > max_y):
                continue
            spot = Rect(x, y, w, h)
            if not any(spot.clashes(r, gap) for r in taken):
                return x, y
    return None


def place_section(taken: list[Rect], size: str) -> Rect:
    """A new section of `size` at the first free place, row by row."""
    w, h = SECTION_SIZES[size]
    spot = _first_free(taken, w, h, SECTION_GAP, 0, 0, max(ROW_WIDTH, w), None)
    if spot is None:  # pragma: no cover - rows are unbounded downwards
        raise RuntimeError("no place for a section")
    return Rect(*spot, w, h)


def place_temporary(taken: list[Rect], size: str) -> Rect:
    """A temporary section: to the right of everything, at the top."""
    w, h = SECTION_SIZES[size]
    right = max((r.x + r.w for r in taken), default=0)
    return Rect(_snap(right + TEMP_OFFSET) if taken else 0, 0, w, h)


def place_object(section: Rect, taken: list[Rect], view: str) -> Rect | None:
    """An object of `view` inside a section (coordinates relative to it), or
    None when it does not fit."""
    w, h = OBJECT_SIZES[view]
    spot = _first_free(taken, w, h, GAP, PAD, HEAD, section.w - PAD, section.h - PAD)
    return Rect(*spot, w, h) if spot else None
