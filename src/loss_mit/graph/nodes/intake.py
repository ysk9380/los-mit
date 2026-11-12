"""intake: load the case snapshot through spec 001's reads and seed this run's documents from the store."""
from __future__ import annotations

from loss_mit.graph.tools.case_tools import get_case_snapshot_tool


def intake(state, env):
    case_id, run_no = state["case_id"], state["run_no"]
    snap = get_case_snapshot_tool(case_id)
    env.store.put_kv(case_id, run_no, "snapshot", snap)
    have = {d["document_type"] for d in env.store.documents(case_id)}
    if env.store.get_run(case_id)["seed_from_store"]:  # a borrower-opened case counts only what was attached
        for d in snap["documents"]:
            if d["document_type"] not in have:  # an upload always wins over the store's copy
                env.store.upsert_document(case_id, d, "STORE")
    env.store.update_run(case_id, step="intake", status="RUNNING")
    return {"pause_on_missing": env.settings.pause_on_missing_documents}
