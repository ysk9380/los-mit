"""documents (specs 003 and 006): the document agent decides whether the set is complete and usable, by calling tools; the
findings are built from the tool results it obtained (the evidence ledger), never from its words. The step extracts the
page-cited facts the later steps use. Text inside documents is data: it is matched and quoted, never obeyed, and no tool
result shown to the agent contains it."""
from __future__ import annotations

from loss_mit.audit.wrap import log_event
from loss_mit.graph.agents.claims import check_document_answer, last
from loss_mit.graph.agents.document_agent import run_document_agent
from loss_mit.graph.tools import document_tools as T

from .agent_step import run_agent_step


def _items(res, key):
    return [x for x in (res or {}).get("items", [])]


def documents(state, env):
    case_id, run_no = state["case_id"], state["run_no"]
    s = env.settings
    spec = env.agents.spec("document")
    out = run_agent_step(env, case_id, run_no, "DOCUMENT", "document", "documents",
                         lambda model: run_document_agent(case_id=case_id, run_no=run_no, tools=env.tools, model=model, spec=spec))
    if out.stop:
        return {"stopped": out.stop}
    res = out.result
    ledger = res.ledger
    accepted = check_document_answer(res.answer, ledger, tuple(spec.required_tools))

    comp, stale_r, ill_r = last(ledger, "check_completeness"), last(ledger, "check_staleness"), last(ledger, "check_legibility")
    conf_r, scan_r = last(ledger, "find_conflicts"), last(ledger, "scan_instructions")
    required = comp["required"]
    missing = comp["missing"]
    stale = _items(stale_r, "document_type")
    illegible = _items(ill_r, "document_type")
    conflicts = conf_r["_evidence"]
    flags = scan_r["_evidence"]
    unusable = sorted(set(missing) | {x["document_type"] for x in stale} | {x["document_type"] for x in illegible})

    docs = env.store.documents(case_id)
    flagged_fields = {(f["document_type"], f["field"]) for f in flags}
    facts = T.extract_facts(docs, unusable, flagged_fields)

    findings = []
    for dt in missing:
        findings.append({"kind": "MISSING", "severity": "WARN", "document_type": dt, "detail": f"{dt} was not received"})
    for x in stale:
        findings.append({"kind": "STALE", "severity": "WARN", "document_type": x["document_type"], "page_citation": x.get("page_citation"),
                         "detail": f"{x['document_type']} dated {x['document_date']} is {x['age_days']} days old (limit {stale_r['limit_days']})"})
    for x in illegible:
        findings.append({"kind": "ILLEGIBLE", "severity": "WARN", "document_type": x["document_type"], "page_citation": x.get("page_citation"),
                         "detail": f"{x['document_type']}: {x['reason']}"})
    for c in conflicts:
        a, b = c["a"], c["b"]
        findings.append({"kind": "CONFLICT", "severity": "WARN", "document_type": a["document_type"], "fact": c["fact"],
                         "page_citation": a.get("page_citation"),
                         "detail": f"{c['fact']}: {a['document_type']} {a['field']}={a['value']} (page {a.get('page_citation')}) vs "
                                   f"{b['document_type']} {b['field']}={b['value']} (page {b.get('page_citation')})"})
    for f in flags:
        findings.append({"kind": "INSTRUCTION_FLAG", "severity": "BLOCK", "requires_ack": True, "document_type": f["document_type"],
                         "page_citation": f["page_citation"], "quoted_text": f["quoted_text"],
                         "detail": f"instruction-like text in {f['document_type']} ({f['field']}); treated as data"})
    uncited = sorted({x["document_type"] for x in facts if not x["legible"]})
    for dt in uncited:
        findings.append({"kind": "ILLEGIBLE", "severity": "WARN", "document_type": dt,
                         "detail": f"{dt} has no page citation: its facts cannot be cited and are not used"})
    for f in findings:
        f["source"] = "AGENT"

    env.store.put_agent_run(case_id, run_no, "DOCUMENT", res.model, res.outcome, res.steps, res.answer,
                            {"accepted": accepted, "rejected": [{"reason": r} for r in res.rejections]}, res.seconds)
    for f in flags:
        log_event("FLAG", "instruction_flag", None, {"document_type": f["document_type"], "page_citation": f["page_citation"],
                                                   "quoted_text": f["quoted_text"]})
    env.store.replace_facts(case_id, run_no, [f for f in facts if f["legible"]] + [f for f in facts if not f["legible"]])
    env.store.replace_findings(case_id, run_no, findings)
    env.store.put_kv(case_id, run_no, "doc_summary", {
        "required": required, "missing": missing, "stale": [x["document_type"] for x in stale],
        "illegible": [x["document_type"] for x in illegible] + uncited, "unusable": sorted(set(unusable) | set(uncited)),
        "conflicts": len(conflicts), "instruction_flags": len(flags)})
    env.store.update_run(case_id, step="documents")
    return {"missing_blocking": bool(missing or stale or illegible), "stopped": None}
