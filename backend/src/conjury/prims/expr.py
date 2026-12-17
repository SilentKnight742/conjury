"""Expressions: the one small language Conjury evaluates (block 3).

Used in query filters, badges, widget rules and staleness checks. It is a
safe subset of Python expression syntax, parsed with `ast` and walked here;
nothing is ever passed to `eval`. Names come from the context the caller
gives; dotted names read keys of dicts (`run.status`). Only the functions
below exist.

    status == "failed" and count > 0
    startswith(lower(name), "test_")
    coalesce(last_run.status, "never") != "done"
"""

import ast
import math
import time
from collections.abc import Callable, Mapping
from typing import Any

MAX_LEN = 500
MAX_NODES = 200


class ExprError(Exception):
    pass


def _contains(a, b):
    return b in a if isinstance(a, (str, list, tuple, dict)) else False


FUNCTIONS: dict[str, Callable[..., Any]] = {
    "len": lambda x: len(x) if isinstance(x, (str, list, tuple, dict)) else 0,
    "lower": lambda s: s.lower() if isinstance(s, str) else s,
    "upper": lambda s: s.upper() if isinstance(s, str) else s,
    "contains": _contains,
    "startswith": lambda s, p: isinstance(s, str) and s.startswith(p),
    "endswith": lambda s, p: isinstance(s, str) and s.endswith(p),
    "min": lambda *a: min(a),
    "max": lambda *a: max(a),
    "abs": abs,
    "round": lambda x, n=0: round(x, n),
    "coalesce": lambda *a: next((x for x in a if x is not None), None),
    "text": lambda x: "" if x is None else str(x)[:1000],
    # Time in ms, like every timestamp in Conjury.
    "now": lambda: int(time.time() * 1000),
    "days": lambda n: n * 86_400_000,
    "hours": lambda n: n * 3_600_000,
    "minutes": lambda n: n * 60_000,
}

_CMP = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
    ast.In: lambda a, b: _contains(b, a),
    ast.NotIn: lambda a, b: not _contains(b, a),
    ast.Is: lambda a, b: a is b,
    ast.IsNot: lambda a, b: a is not b,
}
_BIN = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Mod: lambda a, b: a % b,
}


def parse(text: str) -> ast.Expression:
    if not isinstance(text, str) or not text.strip():
        raise ExprError("an expression is required")
    if len(text) > MAX_LEN:
        raise ExprError(f"an expression is at most {MAX_LEN} characters")
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as e:
        raise ExprError(f"cannot read the expression: {e.msg}") from None
    for count, node in enumerate(ast.walk(tree), 1):
        if count > MAX_NODES:
            raise ExprError("the expression is too long")
        if not isinstance(node, _ALLOWED):
            raise ExprError(f"'{type(node).__name__}' is not allowed in an expression")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
                raise ExprError("only these functions exist: " + ", ".join(sorted(FUNCTIONS)))
            if node.keywords:
                raise ExprError("functions take no keyword arguments")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise ExprError("names starting with '_' are not allowed")
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise ExprError("names starting with '_' are not allowed")
    return tree


_ALLOWED = (
    ast.Expression,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.Not,
    ast.USub,
    ast.Compare,
    ast.BinOp,
    *_BIN.keys(),
    *_CMP.keys(),
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.Attribute,
    ast.Call,
    ast.List,
    ast.Tuple,
    ast.IfExp,
)


def _get(value, key):
    if isinstance(value, Mapping):
        return value.get(key)
    return None


def _eval(node, ctx: Mapping[str, Any]):
    match node:
        case ast.Expression(body=body):
            return _eval(body, ctx)
        case ast.Constant(value=v):
            if not isinstance(v, (str, int, float, bool, type(None))):
                raise ExprError("only text, numbers, true/false and None are allowed")
            return v
        case ast.Name(id=name):
            if name in ("true", "True"):
                return True
            if name in ("false", "False"):
                return False
            if name in ("null", "None"):
                return None
            return ctx.get(name)
        case ast.Attribute(value=v, attr=attr):
            return _get(_eval(v, ctx), attr)
        case ast.BoolOp(op=ast.And(), values=values):
            result = True
            for v in values:
                result = _eval(v, ctx)
                if not result:
                    return result
            return result
        case ast.BoolOp(op=ast.Or(), values=values):
            result = False
            for v in values:
                result = _eval(v, ctx)
                if result:
                    return result
            return result
        case ast.UnaryOp(op=ast.Not(), operand=o):
            return not _eval(o, ctx)
        case ast.UnaryOp(op=ast.USub(), operand=o):
            return -_num(_eval(o, ctx))
        case ast.Compare(left=left, ops=ops, comparators=comps):
            a = _eval(left, ctx)
            for op, c in zip(ops, comps, strict=True):
                b = _eval(c, ctx)
                try:
                    if not _CMP[type(op)](a, b):
                        return False
                except TypeError:
                    return False
                a = b
            return True
        case ast.BinOp(left=left, op=op, right=right):
            a, b = _eval(left, ctx), _eval(right, ctx)
            if isinstance(op, ast.Add) and isinstance(a, str) and isinstance(b, str):
                return (a + b)[:10_000]
            a, b = _num(a), _num(b)
            if isinstance(op, (ast.Div, ast.Mod)) and b == 0:
                return None
            out = _BIN[type(op)](a, b)
            if isinstance(out, float) and not math.isfinite(out):
                return None
            return out
        case ast.Call(func=ast.Name(id=name), args=args):
            values = [_eval(a, ctx) for a in args]
            try:
                return FUNCTIONS[name](*values)
            except (TypeError, ValueError):
                return None
        case ast.List(elts=elts) | ast.Tuple(elts=elts):
            return [_eval(e, ctx) for e in elts]
        case ast.IfExp(test=test, body=body, orelse=orelse):
            return _eval(body, ctx) if _eval(test, ctx) else _eval(orelse, ctx)
    raise ExprError("this expression cannot be evaluated")


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ExprError("arithmetic needs numbers")
    return x


def evaluate(text: str, ctx: Mapping[str, Any] | None = None) -> Any:
    """Parse and evaluate `text` against `ctx`. Raises ExprError."""
    return _eval(parse(text), ctx or {})


def check(text: str) -> None:
    """Raise ExprError if `text` is not a valid expression (no evaluation)."""
    parse(text)


def truthy(text: str, ctx: Mapping[str, Any] | None = None) -> bool:
    try:
        return bool(evaluate(text, ctx))
    except ExprError:
        return False
