"""The blocks every Conjury store has beyond the kernel's own: the agent
conversation shapes, and the code mod (node kinds, shapes, link kinds,
attention rules, default widgets). Register them the same way on every
store: a replay store needs the same shape ids."""

from .agent import register_shapes
from .kernel import Store
from .mods import code


def register_blocks(store: Store):
    register_shapes(store)
    code.register(store)
