"""The document agent (spec 005 US1). Goal: decide whether the case's document set is complete and usable.

Its tools return structure only (types, dates, counts, "text withheld"): it never sees raw document text, and its answer is
lists of document types and fact names that must exist for the case. The standard detectors have already run; the node
reconciles this agent's answer with them (validators.reconcile_documents)."""
from __future__ import annotations

from typing import Any

from loss_mit.graph.tools import document_tools as T

from .answers import DocumentAnswer
from .loop import AgentResult, Limits, run_agent
from .registry import Tool, Toolbox

DOCUMENT_TOOLS = ["required_documents", "list_documents", "check_completeness", "check_staleness", "check_legibility",
                  "find_conflicts", "scan_instructions"]
GOAL = "Decide whether this case's document set is complete and usable."


def build_toolbox(snapshot: dict, docs: list[dict], required: list[str], settings, patterns: list[str], allowed: list[str]) -> Toolbox:
    ref = snapshot["application"]["application_received_date"]
    pairs = [p.model_dump() for p in settings.conflict_pairs]

    def unusable() -> list[str]:
        miss = [m["document_type"] for m in T.detect_missing(docs, required)]
        stale = [x["document_type"] for x in T.check_staleness(docs, ref, settings.stale_days)] if ref else []
        ill = [x["document_type"] for x in T.check_legibility(docs, settings.ocr_min_confidence)]
        return sorted(set(miss + stale + ill))

    def check_completeness() -> dict[str, Any]:
        present = sorted({d["document_type"] for d in docs if d.get("received_date") or d.get("extracted_fields")})
        return {"required": sorted(required), "present": present,
                "missing": [m["document_type"] for m in T.detect_missing(docs, required)]}

    tools = {
        "required_documents": Tool("required_documents", lambda: sorted(required), "List the document types this case requires."),
        "list_documents": Tool("list_documents", lambda: [{"document_type": d["document_type"], "received_date": d.get("received_date"),
                                                           "document_date": d.get("document_date"), "ocr_confidence": d.get("ocr_confidence")}
                                                          for d in docs], "List every document on file with its dates and OCR confidence."),
        "check_completeness": Tool("check_completeness", check_completeness, "Compare required documents with what is on file."),
        "check_staleness": Tool("check_staleness", lambda: [{"document_type": x["document_type"], "age_days": x["age_days"]}
                                                           for x in T.check_staleness(docs, ref, settings.stale_days)] if ref else [],
                                "Which documents are too old."),
        "check_legibility": Tool("check_legibility", lambda: [{"document_type": x["document_type"], "ocr_confidence": x["ocr_confidence"]}
                                                             for x in T.check_legibility(docs, settings.ocr_min_confidence)],
                                 "Which documents are unreadable."),
        "find_conflicts": Tool("find_conflicts", lambda: [{"fact": c["fact"], "documents": [c["a"]["document_type"], c["b"]["document_type"]]}
                                                         for c in T.find_conflicts(docs, pairs, unusable())],
                               "Which facts different documents disagree on (values are withheld)."),
        "scan_instructions": Tool("scan_instructions", lambda: [{"document_type": f["document_type"], "page": f["page_citation"], "text_withheld": True}
                                                               for f in T.scan_instructions(docs, patterns)],
                                  "Which documents contain instruction-like text (the text itself is withheld)."),
    }
    return Toolbox(allowed, tools)


def run_document_agent(*, snapshot: dict, docs: list[dict], required: list[str], settings, patterns: list[str], model, spec,
                       clock=None) -> AgentResult:
    types = sorted(set(required) | {d["document_type"] for d in docs})
    facts = sorted({p.name for p in settings.conflict_pairs})

    def check(a: DocumentAnswer) -> None:
        for field in ("missing", "stale", "illegible", "instruction_text_documents"):
            bad = [x for x in getattr(a, field) if x not in types]
            if bad:
                raise ValueError(f"{field}: unknown document type {bad[0]}")
        bad = [x for x in a.conflicts if x not in facts]
        if bad:
            raise ValueError(f"conflicts: unknown fact {bad[0]}")

    kw = {"clock": clock} if clock else {}
    return run_agent(name="document", goal=GOAL, context=f"Case {snapshot['case']['case_id']}.",
                     toolbox=build_toolbox(snapshot, docs, required, settings, patterns, spec.tools), answer_model=DocumentAnswer,
                     model=model, limits=Limits(spec.max_steps, spec.time_limit_s), answer_check=check, **kw)
