"""letters: draft borrower letters from templates and the engine's figures. Stored as DRAFT; nothing is sent."""
from __future__ import annotations

from loss_mit.graph.tools.letter_templates import pick_letter_type, render_letter


def letters(state, env):
    case_id, run_no, v = state["case_id"], state["run_no"], state["draft_version"]
    snap = env.store.get_kv(case_id, run_no, "snapshot")
    draft = env.store.draft(case_id, v)
    summary = env.store.get_kv(case_id, run_no, "doc_summary") or {}
    items = sorted(set(summary.get("missing", [])) | set(summary.get("stale", [])) | set(summary.get("illegible", [])))
    ltype = pick_letter_type(draft["outcome"], bool(items))
    rs = (draft["payload"].get("rule_set") or {})
    out = render_letter(ltype, case_id, snap["loan"]["loan_number"], draft["recommended_option"],
                        f"{rs.get('investor', '')} {rs.get('version', '')}".strip() or None,
                        draft["terms"] if ltype == "OFFER" else [], items,
                        draft["payload"].get("cannot_decide_reason"))
    env.store.save_letter(case_id, v, out["letter_type"], out["body"], out["figures"])
    env.store.update_run(case_id, step="letters")
    return {}
