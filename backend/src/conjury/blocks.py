"""The blocks every Conjury store has beyond the kernel's own: the agent
conversation shapes, and the contributor mod (shapes, link kinds, attention
rules). Register them the same way on every store: a replay store needs the
same shape ids."""

from .agent import register_shapes
from .kernel import Store
from .mods import contributor


def register_blocks(store: Store):
    register_shapes(store)
    contributor.register(store)
