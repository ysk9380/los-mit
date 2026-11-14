"""The stored case record as the API and the MCP record tools see it (spec 006).

One function builds it from the workflow store only, so the API (`CaseWorkflowService.get`) and the tool server read the same
thing. It needs no graph, no model and no case-inputs database."""
from __future__ import annotations

from .store import WorkflowStore


def thread_id(case_id: str, run_no: int) -> str:
    return case_id if run_no == 1 else f"{case_id}#{run_no}"


def build_record(store: WorkflowStore, case_id: str) -> dict | None:
    """The case record, or None if there is no such case."""
    run = store.get_run(case_id)
    if run is None:
        return None
    v, n = run["draft_version"], run["run_no"]
    draft = store.draft(case_id, v) if v else None
    out = {"case_id": case_id, "status": run["status"], "step": run["step"], "final_outcome": run["final_outcome"],
           "thread_id": thread_id(case_id, n), "run_no": n, "round": run["round"], "draft": None,
           "findings": store.findings(case_id, n), "deadlines": store.deadlines(case_id, n),
           "reviews": store.decisions(case_id), "assessment": store.assessment(case_id, n),
           "letters": [], "checker": None, "borrower_statement": None, "statement_vs_record": [],
           "agent_runs": store.agent_runs(case_id, n),
           "stopped": ({"agent": run["stopped_agent"], "reason": run["stop_reason"], "step": run["stopped_step"],
                        "at": run["stopped_at"]} if run.get("stopped_agent") else None)}
    st = store.get_statement(case_id)
    if st:
        from loss_mit.graph.statement import statement_vs_record
        out["borrower_statement"] = st
        out["statement_vs_record"] = statement_vs_record(st["statement"], store.get_kv(case_id, n, "snapshot"))
    if draft:
        out["draft"] = {"version": draft["version"], "status": draft["status"], "outcome": draft["outcome"],
                        "recommended_option": draft["recommended_option"], "terms": draft["terms"],
                        "citations": draft["citations"], "rule_refs": draft["rule_refs"],
                        "requires_second_review": draft["requires_second_review"], "detail": draft["payload"]}
        out["letters"] = [{"letter_type": x["letter_type"], "status": x["status"], "body": x["body"]}
                          for x in store.letters(case_id, v)]
        cr = store.checker_report(case_id, v)
        if cr:
            out["checker"] = {"verdict": cr["verdict"], "checks": cr["checks"], "model": cr["model"]}
    return out
