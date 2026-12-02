"""The agent layer: connections, the conversation (questions, outlines,
messages, gaps, delete requests) and the outline gate, on top of the kernel."""

from .connections import Connection, Connections, LimitReached, Unauthorised
from .desk import AgentOffline, Desk, DeskError
from .shapes import register as register_shapes

__all__ = [
    "AgentOffline",
    "Connection",
    "Connections",
    "Desk",
    "DeskError",
    "LimitReached",
    "Unauthorised",
    "register_shapes",
]
