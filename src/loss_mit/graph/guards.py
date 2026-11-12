"""Safety guards (spec 003 FR-023 to FR-027, contracts/graph.md invariants). Pure functions over stored facts.

The same rules are enforced again by database triggers in workflow/store.py.
"""
from __future__ import annotations

from typing import Any

DENIAL_OUTCOMES = {"NO_RETENTION_OPTION"}


def norm(name: str | None) -> str:
    return (name or "").strip().lower()


def reviewer_name_ok(name: str | None, reserved: list[str]) -> tuple[bool, str]:
    n = norm(name)
    if not n:
        return False, "REVIEWER_REQUIRED"
    if n in {norm(r) for r in reserved}:
        return False, "REVIEWER_RESERVED"
    return True, ""


def requires_second_review(outcome: str, decision: str) -> bool:
    """Plan D8: a denial needs two reviewers. Accepting a no-option draft is a denial, and rejecting any draft
    denies the request. Choosing another eligible option, or accepting a recommendation, is not a denial."""
    if decision == "REJECT":
        return True
    return decision == "ACCEPT" and outcome in DENIAL_OUTCOMES


def unacknowledged(findings: list[dict], acknowledged_ids: list[str]) -> list[str]:
    ack = set(acknowledged_ids)
    return [f["id"] for f in findings if f.get("requires_ack") and f["id"] not in ack and not f.get("acknowledged_by")]


def can_finalize(run: dict, decisions: list[dict], draft: dict | None, findings: list[dict]) -> tuple[bool, str]:
    """True only if a first decision exists for the current draft and round, flags are acknowledged, the draft is
    current, and (for a denial) a second decision by a different name agrees."""
    if draft is None or draft["status"] not in ("DRAFT", "ACCEPTED"):
        return False, "DRAFT_STALE"
    cur = [d for d in decisions if d["draft_version"] == draft["version"] and d["round"] == run["round"]]
    first = next((d for d in cur if d["stage"] == "FIRST"), None)
    if first is None:
        return False, "NO_REVIEWER_DECISION"
    if unacknowledged(findings, first.get("acknowledged_finding_ids", [])):
        return False, "FLAGS_NOT_ACKNOWLEDGED"
    if requires_second_review(draft["outcome"], first["decision"]):
        second = next((d for d in cur if d["stage"] == "SECOND"), None)
        if second is None:
            return False, "SECOND_REVIEW_REQUIRED"
        if norm(second["reviewer"]) == norm(first["reviewer"]):
            return False, "SAME_REVIEWER"
        if second["decision"] != "ACCEPT":
            return False, "SECOND_REVIEWER_DISAGREES"
    return True, ""
