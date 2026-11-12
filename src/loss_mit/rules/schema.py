"""Pydantic models for rule files (schema version 2). Loaded with parse_float=Decimal so numbers are exact."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Number = Union[Decimal, bool, int]


class Verification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["UNVERIFIED", "CONFIRMED"] = "UNVERIFIED"
    confirmed_by: Optional[str] = None
    confirmed_on: Optional[str] = None
    source_ref: Optional[str] = None


class Rounding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    money: str = "ROUND_HALF_UP"
    places: int = 2
    rate_places: int = 6


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: str
    option: str
    description: str
    guide_ref: Optional[str] = None
    when: Optional[dict] = None
    needs: list[str] = Field(default_factory=list)
    note: Optional[str] = None
    verification: Verification = Field(default_factory=Verification)


class Calc(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: str
    # argument name used by the method -> parameter name in `parameters`
    params: dict[str, str] = Field(default_factory=dict)
    # plain flags for the method (strings or booleans), not policy numbers
    flags: dict[str, Any] = Field(default_factory=dict)


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Optional[str] = None
    in_scope: bool = True
    rules: list[str] = Field(default_factory=list)
    calc: Optional[Calc] = None


class RuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    kind: Literal["investor", "regulation"] = "investor"
    rule_set_id: str
    investor: str
    version: str
    effective_date: date
    supersedes: Optional[str] = None
    source_notes: str = ""
    verify_against_primary_source: Optional[bool] = None
    verification: Verification = Field(default_factory=Verification)
    rounding: Rounding = Field(default_factory=Rounding)
    evaluation_hierarchy: dict[str, list[str]] = Field(default_factory=dict)
    parameters: dict[str, Number] = Field(default_factory=dict)
    parameter_sources: dict[str, str] = Field(default_factory=dict)
    derived_facts: dict[str, dict] = Field(default_factory=dict)
    options: dict[str, Option] = Field(default_factory=dict)
    rules: list[Rule] = Field(default_factory=list)
    alt_framework: Optional[str] = None

    @field_validator("schema_version")
    @classmethod
    def _v(cls, v):
        if v != 2:
            raise ValueError("schema_version must be 2")
        return v

    @model_validator(mode="after")
    def _needs_when(self):
        for r in self.rules:
            opt = self.options.get(r.option)
            in_scope = True if r.option == "ALL" else (opt.in_scope if opt else True)
            if in_scope and r.when is None:
                raise ValueError(f"rule {r.rule_id} is in scope but has no `when`")
        return self

    def rule(self, rule_id: str) -> Rule:
        for r in self.rules:
            if r.rule_id == rule_id:
                return r
        raise KeyError(rule_id)

    @property
    def ref(self) -> dict:
        return {"investor": self.investor, "version": self.version, "effective_date": self.effective_date.isoformat()}
