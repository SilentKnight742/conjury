"""The code mod's playbook: the agent's instructions, one versioned markdown
file, served in get_brief, as the MCP resource conjury://playbook and through
the MCP prompts that start a mapping or a task session."""

from functools import cache
from pathlib import Path

from ..kernel import Store

PATH = Path(__file__).with_name("code_playbook.md")


@cache
def _source() -> tuple[int, str]:
    text = PATH.read_text(encoding="utf-8")
    head, _, body = text.removeprefix("---\n").partition("\n---\n")
    meta = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
    return int(meta["version"]), body.strip()


def version() -> int:
    return _source()[0]


def blocks_appendix(store: Store) -> str:
    """The blocks the agent may place, from the registered blocks, so the
    list cannot drift from what Conjury draws."""
    lines = ["## The blocks you may place (from list_shapes)", ""]
    for key, b in sorted(store.blocks.items()):
        draws = sorted(b["shapes"]) + sorted(b["node_kinds"])
        need = ", ".join(b["required"]) or "-"
        footer = "; made_by required" if b["footer"] else ""
        lines.append(f"- `{key}`: draws {', '.join(draws) or '-'}; needs {need}{footer}")
    return "\n".join(lines)


def text(store: Store) -> str:
    return f"{_source()[1]}\n\n{blocks_appendix(store)}\n"


def playbook(store: Store) -> dict:
    return {"version": version(), "text": text(store)}
