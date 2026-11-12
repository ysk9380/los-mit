"""Safe interpreter for the closed expression language (contracts/expression-language.md). No eval."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, DivisionByZero, InvalidOperation
from typing import Any, Callable

OPS = {"all", "any", "not", "eq", "ne", "lt", "lte", "gt", "gte", "in", "is_null",
       "add", "sub", "mul", "div", "min", "max", "ceil", "round", "months_between", "days_between", "add_months"}
LEAVES = {"const", "fact", "param"}


class MissingType:
    def __repr__(self):
        return "MISSING"


MISSING = MissingType()


@dataclass(frozen=True)
class Unknown:
    """Result of an expression that cannot be decided. `missing` names the facts that are needed."""
    missing: frozenset = field(default_factory=frozenset)
    reason: str = ""


def validate_expr(node: Any, path: str = "$") -> list[str]:
    """Structural check used by the loader. Returns a list of problems (empty if fine)."""
    problems: list[str] = []
    if not isinstance(node, dict):
        return [f"{path}: expression must be an object"]
    keys = set(node)
    if "const" in keys:
        return [] if keys <= {"const"} else [f"{path}: const takes no other keys"]
    for leaf in ("fact", "param"):
        if leaf in keys:
            return [] if keys <= {leaf} and isinstance(node[leaf], str) else [f"{path}: bad {leaf} node"]
    op = node.get("op")
    if op not in OPS:
        return [f"{path}: unknown operator {op!r}"]
    args = node.get("args")
    if not isinstance(args, list):
        return [f"{path}: `args` must be a list"]
    arity = {"not": 1, "ceil": 1, "round": 2, "is_null": 1, "in": 2, "months_between": 2, "days_between": 2,
             "add_months": 2, "eq": 2, "ne": 2, "lt": 2, "lte": 2, "gt": 2, "gte": 2, "div": 2}
    if op in arity and len(args) != arity[op]:
        problems.append(f"{path}: {op} needs {arity[op]} args")
    for i, a in enumerate(args):
        problems += validate_expr(a, f"{path}.args[{i}]")
    return problems


def collect_refs(node: Any, kind: str) -> set[str]:
    out: set[str] = set()
    if isinstance(node, dict):
        if kind in node and isinstance(node[kind], str):
            out.add(node[kind])
        for v in node.values():
            out |= collect_refs(v, kind)
    elif isinstance(node, list):
        for v in node:
            out |= collect_refs(v, kind)
    return out


def _num(x):
    if isinstance(x, bool):
        return x
    if isinstance(x, (int, float)):
        return Decimal(str(x))
    return x


@dataclass
class Context:
    facts: dict
    params: dict
    derived: dict = field(default_factory=dict)
    reads: dict = field(default_factory=dict)  # fact name -> value, filled while evaluating

    def get_fact(self, name: str):
        if name in self.facts:
            v = self.facts[name]
            if v is MISSING:
                self.reads[name] = None
                return Unknown(frozenset({name}), f"fact {name} is missing")
            self.reads[name] = v
            return v
        if name in self.derived:
            r = evaluate(self.derived[name], self)
            if not isinstance(r, Unknown):
                self.reads[name] = r
            return r
        return Unknown(frozenset({name}), f"fact {name} is unknown")


def _unknown(vals):
    miss: set = set()
    reasons = []
    found = False
    for v in vals:
        if isinstance(v, Unknown):
            found = True
            miss |= v.missing
            if v.reason:
                reasons.append(v.reason)
    return Unknown(frozenset(miss), "; ".join(reasons)) if found else None


def months_between(d1: date, d2: date) -> Decimal:
    m = (d2.year - d1.year) * 12 + (d2.month - d1.month)
    if d2.day < d1.day:
        m -= 1
    return Decimal(m)


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    year, month = d.year + y, m + 1
    import calendar
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def evaluate(node: dict, ctx: Context):
    if "const" in node:
        v = node["const"]
        return [_num(x) for x in v] if isinstance(v, list) else _num(v)
    if "fact" in node:
        return ctx.get_fact(node["fact"])
    if "param" in node:
        name = node["param"]
        if name not in ctx.params:
            return Unknown(frozenset(), f"parameter {name} not defined")
        return ctx.params[name]
    op = node["op"]
    args = node["args"]

    if op == "all":
        vals = [evaluate(a, ctx) for a in args]
        if any(v is False for v in vals):
            return False
        return _unknown(vals) or True
    if op == "any":
        vals = [evaluate(a, ctx) for a in args]
        if any(v is True for v in vals):
            return True
        return _unknown(vals) or False
    if op == "is_null":
        v = evaluate(args[0], ctx)
        if isinstance(v, Unknown):
            return True
        return v is None

    vals = [evaluate(a, ctx) for a in args]
    u = _unknown(vals)
    if u:
        return u
    if any(v is None for v in vals):
        return Unknown(frozenset(), "a value is null")
    try:
        if op == "not":
            return not vals[0]
        if op in ("eq", "ne", "lt", "lte", "gt", "gte"):
            a, b = vals
            f: Callable = {"eq": lambda: a == b, "ne": lambda: a != b, "lt": lambda: a < b,
                           "lte": lambda: a <= b, "gt": lambda: a > b, "gte": lambda: a >= b}[op]
            return f()
        if op == "in":
            return vals[0] in vals[1]
        if op == "add":
            return sum(vals[1:], vals[0])
        if op == "sub":
            r = vals[0]
            for v in vals[1:]:
                r = r - v
            return r
        if op == "mul":
            r = vals[0]
            for v in vals[1:]:
                r = r * v
            return r
        if op == "div":
            if vals[1] == 0:
                return Unknown(frozenset(), "division by zero")
            return vals[0] / vals[1]
        if op == "min":
            return min(vals)
        if op == "max":
            return max(vals)
        if op == "ceil":
            from decimal import ROUND_CEILING
            return vals[0].to_integral_value(rounding=ROUND_CEILING)
        if op == "round":
            from decimal import ROUND_HALF_UP
            return vals[0].quantize(Decimal(1).scaleb(-int(vals[1])), rounding=ROUND_HALF_UP)
        if op == "months_between":
            return months_between(vals[0], vals[1])
        if op == "days_between":
            return Decimal((vals[1] - vals[0]).days)
        if op == "add_months":
            return add_months(vals[0], int(vals[1]))
    except (TypeError, InvalidOperation, DivisionByZero):
        return Unknown(frozenset(), f"operand types do not fit operator {op}")
    return Unknown(frozenset(), f"unhandled operator {op}")
