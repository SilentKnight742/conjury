"""The contributor mod's blocks: shapes, link kinds and attention rules for
making a first contribution to a GitHub repo.

Brought forward from G4 so the G3 screens have real records to show; G4
adds the agent instructions, docs/run.md and the real run. Every value an
agent writes here from GitHub carries a `github:` source and is marked
outside.
"""

from ..attention import Rule, register_rules
from ..kernel import LinkKind, Store

MOD = "contrib"

SHAPES: list[tuple[str, dict[str, str], list[dict]]] = [
    (
        "repository",
        {"one": "repository", "many": "repositories"},
        [
            {"name": "name", "kind": "text", "required": True, "max_len": 200},
            {"name": "url", "kind": "url"},
            # One line each: what the repo is.
            {"name": "lines", "kind": "text", "max_len": 2000},
        ],
    ),
    (
        "area",
        {"one": "area", "many": "areas"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "summary", "kind": "text", "max_len": 2000},
        ],
    ),
    (
        "issue",
        {"one": "issue", "many": "issues"},
        [
            {"name": "number", "kind": "number", "required": True, "min": 1},
            {"name": "title", "kind": "text", "required": True, "max_len": 300},
            {"name": "state", "kind": "choice", "choices": ["open", "closed"]},
            # "#431 · open · by @jlin, 9 days ago"
            {"name": "byline", "kind": "text", "max_len": 200},
            # Comma-separated, as on GitHub.
            {"name": "labels", "kind": "text", "max_len": 300},
            # One line each: the discussion, in short.
            {"name": "summary", "kind": "text", "max_len": 2000},
            {"name": "why_fits", "kind": "text", "max_len": 300},
            {"name": "rank", "kind": "number", "min": 1},
            {"name": "maintainer", "kind": "text", "max_len": 100},
            {"name": "maintainer_reply", "kind": "text", "max_len": 1000},
            {"name": "replied_at", "kind": "datetime"},
            {"name": "reply_gist", "kind": "text", "max_len": 200},
            {"name": "has_pr", "kind": "boolean"},
            {"name": "pr_note", "kind": "text", "max_len": 200},
            {"name": "picked", "kind": "boolean"},
            {"name": "url", "kind": "url"},
        ],
    ),
    (
        "pull_request",
        {"one": "pull request", "many": "pull requests"},
        [
            {"name": "number", "kind": "number", "required": True, "min": 1},
            {"name": "title", "kind": "text", "required": True, "max_len": 300},
            {"name": "state", "kind": "choice", "choices": ["open", "merged", "closed"]},
            # How it relates here: "same file · a pattern to copy".
            {"name": "relation", "kind": "text", "max_len": 300},
            {"name": "url", "kind": "url"},
        ],
    ),
    (
        "code_reference",
        {"one": "file", "many": "files"},
        [
            {"name": "path", "kind": "text", "required": True, "max_len": 500},
            {"name": "name", "kind": "text", "max_len": 200},
            {"name": "kind", "kind": "text", "max_len": 10},
            {"name": "role", "kind": "text", "max_len": 300},
            {"name": "symbol", "kind": "text", "max_len": 200},
            {"name": "line", "kind": "number", "min": 1},
            {"name": "excerpt", "kind": "code"},
            {"name": "excerpt_start", "kind": "number", "min": 1},
            {"name": "hot_line", "kind": "number", "min": 1},
            {"name": "reading", "kind": "text", "max_len": 1000},
            {"name": "changed_on_main", "kind": "boolean"},
            {"name": "change_note", "kind": "text", "max_len": 300},
            {"name": "url", "kind": "url"},
        ],
    ),
    (
        "guide",
        {"one": "guide item", "many": "guide items"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 300},
            {"name": "kind", "kind": "choice", "choices": ["step", "command", "rule"]},
            {"name": "detail", "kind": "text", "max_len": 1000},
            {"name": "important", "kind": "boolean"},
        ],
    ),
    (
        "plan_step",
        {"one": "plan step", "many": "plan steps"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 300},
            {"name": "detail", "kind": "text", "max_len": 500},
            {"name": "position", "kind": "number", "min": 0},
            {"name": "done", "kind": "boolean"},
            {"name": "done_note", "kind": "text", "max_len": 300},
            # Who does a step that leaves your machine.
            {"name": "who", "kind": "text", "max_len": 200},
        ],
    ),
    (
        "note",
        {"one": "note", "many": "notes"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "body", "kind": "text", "max_len": 4000},
        ],
    ),
]

LINK_KINDS = [
    LinkKind(MOD, "touches", description="A record touches a file or a symbol."),
    LinkKind(
        MOD,
        "fixes",
        from_types=("record",),
        to_types=("record",),
        description="A pull request fixes an issue.",
    ),
    LinkKind(MOD, "related", description="Related work: same file, same class."),
    LinkKind(MOD, "part_of", acyclic=True, max_out=1, description="Part of something larger."),
]

RULES = [
    Rule(
        "contrib.maintainer_replied",
        f"{MOD}.issue",
        "replied_at",
        "within_hours",
        "needs_you",
        "{maintainer} replied on #{number}",
        value=72,
        detail="{reply_gist}",
        quote="{maintainer_reply}",
        description="A maintainer replied on an issue you are looking at.",
    ),
    Rule(
        "contrib.pr_opened",
        f"{MOD}.issue",
        "has_pr",
        "truthy",
        "watch",
        "#{number} got a PR",
        detail="{pr_note}",
        description="Someone else opened a PR for the issue.",
    ),
    Rule(
        "contrib.rule",
        f"{MOD}.guide",
        "important",
        "truthy",
        "watch",
        "{title}",
        detail="{detail}",
        description="A contribution rule to follow.",
    ),
    Rule(
        "contrib.changed",
        f"{MOD}.code_reference",
        "changed_on_main",
        "truthy",
        "changed",
        "{name} changed on main",
        detail="{change_note}",
        description="A mapped file changed on the default branch.",
    ),
]


def register(store: Store):
    for name, labels, slots in SHAPES:
        store.register_shape(MOD, name, slots)
        store.shape_labels[f"{MOD}.{name}"] = labels
    for kind in LINK_KINDS:
        store.register_link_kind(kind)
    register_rules(store, RULES)
