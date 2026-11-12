"""finalize: the only place a case becomes FINAL, and only if the stored decisions allow it (invariants 1, 3, 4)."""
from __future__ import annotations

from loss_mit.audit.wrap import log_event
from loss_mit.graph import guards
from loss_mit.workflow.models import WorkflowError


def final_outcome(draft: dict, first: dict) -> str:
    if first["decision"] == "REJECT":
        return "DENIED"
    if first["decision"] == "CHANGE_OPTION":
        return f"OPTION:{first['chosen_option']}"
    return {"RECOMMENDED": f"OPTION:{draft['recommended_option']}", "NO_RETENTION_OPTION": "DENIED"}.get(
        draft["outcome"], "REFERRED_NO_DECISION")


def finalize(state, env):
    case_id = state["case_id"]
    run = env.store.get_run(case_id)
    draft = env.store.draft(case_id, state["draft_version"])
    decisions = env.store.decisions(case_id, state["draft_version"])
    ok, why = guards.can_finalize(run, decisions, draft, env.store.findings(case_id, run["run_no"]))
    if not ok:
        log_event("REFUSAL", "finalize", {"reason": why})
        return {"final_ok": False, "decision": None}
    first = next(d for d in decisions if d["stage"] == "FIRST" and d["round"] == run["round"])
    try:
        env.store.update_run(case_id, status="FINAL", step="finalize", final_outcome=final_outcome(draft, first))
    except WorkflowError as e:  # the database check refused as well
        log_event("REFUSAL", "finalize", {"reason": e.message})
        return {"final_ok": False, "decision": None}
    env.store.set_draft_status(case_id, state["draft_version"], "ACCEPTED")
    log_event("STATE", "final", None, {"status": "FINAL", "outcome": final_outcome(draft, first)})
    return {"final_ok": True}
