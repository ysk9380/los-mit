"""review and second_review: pause for a named human. These nodes only read stored decisions; they never decide."""
from __future__ import annotations

from langgraph.types import interrupt

from loss_mit.audit.wrap import log_event
from loss_mit.graph import guards


def review(state, env):
    case_id = state["case_id"]
    run = env.store.get_run(case_id)
    env.store.update_run(case_id, status="AWAITING_REVIEW", step="review")
    log_event("INTERRUPT", "review", {"draft_version": state["draft_version"], "round": run["round"]})
    interrupt({"case_id": case_id, "draft_version": state["draft_version"], "stage": "FIRST", "round": run["round"]})
    run = env.store.get_run(case_id)
    first = next((d for d in env.store.decisions(case_id, state["draft_version"])
                  if d["stage"] == "FIRST" and d["round"] == run["round"]), None)
    draft = env.store.draft(case_id, state["draft_version"])
    if first is None:  # resumed without a stored decision: stay in review
        return {"decision": None}
    log_event("RESUME", "review", {"decision_id": first["id"]})
    return {"decision": first["decision"], "first_reviewer": first["reviewer"],
            "requires_second": guards.requires_second_review(draft["outcome"], first["decision"])}


def second_review(state, env):
    case_id = state["case_id"]
    run = env.store.get_run(case_id)
    env.store.update_run(case_id, status="AWAITING_SECOND_REVIEW", step="second_review")
    log_event("INTERRUPT", "second_review", {"draft_version": state["draft_version"], "round": run["round"]})
    interrupt({"case_id": case_id, "draft_version": state["draft_version"], "stage": "SECOND", "round": run["round"]})
    run = env.store.get_run(case_id)
    second = next((d for d in env.store.decisions(case_id, state["draft_version"])
                   if d["stage"] == "SECOND" and d["round"] == run["round"]), None)
    if second is None:
        return {"second_decision": None}
    log_event("RESUME", "second_review", {"decision_id": second["id"]})
    if second["decision"] != "ACCEPT":  # disagreement: a new round goes back to a first reviewer, both opinions kept
        env.store.update_run(case_id, round=run["round"] + 1, status="AWAITING_REVIEW")
        return {"second_decision": second["decision"], "decision": None}
    return {"second_decision": "ACCEPT"}
