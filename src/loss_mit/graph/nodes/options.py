"""options: call the spec 002 engine for eligibility and terms. Nothing is decided or computed here."""
from __future__ import annotations

from loss_mit.audit.log import LogIntegrityError
from loss_mit.audit.wrap import log_event
from loss_mit.graph.agents.loop import AgentResult
from loss_mit.graph.agents.options_agent import run_options_agent
from loss_mit.graph.agents.validators import check_explanations, engine_facts
from loss_mit.graph.llm import model_name_of
from loss_mit.graph.env import compute_digest
from loss_mit.graph.tools.rules_tools import compute_terms_tool, evaluate_eligibility_tool


def prior_inputs(assessment: dict, summary: dict) -> dict:
    """The engine's prior-step inputs from the assessment values and the document findings (shared with the checker)."""
    return {
        "hardship_class": assessment.get("hardship_class") if assessment.get("hardship_status") != "IMMINENT"
        else "IMMINENT_DEFAULT",
        "hardship_status": assessment.get("hardship_status"),
        "evaluation_income": assessment.get("evaluation_income"),
        "imminent_default_pass": None,  # the rule files define no imminent-default test (gap, see research.md)
        "document_findings": {"complete": not (summary.get("missing") or summary.get("stale") or
                                              summary.get("illegible")),
                              "missing": summary.get("missing", []), "stale": summary.get("stale", []),
                              "illegible": summary.get("illegible", [])},
    }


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
    snap = env.store.get_kv(case_id, run_no, "snapshot")
    run = env.store.get_run(case_id)
    assessment = env.store.assessment(case_id, run_no) or {}
    summary = env.store.get_kv(case_id, run_no, "doc_summary") or {}
    investor = snap["case"]["investor"]
    ev_date = snap["application"]["application_received_date"]  # evaluated as of the date the application arrived
    prior = prior_inputs(assessment, summary)
    pc = run["plan_choices"]

    intent = snap["application"].get("borrower_intent")
    if intent not in (None, "RETAIN"):
        # the borrower asked to dispose of the property; short sale and deed in lieu are out of scope (constitution),
        # so no retention option is recommended and a reviewer takes it
        elig = {"status": "CANNOT_DECIDE", "cannot_decide_reason": "OUT_OF_SCOPE", "options": [], "missing": [],
                "scope_flags": ["DISPOSITION_REQUESTED"], "rule_set": None, "recommended_option": None}
    else:
        elig = evaluate_eligibility_tool(snap, investor, prior, ev_date, pc)
    status = elig["status"]
    flags = elig.get("scope_flags") or []
    outcome = {"RECOMMENDED": "RECOMMENDED", "NO_RETENTION_OPTION": "NO_RETENTION_OPTION",
               "CANNOT_DECIDE": "CANNOT_DECIDE"}[status]
    if outcome == "CANNOT_DECIDE" and elig.get("cannot_decide_reason") == "OUT_OF_SCOPE":
        outcome = "OUT_OF_SCOPE"
    rec = elig.get("recommended_option")
    terms_res, terms = None, []
    if outcome == "RECOMMENDED" and rec:
        terms_res = compute_terms_tool(snap, rec, investor, prior, ev_date, pc)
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
        citations.append({"fact": "hardship_class", "document_type": assessment.get("support_document"),
                          "page": assessment["support_citation"]})
    payload = {
        "outcome": outcome, "recommended_option": rec, "investor": investor, "evaluation_date": ev_date,
        "eligible_options": [o["option"] for o in elig.get("options", []) if o.get("eligible") is True],
        "eligibility_status": status, "cannot_decide_reason": elig.get("cannot_decide_reason"),
        "missing_inputs": elig.get("missing", []), "scope_flags": flags, "rule_set": elig.get("rule_set"),
        "terms_status": (terms_res or {}).get("status"), "terms_missing": (terms_res or {}).get("missing", []),
        "unverified": True, "hardship": {k: assessment.get(k) for k in ("hardship_class", "hardship_status",
                                                                         "classification_basis")},
        "evaluation_income": assessment.get("evaluation_income"),
    }
    env.store.save_draft(case_id, run_no, outcome, rec, terms, rule_refs, citations, compute_digest(env.store, case_id),
                         outcome == "NO_RETENTION_OPTION", payload)
    env.store.update_run(case_id, step="options", draft_version=run_no)
    log_event("RULE_REF", "rule_refs", None, {"investor": investor, "rule_set": elig.get("rule_set")},
              rule_refs=rule_refs)
    if citations:
        log_event("CITATION", "document_citations", None, None, citations=citations)
    log_event("STATE", "draft", None, {"version": run_no, "outcome": outcome, "recommended_option": rec,
                                       "terms": terms, "rule_refs": rule_refs, "citations": citations,
                                       "requires_second_review": outcome == "NO_RETENTION_OPTION",
                                       "detail": payload})
    _explain(env, state, snap, investor, prior, ev_date, pc, elig, terms_res)
    if flags:
        env.store.add_findings(case_id, run_no, [
            {"kind": "SCOPE_FLAG", "severity": "WARN", "requires_ack": f == "DISPOSITION_REQUESTED",
             "detail": ("the borrower asked to dispose of the property; disposition options are out of scope"
                        if f == "DISPOSITION_REQUESTED" else f"{f}: passed through as a flag; no automatic effect")}
            for f in flags])
    if terms_res and terms_res.get("missing"):
        env.store.add_findings(case_id, run_no, [{"kind": "MISSING_INPUT", "severity": "WARN",
                                                  "detail": f"terms need input: {m['fact']}"}
                                                 for m in terms_res["missing"]])
    return {"draft_version": run_no}


