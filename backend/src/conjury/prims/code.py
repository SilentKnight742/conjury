"""The code layer of storage: the person's folder on disk, never copied.

A space names one workspace folder (the person sets it). Every path is
relative to it and confined to it: no absolute paths, no `..`, no symlink
that leads out, nothing under `.git`.

The code index keeps anchors: functions, classes and methods with a stable
id (`path::Qual.name`) and a hash of their text. It is rebuilt from disk at
any time and is not evented. Python is parsed with `ast`; JavaScript and
TypeScript with a small scanner (good enough for top-level functions,
classes, methods and arrow functions; it is not a full parser). Any other
file is one anchor: the file. Calls are kept by name, one step, so staleness
can spread along them; matching a call to an anchor is by name, so two
functions with the same name in different files both count (said in
get_context as approximate).
"""

import ast
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from ..kernel.store import Refusal, _Run
from .base import Core, OpModel, PrimError, content_hash, j, unj

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".next",
    "coverage",
}
MAX_FILES = 5000
MAX_PARSE_BYTES = 1_000_000
MAX_READ_BYTES = 2_000_000
LANGS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
}
TEXT_EXT = set(LANGS) | {
    ".md",
    ".txt",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".css",
    ".html",
    ".sh",
    ".cfg",
    ".ini",
    ".sql",
    ".rs",
    ".go",
    ".java",
    ".rb",
    ".c",
    ".h",
    ".cpp",
}


class SetWorkspace(OpModel):
    op: Literal["set_workspace"]
    root: str = Field(min_length=1, max_length=500)
    autosave: bool = True
    autosave_ms: int = Field(default=1500, ge=300, le=60_000)


class Workspace:
    def __init__(self, core: Core):
        self.core = core
        self.store = core.store
        core.op("set_workspace", SetWorkspace)(self._op_set_workspace)

    # ---------- the folder ----------

    def _op_set_workspace(self, run: _Run, op: SetWorkspace):
        self.core.user_only(run, "choose the workspace folder")
        self.store._x("DELETE FROM prim_workspaces WHERE space_id = ?", (run.space_id,))
        self.store._x(
            """INSERT INTO prim_workspaces (space_id, root, autosave, autosave_ms, event_id)
               VALUES (?, ?, ?, ?, ?)""",
            (run.space_id, op.root, int(op.autosave), op.autosave_ms, run.event_id),
        )
        run.touched.add(run.space_id)
        self.core.done(run, op)

    def set(self, user: str, space_id: int, root: str, autosave=True, autosave_ms=1500) -> dict:
        path = Path(root).expanduser()
        if not path.is_absolute():
            raise PrimError("workspace.path", "the workspace folder must be an absolute path")
        real = Path(os.path.realpath(path))
        if not real.is_dir():
            raise PrimError("workspace.path", "the workspace folder does not exist")
        allowed = self.core.settings.workspaces_root
        if allowed:
            base = Path(os.path.realpath(allowed))
            if real != base and base not in real.parents:
                raise PrimError("workspace.path", "the workspace must be inside the allowed folder")
        self.core.apply(
            user,
            space_id,
            [
                SetWorkspace(
                    op="set_workspace", root=str(real), autosave=autosave, autosave_ms=autosave_ms
                )
            ],
        )
        return self.info(space_id)

    def info(self, space_id: int) -> dict | None:
        row = self.store._one("SELECT * FROM prim_workspaces WHERE space_id = ?", (space_id,))
        if row is None:
            return None
        return {
            "root": row["root"],
            "autosave": bool(row["autosave"]),
            "autosave_ms": row["autosave_ms"],
        }

    def root(self, space_id: int) -> Path:
        row = self.store._one("SELECT root FROM prim_workspaces WHERE space_id = ?", (space_id,))
        if row is None:
            raise PrimError("workspace.none", "no workspace folder is set for this space")
        return Path(row["root"])

    def resolve(self, space_id: int, rel: str, must_exist: bool = True) -> Path:
        """`rel` inside the workspace, or a refusal."""
        if not isinstance(rel, str) or not rel.strip() or len(rel) > 500:
            raise PrimError("path.invalid", "a path relative to the workspace is required")
        rel = rel.strip().replace("\\", "/")
        parts = [p for p in rel.split("/") if p not in ("", ".")]
        if rel.startswith("/") or any(p == ".." for p in parts) or not parts:
            raise PrimError("path.outside", "paths are relative to the workspace, without '..'")
        if any(p == ".git" for p in parts):
            raise PrimError("path.git", "nothing under .git")
        root = Path(os.path.realpath(self.root(space_id)))
        full = Path(os.path.realpath(root.joinpath(*parts)))
        if full != root and root not in full.parents:
            raise PrimError("path.outside", "that path leads outside the workspace")
        if must_exist and not full.exists():
            raise PrimError("path.missing", f"{'/'.join(parts)} does not exist")
        return full

    def rel(self, space_id: int, full: Path) -> str:
        root = Path(os.path.realpath(self.root(space_id)))
        return full.relative_to(root).as_posix()

    def read(self, space_id: int, rel: str) -> str:
        full = self.resolve(space_id, rel)
        if not full.is_file():
            raise PrimError("path.not_file", f"{rel} is not a file")
        if full.stat().st_size > MAX_READ_BYTES:
            raise PrimError("path.too_big", f"{rel} is too big to open here")
        data = full.read_bytes()
        if b"\0" in data[:8192]:
            raise PrimError("path.binary", f"{rel} is not a text file")
        return data.decode("utf-8", errors="replace")

    def write(self, space_id: int, rel: str, text: str) -> str:
        """Atomic write (temp file, then rename). Returns the new content hash."""
        full = self.resolve(space_id, rel, must_exist=False)
        full.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=full.parent, prefix=".conjury-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            if full.exists():
                os.chmod(tmp, full.stat().st_mode & 0o777)
            os.replace(tmp, full)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        return content_hash(text)

    def files(self, space_id: int) -> list[str]:
        root = Path(os.path.realpath(self.root(space_id)))
        out: list[str] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(
                d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")
            )
            for name in sorted(filenames):
                full = Path(dirpath) / name
                if full.is_symlink():
                    continue
                if full.suffix.lower() in TEXT_EXT or name in ("Makefile", "Dockerfile"):
                    out.append(full.relative_to(root).as_posix())
                    if len(out) >= MAX_FILES:
                        return out
        return out


