"""clock: not a node on an edge; a function run after every node (contracts/graph.md). Computes deadlines in code,
stores them, and raises findings for overdue ones. A blocked action is refused by `check_action` in the service."""
from __future__ import annotations

from loss_mit.graph.tools.clock_tools import compute_deadlines
from loss_mit.graph.tools.rules_tools import get_regx_parameters_tool


def clock_step(state, env) -> None:
    case_id, run_no = state["case_id"], state["run_no"]
    snap = env.store.get_kv(case_id, run_no, "snapshot")
    if snap is None:
        return
    summary = env.store.get_kv(case_id, run_no, "doc_summary")
    docs = env.store.documents(case_id)
    rec = snap["compliance"].get("application_received_date") or snap["application"].get("application_received_date")
    incomplete = None
    complete_date = None
    if summary is not None:
        incomplete = bool(summary["missing"] or summary["stale"] or summary["illegible"])
        recd = [d["received_date"] for d in docs if d.get("received_date") and d["document_type"] in summary["required"]]
        complete_date = None if incomplete else max([rec] + recd) if rec else None
    regx = get_regx_parameters_tool(rec or env.settings.as_of_date.isoformat())
    rows = compute_deadlines(rec, snap["compliance"].get("acknowledgment_sent_date"), incomplete, complete_date,
                             snap["compliance"].get("foreclosure_sale_date") or snap["loan"].get("foreclosure_sale_date"),
                             snap["loan"].get("first_unpaid_installment_date"), env.settings.as_of_date.isoformat(),
                             env.settings.due_soon_days, regx)
    env.store.replace_deadlines(case_id, run_no, rows)
    overdue = [r for r in rows if r["status"] == "OVERDUE"]
    have = {(f["kind"], f["detail"]) for f in env.store.findings(case_id, run_no)}
    new = [{"kind": "OVERDUE_DEADLINE", "severity": "WARN", "requires_ack": True,
            "detail": f"{r['name']} was due {r['due_date']} ({r['source_rule_id']}) and is overdue"}
           for r in overdue if ("OVERDUE_DEADLINE", f"{r['name']} was due {r['due_date']} ({r['source_rule_id']}) and "
                                                    "is overdue") not in have]
    if new:
        env.store.add_findings(case_id, run_no, new)
