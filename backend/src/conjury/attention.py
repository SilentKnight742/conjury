"""Attention v1: severity from rules a mod declares over record cells,
rolled up to parent nodes. Computed on read, so it follows the same
permissions as every other read; a healthy node has no signals."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from .kernel import Store
from .kernel.store import NotFound

# Highest first.
SEVERITIES = ("act_now", "needs_you", "watch", "changed")
Severity = Literal["act_now", "needs_you", "watch", "changed"]
Op = Literal["eq", "ne", "in", "truthy", "gt", "lt", "within_hours"]
_FIELD = re.compile(r"\{([a-z][a-z0-9_]{0,39})\}")


@dataclass(frozen=True)
class Rule:
    """When a record of `shape` has `slot` matching (`op`, `value`), its node
    gets a signal of `severity`, labelled by `label` ("{slot}" fills in)."""

    id: str
    shape: str  # "mod.name" (any version)
    slot: str
    op: Op
    severity: Severity
    label: str
    value: Any = None
    # Optional templates: the line under the label, and a quoted line.
    detail: str | None = None
    quote: str | None = None
    description: str = field(default="", compare=False)

    def matches(self, cells: dict[str, Any], now_ms: int) -> bool:
        v = cells.get(self.slot)
        if self.op == "truthy":
            return bool(v)
        if self.op == "eq":
            return v == self.value
        if self.op == "ne":
            return v != self.value
        if self.op == "in":
            return v in (self.value or ())
        if v is None or isinstance(v, bool):
            return False
        if self.op in ("gt", "lt"):
            if not isinstance(v, int | float):
                return False
            return v > self.value if self.op == "gt" else v < self.value
        # within_hours: a datetime cell no older than `value` hours (and not in the future).
        try:
            at = datetime.fromisoformat(str(v)).timestamp() * 1000
        except ValueError:
            return False
        return 0 <= now_ms - at <= float(self.value) * 3_600_000


def register_rules(store: Store, rules: list[Rule]):
    known = {r.id for r in store.attention_rules}
    for rule in rules:
        if rule.id in known:
            raise ValueError(f"attention rule {rule.id} is already registered")
        store.attention_rules.append(rule)


def _label(template: str, cells: dict[str, dict]) -> tuple[str, bool]:
    """Fill a label; report whether any value it used is tainted."""
    tainted = False

    def fill(m):
        nonlocal tainted
        c = cells.get(m.group(1))
        if c is None or c["value"] is None:
            return "?"
        tainted = tainted or c["tainted"]
        return str(c["value"])[:300]

    return _FIELD.sub(fill, template), tainted


def _signals(store: Store, node_id: int, now_ms: int) -> list[dict]:
    rules = store.attention_rules
    if not rules:
        return []
    out = []
    rows = store._all("SELECT id FROM records WHERE node_id = ? ORDER BY id", (node_id,))
    for row in rows:
        record = store._record_view(row["id"])
        cells = {c["slot"]: c for c in record["cells"]}
        values = {k: c["value"] for k, c in cells.items()}
        for rule in rules:
            if rule.shape != record["shape"] or not rule.matches(values, now_ms):
                continue
            label, tainted = _label(rule.label, cells)
            signal = {
                "rule": rule.id,
                "severity": rule.severity,
                "label": label,
                "record": record["id"],
                "tainted": tainted,
            }
            for part in ("detail", "quote"):
                template = getattr(rule, part)
                if template:
                    text, t = _label(template, cells)
                    signal[part] = text
                    signal["tainted"] = signal["tainted"] or t
            sources = sorted({c["source"] for c in cells.values() if c.get("source")})
            signal["sources"] = [s for s in sources if s != "self"]
            out.append(signal)
    out.sort(key=lambda s: SEVERITIES.index(s["severity"]))
    return out


def subtree_signals(store: Store, actor: str, node_id: int) -> list[dict]:
    """Every signal in a node and its visible descendants, most severe first
    (what a card shows: attention rolls up)."""
    now = store._clock()
    out = []
    for nid in store._subtree(node_id):
        if store.can(actor, "view", nid):
            out += [{**s, "node": nid} for s in _signals(store, nid, now)]
    out.sort(key=lambda s: SEVERITIES.index(s["severity"]))
    return out


def record_signals(store: Store, record_id: int) -> list[dict]:
    row = store._one("SELECT node_id FROM records WHERE id = ?", (record_id,))
    if row is None:
        return []
    return [s for s in _signals(store, row["node_id"], store._clock()) if s["record"] == record_id]


def _top(counts: dict[str, int]) -> str | None:
    return next((s for s in SEVERITIES if counts.get(s)), None)


def node_attention(store: Store, actor: str, node_id: int) -> dict:
    """A node's own signals, and counts rolled up from its visible descendants."""
    row = store._one("SELECT * FROM nodes WHERE id = ?", (node_id,))
    if row is None or not store.can(actor, "view", node_id):
        raise NotFound("node")
    now = store._clock()

    def walk(nid: int) -> dict:
        own = _signals(store, nid, now)
        counts = dict.fromkeys(SEVERITIES, 0)
        for s in own:
            counts[s["severity"]] += 1
        kids = []
        for k in store._all("SELECT id, title FROM nodes WHERE parent_id = ? ORDER BY id", (nid,)):
            if not store.can(actor, "view", k["id"]):
                continue
            sub = walk(k["id"])
            kids.append({"node": k["id"], "title": k["title"], **sub})
            for sev in SEVERITIES:
                counts[sev] += sub["rollup"][sev]
        return {"signals": own, "rollup": counts, "top": _top(counts), "children": kids}

    full = walk(node_id)
    return {
        "node": node_id,
        "signals": full["signals"],
        "rollup": full["rollup"],
        "top": full["top"],
        "children": [
            {"node": c["node"], "title": c["title"], "top": c["top"], "rollup": c["rollup"]}
            for c in full["children"]
        ],
    }