# ---------- parsing ----------


def parse_python(text: str) -> list[dict]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    lines = text.splitlines()
    out: list[dict] = []

    def calls_in(node) -> list[str]:
        names: set[str] = set()
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call):
                f = sub.func
                if isinstance(f, ast.Name):
                    names.add(f.id)
                elif isinstance(f, ast.Attribute):
                    names.add(f.attr)
        return sorted(names)[:100]

    def visit(body, prefix: str, in_class: bool):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                start = min([node.lineno] + [d.lineno for d in node.decorator_list])
                end = node.end_lineno or node.lineno
                qual = f"{prefix}{node.name}"
                if isinstance(node, ast.ClassDef):
                    kind = "class"
                else:
                    kind = "method" if in_class else "function"
                segment = "\n".join(line.rstrip() for line in lines[start - 1 : end])
                out.append(
                    {
                        "qual": qual,
                        "name": node.name,
                        "kind": kind,
                        "start": start,
                        "end": end,
                        "hash": content_hash(segment),
                        "calls": [] if kind == "class" else calls_in(node),
                    }
                )
                visit(node.body, qual + ".", isinstance(node, ast.ClassDef))

    visit(tree.body, "", False)
    return out


_JS_DEF = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(|"
    r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)|"
    r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*"
    r"(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>"
)
_JS_METHOD = re.compile(
    r"^\s*(?:public\s+|private\s+|protected\s+|static\s+|async\s+|get\s+|set\s+)*"
    r"([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*(?::[^{]+)?\{"
)
_JS_CALL = re.compile(r"([A-Za-z_$][\w$]*)\s*\(")
_JS_KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "return", "constructor"}


def _block_end(lines: list[str], start: int) -> int:
    """Line index where the brace block opened on/after `start` closes."""
    depth = 0
    opened = False
    quote: str | None = None
    for i in range(start, len(lines)):
        line = lines[i]
        k = 0
        while k < len(line):
            ch = line[k]
            if quote:
                if ch == "\\":
                    k += 2
                    continue
                if ch == quote:
                    quote = None
            elif ch in "\"'`":
                quote = ch
            elif ch == "/" and line[k : k + 2] == "//":
                break
            elif ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth <= 0:
                    return i
            k += 1
        if quote in ("'", '"'):
            quote = None
        if not opened and i > start + 3:
            return start  # one-line arrow function or declaration
    return len(lines) - 1


def parse_js(text: str) -> list[dict]:
    lines = text.splitlines()
    out: list[dict] = []
    classes: list[tuple[str, int]] = []  # (name, end line index)
    i = 0
    while i < len(lines):
        classes = [c for c in classes if c[1] >= i]
        m = _JS_DEF.match(lines[i])
        name = kind = None
        if m:
            name = m.group(1) or m.group(2) or m.group(3)
            kind = "class" if m.group(2) else "function"
        elif classes:
            mm = _JS_METHOD.match(lines[i])
            if mm and mm.group(1) not in _JS_KEYWORDS:
                name, kind = mm.group(1), "method"
        if name:
            end = _block_end(lines, i)
            prefix = classes[-1][0] + "." if kind == "method" and classes else ""
            segment = "\n".join(line.rstrip() for line in lines[i : end + 1])
            calls = sorted(
                {c for c in _JS_CALL.findall(segment) if c not in _JS_KEYWORDS and c != name}
            )[:100]
            out.append(
                {
                    "qual": prefix + name,
                    "name": name,
                    "kind": kind,
                    "start": i + 1,
                    "end": end + 1,
                    "hash": content_hash(segment),
                    "calls": [] if kind == "class" else calls,
                }
            )
            if kind == "class":
                classes.append((name, end))
            else:
                i = end + 1 if kind == "function" else i + 1
                continue
        i += 1
    return out


