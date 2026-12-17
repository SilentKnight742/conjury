"""Runtime settings, read from environment variables."""

import os
from dataclasses import dataclass, field

from dotenv import find_dotenv, load_dotenv

# The Vite dev server; browsers on any other origin are refused.
DEFAULT_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")
# Host headers the server answers to; any other is refused (DNS rebinding).
DEFAULT_HOSTS = ("127.0.0.1:8000", "localhost:8000")


@dataclass(frozen=True)
class Settings:
    db_path: str
    llm_provider: str  # "gemini" or "fake"
    gemini_api_key: str | None
    gemini_model: str
    # Where Claude Code reaches the MCP server (shown in the connect command).
    public_url: str = "http://127.0.0.1:8000"
    allowed_origins: tuple[str, ...] = field(default=DEFAULT_ORIGINS)
    allowed_hosts: tuple[str, ...] = field(default=DEFAULT_HOSTS)
    # A connection counts as connected for this long after its last call.
    agent_presence_s: int = 60
    # wait_for_user's longest wait: under Claude Code's 5-minute idle limit
    # for HTTP MCP calls (its per-server `timeout` must be raised to 300000).
    agent_wait_s: int = 240
    # With no message, entered node or decision for this long, the session
    # pauses: wait_for_user says so and the agent ends its turn.
    agent_idle_s: int = 600
    # Session limits per agent connection.
    agent_max_calls: int = 5000
    agent_max_writes: int = 2000
    agent_max_outlines: int = 10
    agent_max_messages: int = 500
    agent_max_gaps: int = 100
    agent_max_open_deletes: int = 20
    # Primitives (conjury.prims). When set, a space's workspace folder must be
    # inside this folder; unset, any existing folder the person names works.
    workspaces_root: str | None = None
    # The Claude Code binary the in-app chat runs headless (`claude -p`).
    claude_bin: str = "claude"
    # The longest an action's process may run.
    action_timeout_s: int = 600


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw else default


def load_settings() -> Settings:
    # Read .env from the working directory if present; real env vars win.
    load_dotenv(find_dotenv(usecwd=True), override=False)
    origins = os.environ.get("CONJURY_ALLOWED_ORIGINS")
    hosts = os.environ.get("CONJURY_ALLOWED_HOSTS")
    return Settings(
        db_path=os.environ.get("CONJURY_DB", "conjury.db"),
        workspaces_root=os.environ.get("CONJURY_WORKSPACES_ROOT") or None,
        claude_bin=os.environ.get("CONJURY_CLAUDE_BIN", "claude"),
        action_timeout_s=_int("CONJURY_ACTION_TIMEOUT_S", 600),
        llm_provider=os.environ.get("CONJURY_LLM", "gemini"),
        gemini_api_key=os.environ.get("GEMINI_API_KEY"),
        # Model names change often; override with CONJURY_GEMINI_MODEL.
        gemini_model=os.environ.get("CONJURY_GEMINI_MODEL", "gemini-3.5-flash-lite"),
        public_url=os.environ.get("CONJURY_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/"),
        allowed_origins=(
            tuple(o.strip() for o in origins.split(",") if o.strip())
            if origins
            else DEFAULT_ORIGINS
        ),
        allowed_hosts=(
            tuple(h.strip().lower() for h in hosts.split(",") if h.strip())
            if hosts
            else DEFAULT_HOSTS
        ),
        agent_presence_s=_int("CONJURY_AGENT_PRESENCE_S", 60),
        agent_wait_s=_int("CONJURY_AGENT_WAIT_S", 240),
        agent_idle_s=_int("CONJURY_AGENT_IDLE_S", 600),
        agent_max_calls=_int("CONJURY_AGENT_MAX_CALLS", 5000),
        agent_max_writes=_int("CONJURY_AGENT_MAX_WRITES", 2000),
        agent_max_outlines=_int("CONJURY_AGENT_MAX_OUTLINES", 10),
        agent_max_messages=_int("CONJURY_AGENT_MAX_MESSAGES", 500),
        agent_max_gaps=_int("CONJURY_AGENT_MAX_GAPS", 100),
        agent_max_open_deletes=_int("CONJURY_AGENT_MAX_OPEN_DELETES", 20),
    )
