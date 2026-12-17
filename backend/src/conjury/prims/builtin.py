"""The built-in actions: the parser, tests, explain and git diff. Others
come from the person's environment commands (build, deploy, rollback)."""

import shutil

from .actions import Action, RunContext, parse_test_output
from .base import PrimError
from .code import check_anchor


def register(prims):
    actions = prims.actions

    def parse_code(ctx: RunContext) -> dict:
        paths = ctx.inputs.get("paths")
        return prims.code.index(ctx.space_id, paths)

    def run_tests(ctx: RunContext) -> dict:
        env = actions.environment(ctx.space_id, ctx.environment)
        command = env["commands"].get("test")
        if command is None:
            raise PrimError(
                "env.command",
                f"the {ctx.environment} environment has no 'test' command; set one in its settings",
            )
        argv = list(command["argv"])
        target = ctx.inputs.get("target")
        if target:
            # A file or test id inside the workspace, appended as one argument.
            prims.workspace.resolve(ctx.space_id, target.split("::", 1)[0])
            argv.append(target)
        if command.get("timeout_s"):
            ctx.timeout_s = command["timeout_s"]
        code, output = ctx.spawn(argv)
        result = {"exit_code": code, **parse_test_output(output, code)}
        if code not in (0, 1):  # pytest: 1 = tests failed; anything else is a broken run
            raise PrimError("tests.broken", f"the test command exited with code {code}")
        return result

    def explain(ctx: RunContext) -> dict:
        anchor = ctx.inputs.get("anchor")
        if anchor is None:
            focus = prims.viewers.focus(ctx.space_id)
            anchor = focus["anchor"] if focus else None
        if anchor is None:
            raise PrimError("explain.anchor", "nothing to explain: select a function first")
        anchor = check_anchor(anchor)
        if anchor["type"] != "code":
            raise PrimError("explain.anchor", "explain works on a function or class")
        for kind in ("explanation", "outline"):
            hit = prims.knowledge.cached(ctx.space_id, anchor, kind)
            if hit and (kind == "explanation" or not prims.chat.available()):
                ctx.emit("Reused what was worked out before for this exact code.\n")
                return {"anchor": anchor, "kind": kind, "cached": True, "understanding": hit["id"]}
        src = prims.code.source(ctx.space_id, anchor["id"])
        outline = {
            "name": src["name"],
            "kind": src["kind"],
            "path": src["path"],
            "lines": [src["start"], src["end"]],
            "calls": prims.code.callees(ctx.space_id, anchor["id"]),
            "called_by": prims.code.callers(ctx.space_id, anchor["id"]),
        }
        writer, owner = ctx.actor, ctx.on_behalf_of
        if prims.chat.available():
            text = prims.chat.ask(
                ctx,
                f"Explain what {src['name']} in {src['path']} does, "
                "in three to six plain sentences.",
                src["text"][:40_000],
            )
            body = {**outline, "text": text}
            kind = "explanation"
        else:
            body = outline
            kind = "outline"
            ctx.emit(
                "Claude Code is not available here, so this is an outline from the code index.\n"
            )
        saved = prims.knowledge.write(writer, ctx.space_id, anchor, kind, body, on_behalf_of=owner)
        return {"anchor": anchor, "kind": kind, "cached": False, "understanding": saved["id"]}

    def git_diff(ctx: RunContext) -> dict:
        git = shutil.which("git")
        if git is None:
            raise PrimError("git.missing", "git is not installed")
        code, output = ctx.spawn([git, "--no-pager", "diff", "--stat", "--no-color"])
        return {"exit_code": code, "lines": len(output.splitlines())}

    actions.register(
        Action(
            "parse_code",
            "Re-read the workspace and refresh functions, classes and methods.",
            "read_only",
            inputs={"paths": {"type": "list"}},
            fn=parse_code,
        )
    )
    actions.register(
        Action(
            "run_tests",
            "Run the tests with the environment's 'test' command.",
            "read_only",
            inputs={"target": {"type": "string", "max": 500}},
            fn=run_tests,
        )
    )
    actions.register(
        Action(
            "explain",
            "Explain a function (reuses what was worked out for the same code).",
            "read_only",
            inputs={"anchor": {"type": "object"}},
            fn=explain,
        )
    )
    actions.register(
        Action("git_diff", "Show what changed since the last commit.", "read_only", fn=git_diff)
    )
