"""Agent-written forms we accept and store in one canonical form.

Only rewrites that cannot change meaning: a GitHub URL becomes the
`github:` source it names (keeping the ref), a commit `@sha` becomes its
`/commit/<sha>` path, any other https URL becomes `url:`. Anything that
does not parse cleanly as GitHub is kept as `url:` rather than guessed.
Words that are not sources ("chat", "user") are left alone, so they are
refused with a message that says what to use.

Dates: a date-only `as_of` (2026-12-12) is the start of that day in UTC; a
date-time without a zone is UTC. Both are what an agent reading GitHub
means; anything else is still refused.
"""

import re
from typing import Any

from .model import Slot

_GH_PART = r"[A-Za-z0-9_.-]{1,100}"
_GH_URL = re.compile(
    rf"^(?:https?://)?(?:www\.)?github\.com/({_GH_PART})/({_GH_PART})(/[^\s?#]*)?$"
)
_GH_COMMIT = re.compile(rf"^github:({_GH_PART}/{_GH_PART})@([0-9a-fA-F]{{7,40}})$")
_SUBPATH = re.compile(r"^/(blob|tree|commit|releases/tag|blame)/[^\s]{1,240}$")
_ISSUE = re.compile(r"^/(issues|pull)/([0-9]{1,9})/?$")

# Words that look like a source but name no place: refused, with this hint.
NOT_SOURCES = ("chat", "user", "person", "me", "conversation", "agent", "claude")
NOT_SOURCE_HINT = (
    "is not a source. Use 'self' for your own words; an outside value names where "
    "it came from: 'github:o/r#12', 'github:o/r/blob/main/x.py', 'url:https://…'"
)


def normalise_source(source: str) -> str:
    s = source.strip()
    m = _GH_COMMIT.match(s)
    if m:
        return f"github:{m.group(1)}/commit/{m.group(2)}"
    if s.startswith("url:"):
        return s
    if s.lower().startswith(("http://", "https://", "github.com/", "www.github.com/")):
        g = _GH_URL.match(s)
        if g:
            owner, repo, rest = g.group(1), g.group(2), (g.group(3) or "").rstrip("/")
            if repo.endswith(".git"):
                repo = repo[:-4]
            if not rest:
                return f"github:{owner}/{repo}"
            issue = _ISSUE.match(rest)
            if issue:
                return f"github:{owner}/{repo}#{issue.group(2)}"
            if _SUBPATH.match(rest):
                return f"github:{owner}/{repo}{rest}"
        url = s if s.lower().startswith(("http://", "https://")) else f"https://{s}"
        return f"url:{url}"
    return s


_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NAIVE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?$")


def normalise_value(slot: Slot, value: Any) -> Any:
    if slot.kind != "datetime" or not isinstance(value, str):
        return value
    v = value.strip()
    if _DATE_ONLY.match(v):
        return f"{v}T00:00:00+00:00"
    if _NAIVE.match(v):
        return v.replace(" ", "T") + "+00:00"
    return value


_REPO = re.compile(
    rf"^(?:(?:https?://)?(?:www\.)?github\.com/)?({_GH_PART})/({_GH_PART})(?:/.*)?$", re.IGNORECASE
)


def canonical_repo(given: str) -> str | None:
    """A GitHub repo as `https://github.com/owner/name`, from owner/name,
    github.com/owner/name or any URL inside the repo; None if it is not one."""
    s = given.strip().rstrip("/")
    has_host = re.match(r"^(?:https?://)?(?:www\.)?github\.com/", s, re.IGNORECASE)
    if not has_host and ("://" in s or s.count("/") != 1):
        return None
    m = _REPO.match(s)
    if not m:
        return None
    owner, name = m.group(1), m.group(2)
    if name.endswith(".git"):
        name = name[:-4]
    if not name or owner.startswith(".") or name.startswith("."):
        return None
    return f"https://github.com/{owner}/{name}"


def not_a_maker(made_by: str) -> bool:
    """`made_by` names the widget that made an object ("Explainer · signer.py");
    a source ("self", "github:…") in its place is a mix-up."""
    m = made_by.strip().lower()
    return m in ("self", *NOT_SOURCES) or m.startswith(("github:", "url:", "local:", "http"))
