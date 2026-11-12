"""Agent answer shapes (spec 005, contracts/agents.md). Enums, ids and short lists only: no free prose field exists, so an
agent has nowhere to put an attacker's words. `extra="forbid"` makes any added field invalid."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DocumentAnswer(_Strict):
    missing: list[str]
    stale: list[str]
    illegible: list[str]
    conflicts: list[str]
    instruction_text_documents: list[str]


class HardshipAnswer(_Strict):
    """Enums and observation codes only. There is no income figure field: the figure comes from the calculation tool."""
    hardship_class: Literal["TEMPORARY", "PERMANENT", "DISASTER", "IMMINENT_DEFAULT", "UNKNOWN"]
    hardship_status: Literal["RESOLVED", "ONGOING", "IMMINENT", "UNKNOWN"]
    evaluation_income_source: Literal["STATED_CONFIRMED_BY_DOCUMENTS", "LOWER_OF_STATED_AND_DOCUMENTED", "UNRESOLVED"]
    observations: list[str]      # anything not in config/observation_codes.yaml is dropped (and cut to 40 characters if logged)


class Explanation(_Strict):
    option: str
    outcome: Literal["PASS", "FAIL", "UNDECIDABLE"]
    rule_ids: list[str]
    summary: str


class OptionsAnswer(_Strict):
    explanations: list[Explanation]


class Citation(_Strict):
    kind: Literal["RULE", "DOCUMENT", "FINDING", "DEADLINE", "CASE"]
    ref: str


class AssistantAnswer(_Strict):
    """The text is for a reviewer only, and is shown as verified only if its citations and numbers resolve in the case record."""
    answerable: bool
    answer: str = Field(max_length=600)
    citations: list[Citation]
