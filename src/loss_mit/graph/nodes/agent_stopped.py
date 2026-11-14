"""agent_stopped: the case waits here when an agent could not finish (spec 006). It records the reason and pauses; a reviewer's
re-run resumes the graph, which goes back to the step that stopped. Nothing from the failed step was written."""
from __future__ import annotations

from langgraph.types import interrupt

from loss_mit.audit.wrap import log_event


def agent_stopped(state, env):
    case_id = state["case_id"]
    stop = state["stopped"]
    env.store.set_stopped(case_id, stop["agent"], stop["reason"], stop["step"])
    log_event("AGENT_STOP", stop["agent"].lower(), {"step": stop["step"]}, {"reason": stop["reason"], "case_stopped": True})
    interrupt({"case_id": case_id, "stopped": stop})
    env.store.clear_stopped(case_id)
    env.store.update_run(case_id, status="RUNNING")
    log_event("RESUME", "agent_stopped", {"step": stop["step"]})
    return {"stopped": None, "resume_step": stop["step"]}
