"""Request shapes (contracts/api.md). The package has no sample JSON files; these are defined by the plan."""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, field_validator


class PlanChoicesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    forbearance_months: Optional[int] = None
    forbearance_payment_reduction: Optional[float] = None
    post_workout_escrow: Optional[float] = None


class SubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    plan_choices: Optional[PlanChoicesIn] = None


class DocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_type: str
    document_date: Optional[str] = None
    received_date: Optional[str] = None
    page_count: Optional[float] = None
    ocr_confidence: Optional[float] = None
    extracted_fields: Optional[dict[str, Any]] = None
    embedded_text_sample: Optional[str] = None

    @field_validator("document_type")
    @classmethod
    def _t(cls, v):
        if not v.strip():
            raise ValueError("document_type is required")
        return v.strip()

    @field_validator("document_date", "received_date")
    @classmethod
    def _d(cls, v):
        if v is not None:
            date.fromisoformat(v)
        return v

    @field_validator("ocr_confidence")
    @classmethod
    def _o(cls, v):
        if v is not None and not 0 <= v <= 1:
            raise ValueError("ocr_confidence must be between 0 and 1")
        return v


class ResumeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str
    proceed_incomplete: bool = True


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str
    actor: str


class ErrorBody(BaseModel):
    code: str
    message: str
    detail: dict[str, Any] = {}


class ErrorResponse(BaseModel):
    """Every error from the API has this body, so the generated client can type it."""
    error: ErrorBody


# ---- response models for the case detail and decision endpoints (so the generated client is typed) ------------------
class _Open(BaseModel):
    model_config = ConfigDict(extra="allow")   # additive fields from the workflow stay visible


class TermOut(_Open):
    name: str
    value: Any
    rule_id: str
    rule_set_version: str
    unverified: bool = True


class CitationOut(_Open):
    fact: str
    document_type: Optional[str] = None
    page: Optional[str] = None


class RuleRefOut(_Open):
    option: str
    rule_id: str
    passed: Optional[bool] = None
    rule_set_version: str
    unverified: bool = True


class DraftOut(_Open):
    version: int
    status: str
    outcome: str
    recommended_option: Optional[str] = None
    terms: list[TermOut]
    citations: list[CitationOut]
    rule_refs: list[RuleRefOut]
    requires_second_review: bool
    detail: dict[str, Any]


class FindingOut(_Open):
    source: str = "CHECKS"
    id: str
    kind: str
    severity: Optional[str] = None
    document_type: Optional[str] = None
    page_citation: Optional[str] = None
    detail: Optional[str] = None
    quoted_text: Optional[str] = None
    requires_ack: bool
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[str] = None


class DeadlineOut(_Open):
    name: str
    source_rule_id: Optional[str] = None
    derived_from: Optional[str] = None
    due_date: Optional[str] = None
    status: str
    blocks: list[str] = []


class LetterOut(_Open):
    letter_type: str
    status: str
    body: str


class CheckOut(_Open):
    name: str
    result: str
    advisory: bool
    detail: str


class CheckerOut(_Open):
    verdict: str
    checks: list[CheckOut]
    model: Optional[str] = None


class ReviewOut(_Open):
    id: int
    stage: str
    reviewer: str
    decision: str
    chosen_option: Optional[str] = None
    reason: str
    created_at: str
    round: int
    draft_version: int
    acknowledged_finding_ids: list[str] = []


class StatementOut(_Open):
    statement: dict[str, Any]
    submitted_at: str


class StatementRowOut(_Open):
    field: str
    label: str
    stated: Optional[str] = None
    on_record: Optional[str] = None
    matches: bool


class AgentStepOut(_Open):
    n: int
    tool: Optional[str] = None
    args: dict[str, Any] = {}
    allowed: bool = True
    result_summary: str = ""
    rationale: str = ""


class AgentRunOut(_Open):
    agent: str
    model: Optional[str] = None
    outcome: str
    seconds: Optional[float] = None
    steps: list[AgentStepOut]
    reconciliation: Optional[dict[str, Any]] = None


class StoppedOut(_Open):
    """An agent could not finish and the case is waiting for a re-run (spec 006). Enumerated values only."""
    agent: str
    reason: str
    step: str
    at: Optional[str] = None


class StatusOut(_Open):
    case_id: str
    status: str
    step: Optional[str] = None
    final_outcome: Optional[str] = None
    thread_id: str


class CaseDetailOut(StatusOut):
    run_no: int
    round: int
    draft: Optional[DraftOut] = None
    findings: list[FindingOut]
    deadlines: list[DeadlineOut]
    reviews: list[ReviewOut]
    assessment: Optional[dict[str, Any]] = None
    letters: list[LetterOut]
    checker: Optional[CheckerOut] = None
    borrower_statement: Optional[StatementOut] = None
    statement_vs_record: list[StatementRowOut]
    agent_runs: list[AgentRunOut] = []
    stopped: Optional[StoppedOut] = None