def parse(path: str, text: str) -> tuple[str, list[dict]]:
    lang = LANGS.get(Path(path).suffix.lower(), "text")
    if lang == "python":
        return lang, parse_python(text)
    if lang in ("javascript", "typescript"):
        return lang, parse_js(text)
    return lang, []


class CodeIndex:
    """Anchors for a space's workspace (the parser action keeps them fresh)."""

    def __init__(self, core: Core, workspace: Workspace):
        self.core = core
        self.store = core.store
        self.ws = workspace

    def index(self, space_id: int, paths: list[str] | None = None) -> dict:
        """Re-read changed files and rebuild their anchors. Returns counts."""
        known = {
            r["path"]: r["hash"]
            for r in self.store._all(
                "SELECT path, hash FROM prim_files WHERE space_id = ?", (space_id,)
            )
        }
        listed = paths if paths is not None else self.ws.files(space_id)
        seen: set[str] = set()
        parsed = 0
        for rel in listed:
            try:
                text = self.ws.read(space_id, rel)
            except PrimError:
                continue
            if len(text.encode()) > MAX_PARSE_BYTES:
                continue
            seen.add(rel)
            h = content_hash(text)
            if known.get(rel) == h:
                continue
            self._store_file(space_id, rel, text, h)
            parsed += 1
        removed = 0
        if paths is None:
            for rel in set(known) - seen:
                self._drop(space_id, rel)
                removed += 1
        return {"files": len(seen), "parsed": parsed, "removed": removed}

    def index_text(self, space_id: int, rel: str, text: str):
        """Index a buffer's text (saved or not) for one file."""
        self._store_file(space_id, rel, text, content_hash(text))

    def _store_file(self, space_id: int, rel: str, text: str, h: str):
        lang, anchors = parse(rel, text)
        with self.store.atomic():
            self._drop(space_id, rel)
            self.store._x(
                "INSERT INTO prim_files (space_id, path, hash, lang, size) VALUES (?, ?, ?, ?, ?)",
                (space_id, rel, h, lang, len(text)),
            )
            ids: set[str] = set()
            for a in anchors:
                ident = f"{rel}::{a['qual']}"
                n = 2
                while ident in ids:
                    ident = f"{rel}::{a['qual']}#{n}"
                    n += 1
                ids.add(ident)
                self.store._x(
                    """INSERT INTO prim_anchors (space_id, id, path, kind, name, start_line,
                                                 end_line, hash, calls)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        space_id,
                        ident,
                        rel,
                        a["kind"],
                        a["name"],
                        a["start"],
                        a["end"],
                        a["hash"],
                        j(a["calls"]),
                    ),
                )

    def _drop(self, space_id: int, rel: str):
        self.store._x("DELETE FROM prim_files WHERE space_id = ? AND path = ?", (space_id, rel))
        self.store._x("DELETE FROM prim_anchors WHERE space_id = ? AND path = ?", (space_id, rel))

    # ---------- reads ----------

    def anchor(self, space_id: int, ident: str) -> dict | None:
        row = self.store._one(
            "SELECT * FROM prim_anchors WHERE space_id = ? AND id = ?", (space_id, ident)
        )
        return _anchor(row) if row else None

    def anchors(self, space_id: int, path: str | None = None, name: str | None = None, limit=500):
        sql = "SELECT * FROM prim_anchors WHERE space_id = ?"
        args: list[Any] = [space_id]
        if path:
            sql += " AND path = ?"
            args.append(path)
        if name:
            sql += " AND name = ?"
            args.append(name)
        sql += " ORDER BY path, start_line LIMIT ?"
        args.append(limit)
        return [_anchor(r) for r in self.store._all(sql, tuple(args))]

    def file_hash(self, space_id: int, path: str) -> str | None:
        row = self.store._one(
            "SELECT hash FROM prim_files WHERE space_id = ? AND path = ?", (space_id, path)
        )
        return row["hash"] if row else None

    def files(self, space_id: int) -> list[dict]:
        return [
            dict(r)
            for r in self.store._all(
                "SELECT path, lang, size, hash FROM prim_files WHERE space_id = ? ORDER BY path",
                (space_id,),
            )
        ]

    def callees(self, space_id: int, ident: str) -> list[str]:
        a = self.anchor(space_id, ident)
        if a is None:
            return []
        out: list[str] = []
        for name in a["calls"]:
            for b in self.anchors(space_id, name=name, limit=5):
                if b["id"] != ident and b["kind"] != "class":
                    out.append(b["id"])
        return sorted(set(out))

    def callers(self, space_id: int, ident: str) -> list[str]:
        a = self.anchor(space_id, ident)
        if a is None:
            return []
        rows = self.store._all(
            "SELECT * FROM prim_anchors WHERE space_id = ? AND calls LIKE ?",
            (space_id, f'%"{a["name"]}"%'),
        )
        return sorted(r["id"] for r in rows if r["id"] != ident and a["name"] in unj(r["calls"]))

    def source(self, space_id: int, ident: str) -> dict:
        a = self.anchor(space_id, ident)
        if a is None:
            raise PrimError("anchor.unknown", f"no anchor {ident} (index the workspace first)")
        text = self.ws.read(space_id, a["path"])
        lines = text.splitlines()
        a["text"] = "\n".join(lines[a["start"] - 1 : a["end"]])
        return a

    def current_hash(self, space_id: int, anchor: dict) -> str | None:
        """The hash an anchor's subject has now (code anchor, file or lines)."""
        t = anchor.get("type")
        if t == "code":
            a = self.anchor(space_id, anchor["id"])
            return a["hash"] if a else None
        if t in ("file", "lines"):
            return self.file_hash(space_id, anchor["path"])
        return None

    def resolve_lines(self, space_id: int, anchor: dict) -> dict:
        """Fallback anchors (a line range + nearby text) follow their text when
        lines move: find `near` again and shift the range."""
        text = self.ws.read(space_id, anchor["path"])
        lines = text.splitlines()
        start, end = anchor["start"], anchor["end"]
        near = anchor.get("near")
        if near:
            here = "\n".join(lines[start - 1 : end])
            if near not in here:
                for i, line in enumerate(lines):
                    if near.splitlines()[0].strip() and near.splitlines()[0].strip() in line:
                        span = end - start
                        start, end = i + 1, i + 1 + span
                        break
                else:
                    return {**anchor, "lost": True}
        return {**anchor, "start": start, "end": end}


def _anchor(row) -> dict:
    return {
        "id": row["id"],
        "path": row["path"],
        "kind": row["kind"],
        "name": row["name"],
        "start": row["start_line"],
        "end": row["end_line"],
        "hash": row["hash"],
        "calls": unj(row["calls"]),
    }


# ---------- anchors (the shared form) ----------

ANCHOR_TYPES = ("code", "lines", "file", "record", "node", "run", "space")


def check_anchor(anchor: Any) -> dict:
    """The shared anchor form, as a Refusal-free check for tools and ops."""
    if not isinstance(anchor, dict) or anchor.get("type") not in ANCHOR_TYPES:
        raise PrimError(
            "anchor.invalid",
            "an anchor is {type: code, id} | {type: lines, path, start, end, near?} | "
            "{type: file, path} | {type: record, id} | {type: node, id} | {type: run, id} | "
            "{type: space}",
        )
    t = anchor["type"]
    keys = {
        "code": {"type", "id"},
        "lines": {"type", "path", "start", "end", "near"},
        "file": {"type", "path"},
        "record": {"type", "id"},
        "node": {"type", "id"},
        "run": {"type", "id"},
        "space": {"type"},
    }[t]
    extra = set(anchor) - keys
    if extra:
        raise PrimError("anchor.invalid", f"unknown anchor keys: {', '.join(sorted(extra))}")
    if t == "code" and not (isinstance(anchor.get("id"), str) and 0 < len(anchor["id"]) <= 600):
        raise PrimError("anchor.invalid", "a code anchor needs its id")
    if t in ("record", "node", "run") and not isinstance(anchor.get("id"), int):
        raise PrimError("anchor.invalid", f"a {t} anchor needs a numeric id")
    if t in ("lines", "file") and not (isinstance(anchor.get("path"), str) and anchor["path"]):
        raise PrimError("anchor.invalid", f"a {t} anchor needs a path")
    if t == "lines":
        s, e = anchor.get("start"), anchor.get("end")
        if not (isinstance(s, int) and isinstance(e, int) and 1 <= s <= e <= 1_000_000):
            raise PrimError("anchor.invalid", "a lines anchor needs start <= end, from 1")
        if "near" in anchor and not (
            isinstance(anchor["near"], str) and len(anchor["near"]) <= 300
        ):
            raise PrimError("anchor.invalid", "near is a short piece of text")
    return dict(anchor)


def refuse_anchor(anchor: Any) -> dict:
    """check_anchor inside an operation handler."""
    try:
        return check_anchor(anchor)
    except PrimError as e:
        raise Refusal(e.code, e.message) from None
