"""hardship_income (specs 003 and 006): the hardship agent classifies the hardship and settles the income by calling tools.
The assessment and findings are built from the tool results it obtained (the evidence ledger). The income figure is the
calculation tool's, never the agent's. A class taken from letter text (when no coded reason maps) is stored with basis MODEL
and its status is set by code from the stated duration."""
from __future__ import annotations

from loss_mit.graph.agents.claims import check_hardship_answer, last
from loss_mit.graph.agents.config import load_observation_codes
from loss_mit.graph.agents.hardship_agent import run_hardship_agent

from .agent_step import run_agent_step


def _fields(docs, dt, unusable):
    d = next((x for x in docs if x["document_type"] == dt), None)
    return (d.get("extracted_fields") or {}) if d and dt not in unusable else {}


def hardship_income(state, env):
    case_id, run_no = state["case_id"], state["run_no"]
    spec = env.agents.spec("hardship_income")
    out = run_agent_step(env, case_id, run_no, "HARDSHIP_INCOME", "hardship_income", "hardship_income",
                         lambda model: run_hardship_agent(case_id=case_id, run_no=run_no, tools=env.tools, model=model, spec=spec))
    if out.stop:
        return {"stopped": out.stop}
    res = out.result
    ledger = res.ledger
    codes = load_observation_codes()
    claims = check_hardship_answer(res.answer, ledger, codes, tuple(spec.required_tools))
    mapped, inc = last(ledger, "map_hardship_code"), last(ledger, "reconcile_income")

    snap = env.store.get_kv(case_id, run_no, "snapshot")
    docs = env.store.documents(case_id)
    unusable = (env.store.get_kv(case_id, run_no, "doc_summary") or {}).get("unusable", [])
    f710 = _fields(docs, "FORM_710_UBAF", unusable)
    letter = _fields(docs, "HARDSHIP_LETTER", unusable)
    findings = []

    h = {"hardship_class": mapped["hardship_class"], "hardship_status": mapped["hardship_status"], "basis": mapped["basis"],
         "support": mapped["support"]}
    cite, doc = f710.get("page_citation"), "FORM_710_UBAF"
    if h["hardship_class"] is None and res.answer["hardship_class"] != "UNKNOWN":
        # no coded reason: the agent read the letter; the status still comes from the stated duration, by code
        t = str(letter.get("hardship_expected_duration") or "").upper()
        status = "RESOLVED" if t == "RESOLVED" else ("ONGOING" if t else None)
        if res.answer["hardship_class"] == "PERMANENT":
            status = "ONGOING"
        h = {"hardship_class": res.answer["hardship_class"], "hardship_status": status, "basis": "MODEL",
             "support": "classified from hardship letter text by the hardship agent"}
        cite, doc = letter.get("page_citation"), "HARDSHIP_LETTER"
    if h["hardship_class"] is None:
        findings.append({"kind": "UNCLASSIFIED_HARDSHIP", "severity": "WARN", "document_type": doc,
                         "detail": "the hardship could not be classified from the record"})
    elif h["hardship_status"] is None:
        findings.append({"kind": "UNCLASSIFIED_HARDSHIP", "severity": "WARN", "document_type": "HARDSHIP_LETTER",
                         "detail": "the hardship status could not be determined from the stated duration"})

    for ln in inc["lines"]:
        if ln["status"] == "DISCREPANCY":
            findings.append({"kind": "INCOME_DISCREPANCY", "severity": "WARN", "requires_ack": True, "document_type": ln["source"],
                             "page_citation": ln.get("page_citation"),
                             "detail": f"{ln['source']}: stated {ln['stated']} vs documented {ln['documented']} "
                                       f"({ln['variance_pct']}%); the lower figure {ln['used']} is used"})
    if inc["unresolved"]:
        findings.append({"kind": "INCOME_UNRESOLVED", "severity": "WARN",
                         "detail": "evaluation income could not be settled: a source document is missing, unreadable or stale"})
    findings += [{"kind": "AGENT_OBSERVATION", "severity": "INFO", "requires_ack": False, "detail": codes[c]} for c in claims["observations"]]
    for f in findings:
        f["source"] = "AGENT"

    assessment = {"hardship_class": h["hardship_class"], "hardship_status": h["hardship_status"], "classification_basis": h["basis"],
                  "support": h["support"], "support_document": doc, "support_citation": cite,
                  "evaluation_income": inc["evaluation_income"], "income_basis": inc["income_basis"], "income_lines": inc["lines"],
                  "discrepancy": inc["discrepancy"], "stated_income": snap["application"].get("stated_household_gross_monthly_income")}
    env.store.save_assessment(case_id, run_no, assessment)
    if findings:
        env.store.add_findings(case_id, run_no, findings)
    accepted = [{"category": "hardship_class", "item": h["hardship_class"] or "UNKNOWN"},
                {"category": "hardship_status", "item": h["hardship_status"] or "UNKNOWN"},
                {"category": "income_basis", "item": inc["income_basis"]}] + [{"category": "observation", "item": c} for c in claims["observations"]]
    env.store.put_agent_run(case_id, run_no, "HARDSHIP_INCOME", res.model, res.outcome, res.steps, res.answer,
                            {"accepted": accepted, "rejected": [{"reason": r} for r in res.rejections], "dropped": claims["dropped"]}, res.seconds)
    env.store.update_run(case_id, step="hardship_income")
    return {"stopped": None}
