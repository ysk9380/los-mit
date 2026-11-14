"""Vocabulary and small models for the case workflow (data-model.md)."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

RUN_STATUSES = ("RUNNING", "AWAITING_DOCUMENTS", "AWAITING_REVIEW", "AWAITING_SECOND_REVIEW", "FINAL",
                "NEEDS_RERUN", "FAILED", "AGENT_STOPPED")
STOP_REASONS = ("MODEL_UNAVAILABLE", "INVALID_ANSWER", "UNSUPPORTED_CLAIM", "STEP_LIMIT", "TIME_LIMIT", "REPEAT", "TOOLS_UNAVAILABLE")
STOP_STEPS = ("documents", "hardship_income", "options")
AGENT_OUTCOMES = ("COMPLETED", "STOPPED_STEPS", "STOPPED_TIME", "STOPPED_REPEAT", "STOPPED_UNSUPPORTED",
                  "FELL_BACK_UNAVAILABLE", "FELL_BACK_INVALID", "TOOLS_UNAVAILABLE")
FINDING_KINDS = ("MISSING", "STALE", "ILLEGIBLE", "CONFLICT", "INCOME_DISCREPANCY", "UNCLASSIFIED_HARDSHIP",
                 "INSTRUCTION_FLAG", "OVERDUE_DEADLINE", "CHECKER_DISPUTE", "SCOPE_FLAG", "INCOME_UNRESOLVED",
                 "BLOCKED_ACTION", "MISSING_INPUT", "AGENT_OBSERVATION")
OUTCOMES = ("RECOMMENDED", "NO_RETENTION_OPTION", "CANNOT_DECIDE", "OUT_OF_SCOPE")
DECISIONS = ("ACCEPT", "CHANGE_OPTION", "REJECT")
STAGES = ("FIRST", "SECOND")


class Finding(BaseModel):
    kind: str
    severity: str = "INFO"  # INFO, WARN, BLOCK
    detail: str
    document_type: Optional[str] = None
    page_citation: Optional[str] = None
    quoted_text: Optional[str] = None
    requires_ack: bool = False
    id: Optional[str] = None


class Term(BaseModel):
    name: str
    value: Any
    rule_id: str
    rule_set_version: str
    unverified: bool = True
    inputs_used: list[str] = Field(default_factory=list)


class DecisionIn(BaseModel):
    reviewer: str
    stage: str = "FIRST"
    decision: str
    chosen_option: Optional[str] = None
    reason: str = ""
    acknowledged_finding_ids: list[str] = Field(default_factory=list)


class WorkflowError(Exception):
    """Refusal with an API error code."""

    def __init__(self, code: str, message: str, http: int = 409, detail: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.http, self.detail = code, message, http, detail or {}
