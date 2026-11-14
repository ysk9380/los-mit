"""Edge choices (contracts/graph.md). Plain Python over typed state only. This module imports no model code and
reads no free text: a document or a model can never choose an edge."""
from __future__ import annotations

from typing import Any

ROUTE_FIELDS = ("missing_blocking", "proceed_incomplete", "pause_on_missing", "decision", "requires_second",
                "second_decision", "stopped", "resume_step")


def route_after_documents(state: dict[str, Any]) -> str:
    if state.get("stopped"):
        return "agent_stopped"
    if state.get("missing_blocking") and state.get("pause_on_missing") and not state.get("proceed_incomplete"):
        return "await_documents"
    return "hardship_income"


def route_decision(state: dict[str, Any]) -> str:
    if state.get("decision") not in ("ACCEPT", "CHANGE_OPTION", "REJECT"):
        return "review"
    return "second_review" if state.get("requires_second") else "finalize"


def route_second(state: dict[str, Any]) -> str:
    return "finalize" if state.get("second_decision") == "ACCEPT" else "review"


def route_after_hardship(state: dict[str, Any]) -> str:
    return "agent_stopped" if state.get("stopped") else "options"


def route_after_options(state: dict[str, Any]) -> str:
    return "agent_stopped" if state.get("stopped") else "letters"


STEPS = ("documents", "hardship_income", "options")


def route_after_stop(state: dict[str, Any]) -> str:
    """Back to the step whose agent stopped. Only the three agent steps are valid; anything else goes to documents."""
    step = state.get("resume_step")
    return step if step in STEPS else "documents"
