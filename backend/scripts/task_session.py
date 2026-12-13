"""Start a task session: Claude Code in your local clone, connected to Conjury
for one approved task, with edits allowed only on the task's files.

    python backend/scripts/task_session.py <task id> /path/to/your/clone

It asks for the task token (Start task session on the task's card copies it);
the token goes to Claude Code through the environment only, never into a file.
It writes the session's settings under run/task-<id>/ (git-ignored):

- mcp.json: Conjury (the token from ${CONJURY_TASK_TOKEN}) and GitHub's MCP
  server, read-only (the token from ${GITHUB_TOKEN}).
- settings.json: Edit allowed on the task's files only (every other edit asks
  you first, in the terminal); git push, gh and web tools denied; Bash in
  Claude Code's sandbox (writes only inside the clone, no network).

Then it starts `claude` in the clone with the task prompt. The task session
runs the repo's tests on this machine: fine for repos you trust; for others
run it in a container (docs/run.md).
"""

import argparse
import getpass
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "run"
# Where Conjury answers: CONJURY_URL (as the connect card's command sets it),
# else CONJURY_PUBLIC_URL (the server's own setting), else the default.
CONJURY_URL = (
    os.environ.get("CONJURY_URL") or os.environ.get("CONJURY_PUBLIC_URL") or "http://127.0.0.1:8000"
).rstrip("/")
GITHUB_READ_ONLY = {
    "command": "docker",
    "args": [
        "run",
        "-i",
        "--rm",
        "-e",
        "GITHUB_PERSONAL_ACCESS_TOKEN",
        "ghcr.io/github/github-mcp-server",
        "stdio",
        "--read-only",
        "--toolsets=repos,issues,pull_requests,actions",
    ],
    "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_TOKEN}"},
}


def mcp_config() -> dict:
    return {
        "mcpServers": {
            "conjury": {
                "type": "http",
                "url": f"{CONJURY_URL}/mcp",
                "headers": {"Authorization": "Bearer ${CONJURY_TASK_TOKEN}"},
                # Long waits (wait_for_user): above the 60 s default.
                "timeout": 300000,
            },
            "github": GITHUB_READ_ONLY,
        }
    }


def settings(clone: Path, scope: list[str]) -> dict:
    """Claude Code settings for the task session. Deny rules win over allow
    rules, so other edits are not denied but left to ask: Claude Code asks
    the person before any edit outside the task's files."""
    edits = [f"Edit(/{clone.as_posix()}/{path})" for path in scope]
    return {
        "permissions": {
            "defaultMode": "default",
            "allow": [
                "mcp__conjury__*",
                "mcp__github__*",
                *edits,
                "Bash(git diff:*)",
                "Bash(git status:*)",
                "Bash(git log:*)",
                "Bash(git show:*)",
            ],
            "deny": [
                "Bash(git push:*)",
                "Bash(gh:*)",
                "Bash(curl:*)",
                "Bash(wget:*)",
                "WebFetch",
                "WebSearch",
                f"Edit(/{clone.as_posix()}/.git/**)",
            ],
        },
        "sandbox": {
            "enabled": True,
            "failIfUnavailable": True,
            "allowUnsandboxedCommands": False,
            "network": {"allowedDomains": []},
        },
    }


def fetch_task(token: str) -> dict:
    """The task this token is bound to, and its scope (the files it may change)."""
    req = urllib.request.Request(  # noqa: S310 - the local Conjury URL
        f"{CONJURY_URL}/api/agent/task", headers={"Authorization": f"Bearer {token}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(
            f"Conjury refused the token ({e.code}): start the session again."
        ) from None
    except urllib.error.URLError:
        raise SystemExit(f"Conjury is not answering at {CONJURY_URL}") from None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("task", type=int, help="the task id (on the task's card)")
    p.add_argument("clone", type=Path, help="your local clone of the repository")
    p.add_argument("--print-only", action="store_true", help="write the settings, don't start")
    args = p.parse_args()

    clone = args.clone.expanduser().resolve()
    if not (clone / ".git").exists():
        raise SystemExit(f"{clone} is not a git clone")
    token = os.environ.get("CONJURY_TASK_TOKEN") or getpass.getpass("Task token (hidden): ")
    if not token.startswith("cj_"):
        raise SystemExit("That is not a Conjury token (they start with cj_).")
    task = fetch_task(token)
    if task["id"] != args.task:
        raise SystemExit(f"This token is for task {task['id']}, not {args.task}.")
    scope = task["scope"]

    out = RUN / f"task-{args.task}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "mcp.json").write_text(json.dumps(mcp_config(), indent=2) + "\n")
    (out / "settings.json").write_text(json.dumps(settings(clone, scope), indent=2) + "\n")
    print(f"Task {args.task}: edits allowed on {len(scope)} file(s); settings in {out}")
    for path in scope:
        print(f"  {path}")
    if args.print_only:
        return
    if not os.environ.get("GITHUB_TOKEN"):
        print("Note: GITHUB_TOKEN is not set; the GitHub tools will not work.", file=sys.stderr)
    claude = shutil.which("claude")
    if claude is None:
        raise SystemExit("Claude Code (claude) is not on PATH.")
    env = {**os.environ, "CONJURY_TASK_TOKEN": token}
    # Not passed on the command line: Claude Code would look the prompt up
    # before its MCP servers connect ("Unknown command").
    print(f"Once /mcp shows conjury and github connected, type:  /mcp__conjury__task {args.task}")
    os.chdir(clone)
    os.execve(  # noqa: S606 - starts Claude Code, as the person asked
        claude,
        [
            claude,
            "--mcp-config",
            str(out / "mcp.json"),
            "--strict-mcp-config",
            "--settings",
            str(out / "settings.json"),
            "--permission-mode",
            "default",
        ],
        env,
    )


if __name__ == "__main__":
    main()
