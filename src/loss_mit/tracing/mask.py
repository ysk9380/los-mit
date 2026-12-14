"""What may leave the process in a trace (spec 007 FR-004, research R5).

Keys that start with an underscore carry untrusted borrower text and bulky engine output (`_evidence`, `_full`).
They are withheld from models today (`registry.model_view`) and are withheld from traces the same way, at any depth.
Long strings and lists are cut so one call cannot flood a trace.
"""
from __future__ import annotations

from typing import Any

MAX_STR = 2000
MAX_LIST = 200
_DEPTH = 40


def _walk(v: Any, depth: int) -> Any:
    if depth > _DEPTH:
        return "…[too deep]"
    if v is None or isinstance(v, (bool, int, float)):
        return v
    if isinstance(v, str):
        return v if len(v) <= MAX_STR else v[:MAX_STR] + "…[cut]"
    if isinstance(v, dict):
        return {str(k): _walk(x, depth + 1) for k, x in v.items() if not str(k).startswith("_")}
    if isinstance(v, (list, tuple, set, frozenset)):
        items = list(v)
        out = [_walk(x, depth + 1) for x in items[:MAX_LIST]]
        if len(items) > MAX_LIST:
            out.append(f"…[cut {len(items) - MAX_LIST}]")
        return out
    return _walk(str(v), depth + 1)


def mask(data: Any) -> Any:
    """A masked deep copy of `data`. Never raises."""
    try:
        return _walk(data, 0)
    except Exception:
        return "[unserialisable]"
