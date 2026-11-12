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
