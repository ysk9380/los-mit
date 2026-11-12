"""hardship_income: classify the hardship and reconcile stated against documented income. Code does the arithmetic;
a model (if configured) is used only to classify free text when no coded reason exists."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel

from loss_mit.audit.log import LogIntegrityError
from loss_mit.graph.agents.config import load_observation_codes
from loss_mit.graph.agents.hardship_agent import run_hardship_agent
from loss_mit.graph.agents.loop import AgentResult
from loss_mit.graph.agents.validators import reconcile_hardship
from loss_mit.graph.llm import model_name_of, structured_call
from loss_mit.graph.tools.hardship_tools import map_hardship_code, reconcile_income


class HardshipText(BaseModel):
    hardship_class: Literal["TEMPORARY", "PERMANENT", "DISASTER", "UNKNOWN"]


def _fields(docs, dt, unusable):
    d = next((x for x in docs if x["document_type"] == dt), None)
    return (d.get("extracted_fields") or {}) if d and dt not in unusable else {}


def hardship_income(state, env):
    case_id, run_no = state["case_id"], state["run_no"]
    snap = env.store.get_kv(case_id, run_no, "snapshot")
    docs = env.store.documents(case_id)
    summary = env.store.get_kv(case_id, run_no, "doc_summary") or {}
    unusable = summary.get("unusable", [])
    f710 = _fields(docs, "FORM_710_UBAF", unusable)
    letter = _fields(docs, "HARDSHIP_LETTER", unusable)
    cfg = env.hardship.model_dump()
    findings = []

    code = f710.get("hardship_reason") or snap["application"].get("hardship_reason_code")
    h = map_hardship_code(code, letter.get("hardship_expected_duration"),
                          snap["loan"].get("days_past_due"), cfg)
    cite = f710.get("page_citation")
    doc = "FORM_710_UBAF"
    if h["hardship_class"] is None and env.model is not None and letter.get("hardship_reason_text"):
        out = structured_call(env.model, HardshipText,
                              "Classify the hardship described in the quoted letter text.",
                              {"hardship_reason_text": letter.get("hardship_reason_text")}, "classify_hardship")
        if out and out.hardship_class != "UNKNOWN":
            # status still comes from the stated duration by code, never from the model
            t = str(letter.get("hardship_expected_duration") or "").upper()
            status = "RESOLVED" if t == "RESOLVED" else ("ONGOING" if t else None)
            if out.hardship_class == "PERMANENT":
                status = "ONGOING"
            h = {"hardship_class": out.hardship_class, "hardship_status": status, "basis": "MODEL",
                 "support": "classified from hardship letter text by a model"}
            cite, doc = letter.get("page_citation"), "HARDSHIP_LETTER"
    if h["hardship_class"] is None:
        findings.append({"kind": "UNCLASSIFIED_HARDSHIP", "severity": "WARN", "document_type": doc,
                         "detail": "the hardship could not be classified from the record"})
    elif h["hardship_status"] is None:
        findings.append({"kind": "UNCLASSIFIED_HARDSHIP", "severity": "WARN", "document_type": "HARDSHIP_LETTER",
                         "detail": "the hardship status could not be determined from the stated duration"})

    inc = reconcile_income(snap["income"], docs, env.settings.income_fields, env.settings.income_tolerance_pct,
                           unusable)
    for ln in inc["lines"]:
        if ln["status"] == "DISCREPANCY":
            findings.append({"kind": "INCOME_DISCREPANCY", "severity": "WARN", "requires_ack": True,
                             "document_type": ln["source"], "page_citation": ln.get("page_citation"),
                             "detail": f"{ln['source']}: stated {ln['stated']} vs documented {ln['documented']} "
                                       f"({ln['variance_pct']}%); the lower figure {ln['used']} is used"})
    if inc["unresolved"]:
        findings.append({"kind": "INCOME_UNRESOLVED", "severity": "WARN",
                         "detail": "evaluation income could not be settled: a source document is missing, "
                                   "unreadable or stale"})

    assessment = {"hardship_class": h["hardship_class"], "hardship_status": h["hardship_status"],
                  "classification_basis": h["basis"], "support": h["support"], "support_document": doc,
                  "support_citation": cite, "evaluation_income": inc["evaluation_income"],
                  "income_basis": inc["income_basis"], "income_lines": inc["lines"],
                  "discrepancy": inc["discrepancy"], "stated_income": snap["application"].get(
                      "stated_household_gross_monthly_income")}
    env.store.save_assessment(case_id, run_no, assessment)
    if findings:
        env.store.add_findings(case_id, run_no, findings)
    # the agent (if any) runs after the standard assessment is saved; it can add advisory observations and never changes it
    model = env.agent_model("hardship_income")
    if model is not None:
        try:
            result = run_hardship_agent(snapshot=snap, docs=docs, settings=env.settings, hardship=env.hardship, patterns=env.patterns,
                                        unusable=unusable, model=model, spec=env.agents.spec("hardship_income"))
        except LogIntegrityError:
            raise
        except Exception:
            result = AgentResult(outcome="FELL_BACK_UNAVAILABLE", model=model_name_of(model))
        standard = {"hardship_class": assessment["hardship_class"] or "UNKNOWN", "hardship_status": assessment["hardship_status"] or "UNKNOWN",
                    "evaluation_income_source": inc["income_basis"]}
        codes = load_observation_codes()
        rec = reconcile_hardship(standard, result.answer if result.outcome == "COMPLETED" else None, codes)
        if rec["observations"]:
            env.store.add_findings(case_id, run_no, [{"kind": "AGENT_OBSERVATION", "severity": "INFO", "source": "AGENT", "requires_ack": False,
                                                      "detail": codes[c]} for c in rec["observations"]])
        env.store.put_agent_run(case_id, run_no, "HARDSHIP_INCOME", result.model, result.outcome, result.steps, result.answer, rec, result.seconds)
    elif env.model is not None and not env.agents.enabled("hardship_income"):
        env.store.put_agent_run(case_id, run_no, "HARDSHIP_INCOME", model_name_of(env.model), "DISABLED", [], None, None, 0.0)
    env.store.update_run(case_id, step="hardship_income")
    return {}
