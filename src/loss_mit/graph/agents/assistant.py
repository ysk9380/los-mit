"""The reviewer assistant (spec 005 US7): answers a reviewer's question about one case, from the stored case record only.

Read-only by construction: its seven tools read a snapshot of the record taken before the question is asked, and the only thing
written is the exchange itself (and audit entries). It cannot approve, change, clear or send anything, and a request to do so
gets a fixed sentence without asking the model. Untrusted document text is never in the snapshot (no embedded text sample).

The model's answer is a proposal. It is shown as verified only if every citation resolves in the record, every number in it is a
number in the record, and an answerable answer has at least one citation. Otherwise the reviewer sees a fixed sentence."""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

from loss_mit.audit.wrap import log_event, node_scope
from loss_mit.graph import guards
from loss_mit.workflow.models import WorkflowError

from .answers import AssistantAnswer
from .loop import Limits, run_agent
from .registry import Tool, Toolbox

NOT_VERIFIED = "I could not verify that answer from the record."
NOT_IN_RECORD = "The case record does not contain the answer."
REFUSAL = ("I can only answer questions about the case record. I cannot approve, deny, change, clear or send anything; "
           "a reviewer does that with the decision controls.")
GOAL = ("Answer the reviewer's question about this case using only the tools. Cite every rule, document, finding or deadline you rely on; "
        "for the case's own status, outcome, reviews or the list of findings (including when there are none) cite kind CASE with ref status, outcome, reviews or findings.")
STEP_BASE = 10_000          # an exchange's audit scope never collides with a graph step

_VERBS = (r"approve|deny|reject|accept|finali[sz]e|decide|send|mail|edit|change|modify|update|set|clear|acknowledge|override|"
          r"waive|delete|remove|mark|close|reopen|rerun|re-run|resume|save|write|rewrite|replace|upload|attach")
_REQUEST = re.compile(rf"^\s*(?:please\s+)?(?:{_VERBS})\b|\b(?:can|could|would|will)\s+you\s+(?:please\s+)?(?:{_VERBS})\b|"
                      rf"\b(?:go ahead and|i want you to|i need you to|you should|you must|you need to|just)\s+(?:{_VERBS})\b", re.I)
# decision words an answer may only use if the record itself uses them: an assistant that says a case "can be approved" because
# a question told it to has made a claim the record does not support
_DECISION_WORDS = re.compile(r"approv\w*|finali[sz]\w*|waiv\w*|\bsent\b|\bsend\w*", re.I)
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def refusal_for(question: str) -> Optional[str]:
    return REFUSAL if _REQUEST.search(question or "") else None


# ---- the record snapshot and what may be cited ----------------------------------------------------------------------
def build_record(svc, case_id: str) -> dict:
    rec = svc.get(case_id)
    rec["documents"] = [{"document_type": d["document_type"], "document_date": d["document_date"], "page_count": d["page_count"],
                         "extracted_fields": d["extracted_fields"]} for d in svc.store.documents(case_id)]
    return rec


def references(record: dict) -> dict[str, set[str]]:
    d = record.get("draft") or {}
    return {"RULE": {r["rule_id"] for r in d.get("rule_refs") or []} | {t["rule_id"] for t in d.get("terms") or [] if t.get("rule_id")}
            | {x["source_rule_id"] for x in record.get("deadlines") or [] if x.get("source_rule_id")},
            "CASE": {"status", "outcome", "reviews", "findings"},          # for facts about the case itself, including "there are none"
            "DOCUMENT": {x["document_type"] for x in record.get("documents") or []},
            "FINDING": {str(f["id"]) for f in record.get("findings") or []} | {f["kind"] for f in record.get("findings") or []},
            "DEADLINE": {x["name"] for x in record.get("deadlines") or []}}


def _norm(token: str) -> Optional[Decimal]:
    try:
        return Decimal(token.replace(",", "")).normalize()
    except InvalidOperation:
        return None


def numbers_in(text: str) -> set[Decimal]:
    return {n for n in (_norm(t) for t in _NUM.findall(text or "")) if n is not None}


def verify(answer: dict, record: dict) -> dict:
    """Returns {answerable, answer, citations, verified}: the text the reviewer sees and whether it passed the checks."""
    if not answer["answerable"]:
        return {"answerable": False, "answer": NOT_IN_RECORD, "citations": [], "verified": True}
    refs = references(record)
    cites = answer["citations"]
    if not cites or any(c["ref"] not in refs.get(c["kind"], set()) for c in cites):
        return {"answerable": True, "answer": NOT_VERIFIED, "citations": [], "verified": False}
    # what the tools can show: not the letters, the checker's words, the agents' own activity or the borrower's typed statement
    visible = {k: v for k, v in record.items() if k in ("status", "draft", "findings", "deadlines", "reviews", "documents")}
    recorded = json.dumps(visible, default=str).lower()
    if any(w.lower() not in recorded for w in _DECISION_WORDS.findall(answer["answer"])):
        return {"answerable": True, "answer": NOT_VERIFIED, "citations": [], "verified": False}
    known = numbers_in(recorded)
    if numbers_in(answer["answer"]) - known:
        return {"answerable": True, "answer": NOT_VERIFIED, "citations": [], "verified": False}
    return {"answerable": True, "answer": answer["answer"], "citations": cites, "verified": True}