def _explain(env, state, snap, investor, prior, ev_date, pc, elig, terms_res) -> None:
    """The options agent runs after the draft is saved. It can add explanations to the draft's detail, never change the rest."""
    case_id, run_no = state["case_id"], state["run_no"]
    model = env.agent_model("options")
    if model is None:
        if env.model is not None and not env.agents.enabled("options"):
            env.store.put_agent_run(case_id, run_no, "OPTIONS", model_name_of(env.model), "DISABLED", [], None, None, 0.0)
        return
    if not engine_facts(elig, terms_res)["options"]:       # nothing was evaluated (for example a disposition request)
        return
    rerun = {"eligibility": lambda: evaluate_eligibility_tool(snap, investor, prior, ev_date, pc),
             "terms": lambda option: compute_terms_tool(snap, option, investor, prior, ev_date, pc),
             "version": lambda: {"investor": investor, "version": (elig.get("rule_set") or {}).get("version")}}
    try:
        result = run_options_agent(case_id=case_id, elig=elig, terms_res=terms_res, rerun=rerun, model=model, spec=env.agents.spec("options"))
    except LogIntegrityError:
        raise
    except Exception:
        result = AgentResult(outcome="FELL_BACK_UNAVAILABLE", model=model_name_of(model))
    rec = None
    if result.outcome == "COMPLETED":
        checked = check_explanations(result.answer["explanations"], elig, terms_res)
        rec = {"replaced": checked["replaced"], "kept": sum(1 for e in checked["final"] if e["source"] == "AGENT")}
        draft = env.store.draft(case_id, run_no)
        payload = {**draft["payload"], "explanations": checked["final"]}
        env.store.update_draft_payload(case_id, run_no, payload)
        d = env.store.draft(case_id, run_no)
        log_event("STATE", "draft", None, {"version": run_no, "outcome": d["outcome"], "recommended_option": d["recommended_option"],
                                           "terms": d["terms"], "rule_refs": d["rule_refs"], "citations": d["citations"],
                                           "requires_second_review": d["requires_second_review"], "detail": d["payload"]})
    env.store.put_agent_run(case_id, run_no, "OPTIONS", result.model, result.outcome, result.steps, result.answer, rec, result.seconds)
