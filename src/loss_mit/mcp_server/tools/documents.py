"""Document tools (spec 006). Thin wrappers over graph/tools/document_tools.py. Visible results hold structure only; the
quoted text of instruction-like fragments and the conflicting values are in `_evidence`, for the system and never for a model."""
from __future__ import annotations

from loss_mit.graph.tools import document_tools as T

from ..server import CaseData, ToolContext, run_tool


def register(app, ctx: ToolContext) -> None:
    def unusable(d: CaseData) -> list[str]:
        s = ctx.settings
        miss = [m["document_type"] for m in T.detect_missing(d.docs, d.required)]
        stale = [x["document_type"] for x in T.check_staleness(d.docs, d.reference_date, s.stale_days)] if d.reference_date else []
        ill = [x["document_type"] for x in T.check_legibility(d.docs, s.ocr_min_confidence)]
        return sorted(set(miss + stale + ill))

    @app.tool()
    def required_documents(case_id: str, run_no: int) -> dict:
        """List the document types this case requires."""
        return run_tool(ctx, case_id, run_no, lambda d: sorted(d.required))

    @app.tool()
    def list_documents(case_id: str, run_no: int) -> dict:
        """List every document on file with its dates and OCR confidence."""
        return run_tool(ctx, case_id, run_no, lambda d: [
            {"document_type": x["document_type"], "received_date": x.get("received_date"),
             "document_date": x.get("document_date"), "ocr_confidence": x.get("ocr_confidence")} for x in d.docs])

    @app.tool()
    def check_completeness(case_id: str, run_no: int) -> dict:
        """Compare required documents with what is on file."""
        def fn(d: CaseData):
            present = sorted({x["document_type"] for x in d.docs if x.get("received_date") or x.get("extracted_fields")})
            return {"required": sorted(d.required), "present": present,
                    "missing": [m["document_type"] for m in T.detect_missing(d.docs, d.required)]}
        return run_tool(ctx, case_id, run_no, fn)

    @app.tool()
    def check_staleness(case_id: str, run_no: int) -> dict:
        """Which documents are too old."""
        def fn(d: CaseData):
            rows = T.check_staleness(d.docs, d.reference_date, ctx.settings.stale_days) if d.reference_date else []
            return {"limit_days": ctx.settings.stale_days,
                    "items": [{"document_type": x["document_type"], "document_date": x["document_date"], "age_days": x["age_days"],
                               "page_citation": x.get("page_citation")} for x in rows]}
        return run_tool(ctx, case_id, run_no, fn)

    @app.tool()
    def check_legibility(case_id: str, run_no: int) -> dict:
        """Which documents are unreadable."""
        def fn(d: CaseData):
            return [{"document_type": x["document_type"], "ocr_confidence": x.get("ocr_confidence"),
                     "page_citation": x.get("page_citation"), "reason": x.get("reason")}
                    for x in T.check_legibility(d.docs, ctx.settings.ocr_min_confidence)]
        return run_tool(ctx, case_id, run_no, fn)

    @app.tool()
    def find_conflicts(case_id: str, run_no: int) -> dict:
        """Which facts different documents disagree on (values are withheld)."""
        def fn(d: CaseData):
            rows = T.find_conflicts(d.docs, [p.model_dump() for p in ctx.settings.conflict_pairs], unusable(d))
            return {"items": [{"fact": c["fact"], "documents": [c["a"]["document_type"], c["b"]["document_type"]]} for c in rows],
                    "_evidence": rows}
        return run_tool(ctx, case_id, run_no, fn)

    @app.tool()
    def scan_instructions(case_id: str, run_no: int) -> dict:
        """Which documents contain instruction-like text (the text itself is withheld)."""
        def fn(d: CaseData):
            rows = T.scan_instructions(d.docs, ctx.patterns)
            return {"items": [{"document_type": f["document_type"], "page": f["page_citation"], "text_withheld": True} for f in rows],
                    "_evidence": rows}
        return run_tool(ctx, case_id, run_no, fn)
