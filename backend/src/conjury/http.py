"""Small HTTP helpers kept from the earlier product: model-error status
mapping and server-sent-event framing (used again from G3, for the live UI)."""

import json

from .llm import LLMError, ModelBusy, RateLimited


def error_status(exc: LLMError) -> int:
    """The HTTP status a model failure maps to: 429 rate limited, 503 model
    busy (both retryable, with Retry-After), else 502."""
    if isinstance(exc, RateLimited):
        return 429
    if isinstance(exc, ModelBusy):
        return 503
    return 502


def sse(event: str, data: dict, ident: int | None = None) -> str:
    head = f"id: {ident}\n" if ident is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data)}\n\n"
