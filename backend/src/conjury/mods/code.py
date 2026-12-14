"""The code mod's blocks: node kinds (repo, area, part, file, item), shapes,
link kinds (connections drawn on the map, and others), attention rules and
the default widgets per layer (docs/architecture.md section 5a).

The full manifest (agent instructions, widget blocks, docs/run.md) is G4.
Every value an agent writes here from GitHub carries a `github:` source and
is marked outside; activity and change data keep an `as_of` time (when it
was read), so the app can say how old it is.
"""

from ..attention import Rule, register_rules
from ..kernel import LinkKind, Store
from ..kernel.model import ROOT, NodeKind

MOD = "code"

NODE_KINDS = [
    NodeKind(MOD, "repo", under=(ROOT,), label={"one": "repo", "many": "repos"}),
    NodeKind(MOD, "area", under=(f"{MOD}.repo",), label={"one": "area", "many": "areas"}),
    NodeKind(
        MOD, "part", under=(f"{MOD}.area", f"{MOD}.part"), label={"one": "part", "many": "parts"}
    ),
    NodeKind(
        MOD,
        "file",
        under=(f"{MOD}.repo", f"{MOD}.area", f"{MOD}.part"),
        label={"one": "file", "many": "files"},
    ),
    NodeKind(
        MOD, "item", under=(f"{MOD}.file", f"{MOD}.item"), label={"one": "item", "many": "items"}
    ),
]

# One per node: what its card and the top bar say about it.
PROFILE = f"{MOD}.profile"
# Something that happened in the repo (a commit, a merged PR): the pulse.
CHANGE = f"{MOD}.change"

