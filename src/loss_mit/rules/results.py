"""Frozen, JSON-serialisable result objects. Every conclusion carries rule_id, rule-set reference and inputs used."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, field_serializer


class RuleSetRef(BaseModel):
    model_config = ConfigDict(frozen=True)
    investor: str
    version: str
    effective_date: str
    verification_status: str = "UNVERIFIED"


class Missing(BaseModel):
    model_config = ConfigDict(frozen=True)
    fact: str
    rule_id: Optional[str] = None
    reason: str = ""


def _plain(v: Any):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return v


class RuleOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)
    rule_id: str
    passed: Optional[bool]  # None = undecidable
    description: str = ""
    reason: str = ""
    inputs_used: dict[str, Any] = {}
    rule_set: RuleSetRef
    unverified: bool = True

    @field_serializer("inputs_used")
    def _s(self, v):
        return _plain(v)


class OptionEvaluation(BaseModel):
    model_config = ConfigDict(frozen=True)
    option: str
    in_scope: bool = True
    eligible: Optional[bool] = None  # None = undecidable; also None when not evaluated
    evaluated: bool = True
    hierarchy_rank: Optional[int] = None
    outcomes: list[RuleOutcome] = []
    note: str = ""


class EligibilityStatus(str, Enum):
    RECOMMENDED = "RECOMMENDED"
    NO_RETENTION_OPTION = "NO_RETENTION_OPTION"
    CANNOT_DECIDE = "CANNOT_DECIDE"


class EligibilityResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    status: EligibilityStatus
    recommended_option: Optional[str] = None
    options: list[OptionEvaluation] = []
    missing: list[Missing] = []
    cannot_decide_reason: Optional[str] = None
    scope_flags: list[str] = []
    requires_review: bool = True
    requires_second_reviewer: bool = False
    rule_set: Optional[RuleSetRef] = None
    unverified: bool = True
    disposition_referral: bool = False


class Figure(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str
    value: Any
    unit: str
    rule_id: Optional[str]
    method: str
    inputs_used: dict[str, Any]
    formula_ref: str
    rule_set: RuleSetRef
    unverified: bool = True

    @field_serializer("value", "inputs_used")
    def _s(self, v):
        return _plain(v)


class ScheduleLine(BaseModel):
    model_config = ConfigDict(frozen=True)
    number: int
    due_date: Optional[str] = None
    amount: Any
    component: str

    @field_serializer("amount")
    def _s(self, v):
        return _plain(v)


class Terms(BaseModel):
    model_config = ConfigDict(frozen=True)
    status: Literal["COMPUTED", "CANNOT_DECIDE"] = "COMPUTED"
    option: str
    figures: list[Figure] = []
    schedule: list[ScheduleLine] = []
    missing: list[Missing] = []
    cannot_decide_reason: Optional[str] = None
    rule_set: Optional[RuleSetRef] = None
    unverified: bool = True

    def figure(self, name: str) -> Figure:
        for f in self.figures:
            if f.name == name:
                return f
        raise KeyError(name)

    def value(self, name: str):
        return self.figure(name).value
