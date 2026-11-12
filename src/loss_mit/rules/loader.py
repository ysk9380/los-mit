"""Scan, validate and cache rule files."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from .calculators import METHOD_NAMES
from .expr import collect_refs, validate_expr
from .schema import RuleSet


class RuleFileError(Exception):
    """A rule file failed validation. The message names the file and the path inside it."""


class NoRuleSet(Exception):
    pass


class RuleSetIndex:
    def __init__(self, sets: list[RuleSet]):
        self.sets = sorted(sets, key=lambda s: (s.investor, s.effective_date, s.version))

    def versions(self, investor: str) -> list[RuleSet]:
        return [s for s in self.sets if s.investor == investor]

    def investors(self) -> list[str]:
        return sorted({s.investor for s in self.sets})

    def in_effect(self, investor: str, on_date: date) -> RuleSet:
        cands = [s for s in self.versions(investor) if s.effective_date <= on_date]
        if not cands:
            raise NoRuleSet(f"no rule set for {investor} in effect on {on_date.isoformat()}")
        return cands[-1]


def _check(rs: RuleSet, name: str) -> None:
    errs: list[str] = []
    ids = [r.rule_id for r in rs.rules]
    for i in sorted({x for x in ids if ids.count(x) > 1}):
        errs.append(f"$.rules: duplicate rule_id {i}")
    known = set(ids)
    for opt_name, opt in rs.options.items():
        for rid in opt.rules:
            if rid not in known:
                errs.append(f"$.options.{opt_name}.rules: unknown rule {rid}")
        if opt.in_scope and opt.calc is None and rs.kind == "investor":
            errs.append(f"$.options.{opt_name}: in-scope option has no calc")
        if opt.calc:
            if opt.calc.method not in METHOD_NAMES:
                errs.append(f"$.options.{opt_name}.calc.method: unknown method {opt.calc.method}")
            for arg, pname in opt.calc.params.items():
                if pname not in rs.parameters:
                    errs.append(f"$.options.{opt_name}.calc.params.{arg}: unknown parameter {pname}")
    for cls, opts in rs.evaluation_hierarchy.items():
        for o in opts:
            if o not in rs.options:
                errs.append(f"$.evaluation_hierarchy.{cls}: option {o} not defined in options")
    for r in rs.rules:
        if r.option != "ALL" and r.option not in rs.options:
            errs.append(f"$.rules[{r.rule_id}].option: unknown option {r.option}")
        if r.when is not None:
            for p in validate_expr(r.when, f"$.rules[{r.rule_id}].when"):
                errs.append(p)
            for pn in collect_refs(r.when, "param"):
                if pn not in rs.parameters:
                    errs.append(f"$.rules[{r.rule_id}].when: unknown parameter {pn}")
    for fname, expr in rs.derived_facts.items():
        for p in validate_expr(expr, f"$.derived_facts.{fname}"):
            errs.append(p)
        for pn in collect_refs(expr, "param"):
            if pn not in rs.parameters:
                errs.append(f"$.derived_facts.{fname}: unknown parameter {pn}")
    if errs:
        raise RuleFileError(f"{name}: " + "; ".join(errs))


def load_file(path: Path) -> RuleSet:
    try:
        raw = json.loads(path.read_text(), parse_float=Decimal, parse_int=Decimal)
    except json.JSONDecodeError as e:
        raise RuleFileError(f"{path.name}: invalid JSON ({e})") from e
    # schema_version must stay an int for validation
    if isinstance(raw.get("schema_version"), Decimal):
        raw["schema_version"] = int(raw["schema_version"])
    try:
        rs = RuleSet.model_validate(raw)
    except ValidationError as e:
        parts = [f"$.{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()]
        raise RuleFileError(f"{path.name}: " + "; ".join(parts)) from e
    _check(rs, path.name)
    return rs


_cache: dict[str, RuleSetIndex] = {}


def load_rule_sets(folder: str | Path = "rules", use_cache: bool = True) -> RuleSetIndex:
    folder = Path(folder)
    key = str(folder.resolve())
    files = sorted(folder.glob("*.json"))
    stamp = key + "|" + "|".join(f"{p.name}:{p.stat().st_mtime_ns}:{p.stat().st_size}" for p in files)
    if use_cache and stamp in _cache:
        return _cache[stamp]
    sets = [load_file(p) for p in files]
    seen: dict[tuple, str] = {}
    for p, rs in zip(files, sets):
        k = (rs.investor, rs.effective_date)
        if k in seen:
            raise RuleFileError(f"{p.name}: duplicate (investor, effective_date) {k} also in {seen[k]}")
        seen[k] = p.name
    idx = RuleSetIndex(sets)
    if use_cache:
        _cache[stamp] = idx
    return idx