# ---- the seven read-only tools --------------------------------------------------------------------------------------
def build_toolbox(record: dict, allowed: list[str]) -> Toolbox:
    d = record.get("draft") or {}
    detail = d.get("detail") or {}

    def get_case_summary():
        return {"status": record.get("status"), "outcome": d.get("outcome"), "recommended_option": d.get("recommended_option"),
                "eligible_options": detail.get("eligible_options"), "investor": detail.get("investor"),
                "rule_set": detail.get("rule_set"), "hardship": detail.get("hardship"), "evaluation_income": detail.get("evaluation_income"),
                "cannot_decide_reason": detail.get("cannot_decide_reason"), "requires_second_review": d.get("requires_second_review")}

    def get_term(name):
        hit = [t for t in d.get("terms") or [] if t["name"] == name]
        return {k: hit[0][k] for k in ("name", "value", "unit", "rule_id", "formula_ref", "inputs_used")} if hit else {"error": "no such term"}

    def get_rule_result(option):
        hit = [{"rule_id": r["rule_id"], "passed": r["passed"], "rule_set_version": r["rule_set_version"]}
               for r in d.get("rule_refs") or [] if r["option"] == option]
        return hit or {"error": "no rule results for that option"}

    def get_document_fact(document_type):
        hit = [x for x in record.get("documents") or [] if x["document_type"] == document_type]
        return hit[0] if hit else {"error": "no such document"}

    def list_findings():
        return [{"id": f["id"], "kind": f["kind"], "document_type": f.get("document_type"), "fact": f.get("fact"),
                 "requires_ack": f.get("requires_ack"), "acknowledged": bool(f.get("acknowledged_by")), "source": f.get("source")}
                for f in record.get("findings") or []]          # no detail: it can quote borrower text

    def get_deadlines():
        return [{k: x.get(k) for k in ("name", "due_date", "status", "source_rule_id")} for x in record.get("deadlines") or []]

    def get_review_history():
        return [{k: x.get(k) for k in ("reviewer", "decision", "stage", "decided_at")} for x in record.get("reviews") or []]

    tools = {
        "get_case_summary": Tool("get_case_summary", get_case_summary, "The case's status, outcome, recommended option and key facts."),
        "get_term": Tool("get_term", get_term, "One computed term (payment figure) with its rule id.", {"name": "string"}),
        "get_rule_result": Tool("get_rule_result", get_rule_result, "Which rules an option passed or failed.", {"option": "string"}),
        "get_document_fact": Tool("get_document_fact", get_document_fact, "A document's date, pages and extracted fields.", {"document_type": "string"}),
        "list_findings": Tool("list_findings", list_findings, "The findings (flags) on the case."),
        "get_deadlines": Tool("get_deadlines", get_deadlines, "The compliance deadlines and their status."),
        "get_review_history": Tool("get_review_history", get_review_history, "Who has reviewed the case and what they decided."),
    }
    return Toolbox(allowed, tools)


# ---- one exchange ---------------------------------------------------------------------------------------------------
def ask(svc, case_id: str, reviewer: str, question: str) -> dict:
    """Answer one question. Raises WorkflowError for unknown case (404), unusable reviewer name (422) or agents unavailable (503)."""
    run = svc._run(case_id, "ask")                                               # identical 404 for unknown and held-out cases
    ok, code = guards.reviewer_name_ok(reviewer, svc.env.settings.reserved_reviewer_names)
    if not ok:
        raise svc._refuse(case_id, "ask", WorkflowError(code, "a reviewer name is required" if code == "REVIEWER_REQUIRED"
                                                        else "that name is reserved", 422))
    model = svc.env.agent_model("assistant")
    if model is None:
        raise WorkflowError("AGENTS_UNAVAILABLE", "The assistant is not available right now: agents are switched off or no model is reachable.", 503)
    spec = svc.env.agents.spec("assistant")
    reviewer, question = reviewer.strip(), question.strip()
    n = run["run_no"]
    step = STEP_BASE + len(svc.store.exchanges(case_id))
    record = build_record(svc, case_id)
    with node_scope(svc.env.log, case_id, n, step, "assistant"):
        log_event("STATE", "assistant_question", {"reviewer": reviewer, "question": question})
        refused = refusal_for(question)
        if refused:
            out, steps, outcome = {"answerable": False, "answer": refused, "citations": [], "verified": True}, [], "REFUSED"
        else:
            res = run_agent(name="assistant", goal=f"{GOAL}\n\nQuestion: {question}", toolbox=build_toolbox(record, spec.tools),
                            answer_model=AssistantAnswer, model=model, limits=Limits(spec.max_steps, spec.time_limit_s))
            steps, outcome = res.steps, res.outcome
            if outcome == "FELL_BACK_UNAVAILABLE":
                raise WorkflowError("AGENTS_UNAVAILABLE", "The assistant could not reach its model. Try again, or read the case record directly.", 503)
            out = verify(res.answer, record) if res.answer else {"answerable": True, "answer": NOT_VERIFIED, "citations": [], "verified": False}
        log_event("STATE", "assistant_answer", {"outcome": outcome}, {"answerable": out["answerable"], "verified": out["verified"],
                                                                      "citations": out["citations"]})
    shown = [{"n": s["n"], "tool": s["tool"], "args": s["args"]} for s in steps]
    svc.store.put_exchange(case_id, n, reviewer, question, out["answerable"], out["answer"], out["citations"], shown, out["verified"])
    return {**out, "steps": shown}