SHAPES: list[tuple[str, dict[str, str], list[dict]]] = [
    (
        "profile",
        {"one": "profile", "many": "profiles"},
        [
            # Short title for minimal cards ("Python"), and the layer's one line.
            {"name": "short", "kind": "text", "max_len": 40},
            {"name": "summary", "kind": "text", "max_len": 300},
            # The landing card ("Start here"): what this layer is for, its
            # core idea, and how it's used (2-3 lines each).
            {"name": "purpose", "kind": "text", "max_len": 400},
            {"name": "core_idea", "kind": "text", "max_len": 300},
            {"name": "how_used", "kind": "text", "max_len": 300},
            # What is inside, as counted on GitHub: 23 files, 212 lines.
            {"name": "count", "kind": "number", "min": 0},
            {"name": "count_unit", "kind": "text", "max_len": 20},
            {"name": "language", "kind": "text", "max_len": 40},
            {"name": "path", "kind": "text", "max_len": 500},
            # Commits per day for the last 30 days, oldest first: "0,2,1,...".
            {"name": "activity", "kind": "text", "max_len": 300},
            {"name": "commits_30d", "kind": "number", "min": 0},
            {"name": "changed", "kind": "boolean"},
            {"name": "change_note", "kind": "text", "max_len": 200},
            # A failing signal ("fuzz crash · pager") or a watch ("3.13 · 1 flaky").
            {"name": "failing", "kind": "text", "max_len": 120},
            {"name": "watch", "kind": "text", "max_len": 120},
            # When the activity and counts were read.
            {"name": "as_of", "kind": "datetime"},
        ],
    ),
    (
        "change",
        {"one": "change", "many": "changes"},
        [
            {"name": "when", "kind": "datetime", "required": True},
            {"name": "what", "kind": "text", "required": True, "max_len": 300},
            {"name": "who", "kind": "text", "max_len": 100},
            {"name": "kind", "kind": "choice", "choices": ["commit", "pr", "release", "issue"]},
            {"name": "sha", "kind": "text", "max_len": 40},
            {"name": "url", "kind": "url"},
            {"name": "as_of", "kind": "datetime"},
        ],
    ),
    (
        "flow",
        {"one": "flow", "many": "flows"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            # One step per line.
            {"name": "steps", "kind": "text", "required": True, "max_len": 2000},
            # The first or last step is outside the repo (drawn dashed).
            {"name": "outside_first", "kind": "boolean"},
            {"name": "outside_last", "kind": "boolean"},
        ],
    ),
    (
        "excerpt",
        {"one": "excerpt", "many": "excerpts"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "text", "kind": "text", "required": True, "max_len": 2000},
            {"name": "path", "kind": "text", "max_len": 500},
            {"name": "url", "kind": "url"},
        ],
    ),
    (
        "outside",
        {"one": "outside thing", "many": "outside things"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "detail", "kind": "text", "max_len": 300},
        ],
    ),
    (
        "repository",
        {"one": "repository", "many": "repositories"},
        [
            {"name": "name", "kind": "text", "required": True, "max_len": 200},
            {"name": "url", "kind": "url"},
            # One line each: what the repo is.
            {"name": "lines", "kind": "text", "max_len": 2000},
            # One fact per line: "Rust", "214 files", "MIT".
            {"name": "facts", "kind": "text", "max_len": 1000},
            {"name": "as_of", "kind": "datetime"},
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
            # The lines a thread or a question is about: "139,140" or "138-140".
            {"name": "hot_lines", "kind": "text", "max_len": 100},
            # A test file's latest results, one per line: "name · result · note".
            {"name": "results", "kind": "text", "max_len": 2000},
            {"name": "reading", "kind": "text", "max_len": 1000},
            {"name": "changed_on_main", "kind": "boolean"},
            {"name": "change_note", "kind": "text", "max_len": 300},
            {"name": "failing", "kind": "text", "max_len": 120},
            {"name": "watch", "kind": "text", "max_len": 120},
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
        "snippet",
        {"one": "code card", "many": "code cards"},
        [
            # What the code shows: "a program using lumen".
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "code", "kind": "code", "required": True},
            {"name": "path", "kind": "text", "max_len": 500},
            {"name": "start_line", "kind": "number", "min": 1},
            # Explainer marks: "line:number" pairs, comma-separated ("141:1,143:2").
            {"name": "marks", "kind": "text", "max_len": 200},
        ],
    ),
    (
        "ci_runs",
        {"one": "CI runs", "many": "CI runs"},
        [
            # "main · latest runs"
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "live", "kind": "text", "max_len": 60},
            # Job labels, space-separated: "rs py js go fz bn wh".
            {"name": "jobs", "kind": "text", "max_len": 100},
            # One run per line: "sha · message · states · status"; states one
            # letter per job: d done, f failing, w watch, r running, n not started.
            {"name": "runs", "kind": "text", "required": True, "max_len": 3000},
            {"name": "failing", "kind": "text", "max_len": 200},
            {"name": "failing_issue", "kind": "number", "min": 1},
        ],
    ),
    (
        "explanation",
        {"one": "explanation", "many": "explanations"},
        [
            {"name": "question", "kind": "text", "required": True, "max_len": 200},
            {"name": "answer", "kind": "text", "required": True, "max_len": 600},
        ],
    ),
    (
        "step",
        {"one": "step", "many": "steps"},
        [
            {"name": "number", "kind": "number", "required": True, "min": 1},
            {"name": "title", "kind": "text", "required": True, "max_len": 120},
            {"name": "description", "kind": "text", "max_len": 200},
            {"name": "where", "kind": "text", "max_len": 300},
        ],
    ),
    (
        "list",
        {"one": "list", "many": "lists"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            # One row per line: "label · value".
            {"name": "rows", "kind": "text", "required": True, "max_len": 2000},
        ],
    ),
    (
        "tracker",
        {"one": "tracker", "many": "trackers"},
        [
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            {"name": "progress", "kind": "number", "min": 0, "max": 1},
            {"name": "meta", "kind": "text", "max_len": 60},
            # One row per line: "item · state" (state: done, open, blocked).
            {"name": "rows", "kind": "text", "required": True, "max_len": 2000},
        ],
    ),
    (
        "person",
        {"one": "person", "many": "people"},
        [
            {"name": "handle", "kind": "text", "required": True, "max_len": 100},
            {"name": "role", "kind": "text", "required": True, "max_len": 200},
        ],
    ),
    (
        # A change the agent made in the person's clone, during a task
        # (report_change); one per file, updated as the file changes.
        "diff",
        {"one": "diff", "many": "diffs"},
        [
            {"name": "path", "kind": "text", "required": True, "max_len": 300},
            # Unified diff of that file (agent-reported, never applied).
            {"name": "diff", "kind": "text", "required": True, "max_len": 20000},
            {"name": "added", "kind": "number", "min": 0},
            {"name": "removed", "kind": "number", "min": 0},
            {"name": "reason", "kind": "text", "max_len": 500},
            {"name": "task", "kind": "number"},
            {"name": "step", "kind": "text", "max_len": 60},
            {"name": "as_of", "kind": "datetime"},
        ],
    ),
    (
        # The result of a test run during a task (report_test_run).
        "test_run",
        {"one": "test run", "many": "test runs"},
        [
            # "Test run · 11:21" or the command's name.
            {"name": "title", "kind": "text", "required": True, "max_len": 200},
            # One test per line: "name · passed|failed|skipped · reason".
            {"name": "rows", "kind": "text", "required": True, "max_len": 6000},
            {"name": "passed", "kind": "number", "min": 0},
            {"name": "failed", "kind": "number", "min": 0},
            {"name": "command", "kind": "text", "max_len": 300},
            {"name": "excerpt", "kind": "text", "max_len": 4000},
            {"name": "task", "kind": "number"},
            {"name": "as_of", "kind": "datetime"},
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

_ENDS = ("node", "record")

LINK_KINDS = [
    # Connections: drawn on the map between the nodes of a layer.
    LinkKind(MOD, "calls", _ENDS, _ENDS, style="code", description="Calls into the target."),
    LinkKind(MOD, "uses", _ENDS, _ENDS, style="code", description="Uses the target."),
    LinkKind(
        MOD, "reads_writes", _ENDS, _ENDS, style="code", description="Reads or writes the target."
    ),
    LinkKind(MOD, "creates", _ENDS, _ENDS, style="code", description="Creates the target."),
    LinkKind(MOD, "checks", _ENDS, _ENDS, style="tooling", description="Tests the target."),
    LinkKind(MOD, "builds", _ENDS, _ENDS, style="tooling", description="Builds the target."),
    # Not drawn.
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
    *[
        Rule(
            f"code.{shape}_{sev}",
            f"{MOD}.{shape}",
            slot,
            "truthy",
            sev,
            "{" + slot + "}",
            description=f"Something here is {slot} (from CI or the tests).",
        )
        for shape in ("profile", "code_reference", "ci_runs")
        for slot, sev in (("failing", "act_now"), ("watch", "watch"))
    ],
    Rule(
        "code.maintainer_replied",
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
        "code.pr_opened",
        f"{MOD}.issue",
        "has_pr",
        "truthy",
        "watch",
        "#{number} got a PR",
        detail="{pr_note}",
        description="Someone else opened a PR for the issue.",
    ),
    Rule(
        "code.rule",
        f"{MOD}.guide",
        "important",
        "truthy",
        "watch",
        "{title}",
        detail="{detail}",
        description="A contribution rule to follow.",
    ),
    Rule(
        "code.layer_changed",
        PROFILE,
        "changed",
        "truthy",
        "changed",
        "changed · {change_note}",
        description="Something in this node changed on the default branch.",
    ),
    Rule(
        "code.changed",
        f"{MOD}.code_reference",
        "changed_on_main",
        "truthy",
        "changed",
        "changed {change_note}",
        description="A mapped file changed on the default branch.",
    ),
]


# The left rail: widget blocks per layer kind ("any": every layer).
WIDGET_TEMPLATES = [
    {"layer_kind": f"{MOD}.repo", "block": "overview", "title": "Overview", "icon": "overview"},
    {"layer_kind": f"{MOD}.area", "block": "area_guide", "title": "Area guide", "icon": "guide"},
    {"layer_kind": f"{MOD}.area", "block": "call_path", "title": "Call path", "icon": "path"},
    {"layer_kind": f"{MOD}.part", "block": "area_guide", "title": "Part guide", "icon": "guide"},
    {"layer_kind": f"{MOD}.part", "block": "call_path", "title": "Call path", "icon": "path"},
    {"layer_kind": f"{MOD}.file", "block": "file_view", "title": "File view", "icon": "file"},
    {"layer_kind": f"{MOD}.file", "block": "explain", "title": "Explainer", "icon": "explain"},
    {"layer_kind": f"{MOD}.file", "block": "history", "title": "History", "icon": "history"},
    {"layer_kind": "any", "block": "search", "title": "Search", "icon": "search"},
    {"layer_kind": "any", "block": "navigator", "title": "Navigator", "icon": "navigator"},
    {"layer_kind": "any", "block": "activity", "title": "Activity", "icon": "activity"},
]

# The canvas blocks (docs/design/blocks.md): which records or nodes each
# draws, the fields it can't do without, and whether its footer says which
# widget made it (made_by). Diffs and test runs come from a task session
# (report_change, report_test_run); decision and task records come later, and
# the Message block needs connectors (later).
FILE = f"{MOD}.file"
BLOCKS = {
    "file": {"shapes": {f"{MOD}.code_reference"}, "node_kinds": {FILE}, "required": ["path"]},
    "code": {"shapes": {f"{MOD}.snippet"}, "required": ["title", "code"]},
    # A temporary section's single object: a file's lines with Explainer marks.
    "codefile": {"shapes": {f"{MOD}.snippet"}, "required": ["path", "code", "start_line"]},
    "ci": {"shapes": {f"{MOD}.ci_runs"}, "required": ["title", "runs"], "footer": True},
    "command": {"shapes": {f"{MOD}.guide"}, "required": ["title", "detail"]},
    "note": {"shapes": {f"{MOD}.note"}, "required": ["title"]},
    "explanation": {
        "shapes": {f"{MOD}.explanation"},
        "required": ["question", "answer"],
        "footer": True,
    },
    "step": {"shapes": {f"{MOD}.step"}, "required": ["number", "title"], "footer": True},
    # An issue, or a pull request (same card: number, title, one line).
    "issue": {
        "shapes": {f"{MOD}.issue", f"{MOD}.pull_request"},
        "required": ["number", "title"],
        "footer": True,
    },
    "list": {"shapes": {f"{MOD}.list"}, "required": ["title", "rows"], "footer": True},
    "tracker": {"shapes": {f"{MOD}.tracker"}, "required": ["title", "rows"], "footer": True},
    "person": {"shapes": {f"{MOD}.person"}, "required": ["handle", "role"], "footer": True},
    "excerpt": {"shapes": {f"{MOD}.excerpt"}, "required": ["title", "text"]},
    "commit": {"shapes": {f"{MOD}.change"}, "required": ["when", "what"]},
    "diff": {"shapes": {f"{MOD}.diff"}, "required": ["path", "diff"], "footer": True},
    "test_run": {"shapes": {f"{MOD}.test_run"}, "required": ["title", "rows"], "footer": True},
    # The layer's children and how they connect (the root's MAP object).
    "map": {"node_kinds": {f"{MOD}.repo", f"{MOD}.area", f"{MOD}.part"}},
}

# The block that draws a record of each shape when none is named.
DEFAULT_VIEWS = {
    f"{MOD}.code_reference": "file",
    f"{MOD}.snippet": "code",
    f"{MOD}.guide": "command",
    f"{MOD}.note": "note",
    f"{MOD}.explanation": "explanation",
    f"{MOD}.step": "step",
    f"{MOD}.issue": "issue",
    f"{MOD}.pull_request": "issue",
    f"{MOD}.list": "list",
    f"{MOD}.tracker": "tracker",
    f"{MOD}.person": "person",
    f"{MOD}.excerpt": "excerpt",
    f"{MOD}.change": "commit",
    f"{MOD}.ci_runs": "ci",
    f"{MOD}.diff": "diff",
    f"{MOD}.test_run": "test_run",
}


def register(store: Store):
    for kind in NODE_KINDS:
        store.register_node_kind(kind)
    for name, labels, slots in SHAPES:
        store.register_shape(MOD, name, slots)
        store.shape_labels[f"{MOD}.{name}"] = labels
    for kind in LINK_KINDS:
        store.register_link_kind(kind)
    register_rules(store, RULES)
    store.profile_shapes.add(PROFILE)
    store.change_shapes.add(CHANGE)
    store.widget_templates.extend(WIDGET_TEMPLATES)
    store.default_views.update(DEFAULT_VIEWS)
    for key, block in BLOCKS.items():
        store.blocks[key] = {
            "shapes": set(block.get("shapes", ())),
            "node_kinds": set(block.get("node_kinds", ())),
            "required": list(block.get("required", ())),
            "footer": bool(block.get("footer")),
        }
