"""Graph state. Ids and small enumerated fields only: routing reads these, never free text (contracts/graph.md)."""
from __future__ import annotations

from typing import Optional, TypedDict


class CaseState(TypedDict, total=False):
    case_id: str
    run_no: int
    step: int
    proceed_incomplete: bool
    pause_on_missing: bool
    missing_blocking: bool
    draft_version: int
    decision: Optional[str]
    requires_second: bool
    second_decision: Optional[str]
    first_reviewer: Optional[str]
    final_ok: bool
    stopped: Optional[dict]        # {agent, reason, step} when an agent could not finish (spec 006)
    resume_step: Optional[str]     # the step to go back to after a stopped agent is re-run
