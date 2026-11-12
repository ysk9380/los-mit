"""await_documents: pause until documents arrive (upload) or an actor chooses to proceed incomplete."""
from __future__ import annotations

from langgraph.types import interrupt

from loss_mit.audit.wrap import log_event


def await_documents(state, env):
    case_id, run_no = state["case_id"], state["run_no"]
    summary = env.store.get_kv(case_id, run_no, "doc_summary") or {}
    env.store.update_run(case_id, status="AWAITING_DOCUMENTS", step="await_documents")
    log_event("INTERRUPT", "await_documents", {"needs": {k: summary.get(k) for k in ("missing", "stale", "illegible")}})
    val = interrupt({"case_id": case_id, "needs": {k: summary.get(k) for k in ("missing", "stale", "illegible")}})
    log_event("RESUME", "await_documents", {"proceed_incomplete": bool((val or {}).get("proceed_incomplete"))})
    env.store.update_run(case_id, status="RUNNING")
    return {"proceed_incomplete": bool((val or {}).get("proceed_incomplete"))}
