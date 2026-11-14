"""options (specs 003 and 006): the options agent calls the rules engine through its tools and explains the result. The
draft (outcome, recommended option, figures, rule references) is built from the engine's own results kept in the evidence
ledger, so the agent cannot change it. Nothing is decided or computed here."""
from __future__ import annotations

from loss_mit.audit.wrap import log_event
from loss_mit.graph.agents.claims import check_options_answer, last
from loss_mit.graph.agents.options_agent import run_options_agent
from loss_mit.graph.env import compute_digest
from loss_mit.graph.tools.rules_tools import prior_inputs  # noqa: F401  (used by the checker and the tool server)

from .agent_step import run_agent_step


def _term_list(terms: dict) -> list[dict]:
    out = []
    for f in terms.get("figures", []):
        out.append({"name": f["name"], "value": f["value"], "unit": f.get("unit"),
                    "rule_id": f.get("rule_id") or f"{terms['option']}/{f.get('method')}",
                    "rule_set_version": f["rule_set"]["version"], "unverified": f.get("unverified", True),
                    "inputs_used": sorted((f.get("inputs_used") or {}).keys()), "formula_ref": f.get("formula_ref")})
    return out


def options(state, env):
    case_id, run_no = state["case_id"], state["run_no"]
    spec = env.agents.spec("options")
    out = run_agent_step(env, case_id, run_no, "OPTIONS", "options", "options",
                         lambda model: run_options_agent(case_id=case_id, run_no=run_no, tools=env.tools, model=model, spec=spec))
    if out.stop:
        return {"stopped": out.stop}
    res = out.result
    ledger = res.ledger
    explanations = check_options_answer(res.answer, ledger)
    snap = env.store.get_kv(case_id, run_no, "snapshot")
    assessment = env.store.assessment(case_id, run_no) or {}
    investor = snap["case"]["investor"]
    ev_date = snap["application"]["application_received_date"]  # evaluated as of the date the application arrived

    # the draft comes from the rules engine's own results, kept in the ledger; the agent only explains them
    elig = last(ledger, "evaluate_eligibility")["_full"]
    status = elig["status"]
    flags = elig.get("scope_flags") or []
    outcome = {"RECOMMENDED": "RECOMMENDED", "NO_RETENTION_OPTION": "NO_RETENTION_OPTION",
               "CANNOT_DECIDE": "CANNOT_DECIDE"}[status]
    if outcome == "CANNOT_DECIDE" and elig.get("cannot_decide_reason") == "OUT_OF_SCOPE":
        outcome = "OUT_OF_SCOPE"
    rec = elig.get("recommended_option")
    terms_res, terms = None, []
    if outcome == "RECOMMENDED" and rec:
        terms_res = next(e["result"]["_full"] for e in reversed(ledger)
                         if e["tool"] == "compute_terms" and (e["args"] or {}).get("option") == rec and "_full" in e["result"])
        terms = _term_list(terms_res)

    rule_refs = []
    for o in elig.get("options", []):
        for oc in o.get("outcomes", []):
            rule_refs.append({"option": o["option"], "rule_id": oc["rule_id"], "passed": oc["passed"],
                              "rule_set_version": oc["rule_set"]["version"], "unverified": oc.get("unverified", True)})
    citations = []
    for ln in assessment.get("income_lines", []):
        if ln.get("page_citation"):
            citations.append({"fact": "evaluation_income", "document_type": ln["source"], "page": ln["page_citation"]})
    if assessment.get("support_citation"):
        citations.append({"fact": "hardship_class", "document_type": assessment.get("support_document"), "page": assessment["support_citation"]})
    payload = {
        "outcome": outcome, "recommended_option": rec, "investor": investor, "evaluation_date": ev_date,
        "eligible_options": [o["option"] for o in elig.get("options", []) if o.get("eligible") is True],
        "eligibility_status": status, "cannot_decide_reason": elig.get("cannot_decide_reason"),
        "missing_inputs": elig.get("missing", []), "scope_flags": flags, "rule_set": elig.get("rule_set"),
        "terms_status": (terms_res or {}).get("status"), "terms_missing": (terms_res or {}).get("missing", []),
        "unverified": True, "hardship": {k: assessment.get(k) for k in ("hardship_class", "hardship_status", "classification_basis")},
        "evaluation_income": assessment.get("evaluation_income"), "explanations": explanations,
    }
    env.store.save_draft(case_id, run_no, outcome, rec, terms, rule_refs, citations, compute_digest(env.store, case_id),
                         outcome == "NO_RETENTION_OPTION", payload)
    env.store.update_run(case_id, step="options", draft_version=run_no)
    env.store.put_agent_run(case_id, run_no, "OPTIONS", res.model, res.outcome, res.steps, res.answer,
                            {"accepted": [{"category": "explanation", "item": e["option"]} for e in explanations],
                             "rejected": [{"reason": r} for r in res.rejections]}, res.seconds)
    log_event("RULE_REF", "rule_refs", None, {"investor": investor, "rule_set": elig.get("rule_set")}, rule_refs=rule_refs)
    if citations:
        log_event("CITATION", "document_citations", None, None, citations=citations)
    log_event("STATE", "draft", None, {"version": run_no, "outcome": outcome, "recommended_option": rec, "terms": terms,
                                       "rule_refs": rule_refs, "citations": citations,
                                       "requires_second_review": outcome == "NO_RETENTION_OPTION", "detail": payload})
    if flags:
        env.store.add_findings(case_id, run_no, [
            {"kind": "SCOPE_FLAG", "severity": "WARN", "requires_ack": f == "DISPOSITION_REQUESTED", "source": "AGENT",
             "detail": ("the borrower asked to dispose of the property; disposition options are out of scope"
                        if f == "DISPOSITION_REQUESTED" else f"{f}: passed through as a flag; no automatic effect")} for f in flags])
    if terms_res and terms_res.get("missing"):
        env.store.add_findings(case_id, run_no, [{"kind": "MISSING_INPUT", "severity": "WARN", "source": "AGENT",
                                                  "detail": f"terms need input: {m['fact']}"} for m in terms_res["missing"]])
    return {"draft_version": run_no, "stopped": None}
