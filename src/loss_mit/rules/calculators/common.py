"""Shared pieces for calculation methods."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from ..expr import MISSING, add_months


class MissingFacts(Exception):
    def __init__(self, names: list[str], reason: str = ""):
        super().__init__(", ".join(names))
        self.names = names
        self.reason = reason


@dataclass
class Out:
    name: str
    value: Any
    unit: str
    formula: str
    inputs: dict


@dataclass
class CalcResult:
    outputs: list[Out] = field(default_factory=list)
    schedule: list[dict] = field(default_factory=list)

    def values(self) -> dict:
        return {o.name: o.value for o in self.outputs}


class Calc:
    """Records the inputs a figure used so it can be recomputed by hand."""

    def __init__(self, facts: dict, rounding):
        self.facts = facts
        self.r = rounding
        self.res = CalcResult()

    def need(self, *names: str) -> dict:
        missing = [n for n in names if self.facts.get(n, MISSING) is MISSING or self.facts.get(n) is None]
        if missing:
            raise MissingFacts(missing)
        return {n: self.facts[n] for n in names}

    def out(self, name: str, value, unit: str, formula: str, inputs: dict) -> Any:
        self.res.outputs.append(Out(name, value, unit, formula, dict(inputs)))
        return value

    def money(self, x: Decimal) -> Decimal:
        from .money import quantize_money
        return quantize_money(x, self.r.money, self.r.places)

    def rate(self, x: Decimal) -> Decimal:
        from .money import quantize_rate
        return quantize_rate(x, self.r.rate_places)


def first_of_next_month(d: date) -> date:
    return add_months(date(d.year, d.month, 1), 1)
