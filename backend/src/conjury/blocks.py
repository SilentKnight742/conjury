"""The blocks every Conjury store has beyond the kernel's own: the agent
conversation shapes. Register them the same way on every store (a replay
store needs the same shape ids). Mods add theirs in G4."""

from .agent import register_shapes
from .kernel import Store


def register_blocks(store: Store):
    register_shapes(store)
