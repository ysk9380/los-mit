"""Record tools for the reviewer assistant (spec 006). Read-only views of the stored case record."""
from __future__ import annotations

from loss_mit.workflow.record import build_record

from ..server import ToolContext, run_tool


def register(app, ctx: ToolContext) -> None:
    def record(case_id: str) -> dict:
        rec = build_record(ctx.store, case_id)
        rec["documents"] = [{"document_type": x["document_type"], "document_date": x["document_date"], "page_count": x["page_count"],
                             "extracted_fields": x["extracted_fields"]} for x in ctx.store.documents(case_id)]
        return rec

    @app.tool()
    def get_case_summary(case_id: str, run_no: int) -> dict:
        """The case's status, outcome, recommended option and key facts."""
        def fn(_):
            rec = record(case_id)
            d = rec.get("draft") or {}
            detail = d.get("detail") or {}
            return {"status": rec.get("status"), "outcome": d.get("outcome"), "recommended_option": d.get("recommended_option"),
                    "eligible_options": detail.get("eligible_options"), "investor": detail.get("investor"),
                    "rule_set": detail.get("rule_set"), "hardship": detail.get("hardship"),
                    "evaluation_income": detail.get("evaluation_income"), "cannot_decide_reason": detail.get("cannot_decide_reason"),
                    "requires_second_review": d.get("requires_second_review")}
        return run_tool(ctx, case_id, run_no, fn, needs_case=False)

    @app.tool()
    def get_term(case_id: str, run_no: int, name: str) -> dict:
        """One computed term (payment figure) with its rule id."""
        def fn(_):
            hit = [t for t in (record(case_id).get("draft") or {}).get("terms") or [] if t["name"] == name]
            return {k: hit[0][k] for k in ("name", "value", "unit", "rule_id", "formula_ref", "inputs_used")} if hit else {"error": "no such term"}
        return run_tool(ctx, case_id, run_no, fn, needs_case=False)

    @app.tool()
    def get_rule_result(case_id: str, run_no: int, option: str) -> dict:
        """Which rules an option passed or failed."""
        def fn(_):
            hit = [{"rule_id": r["rule_id"], "passed": r["passed"], "rule_set_version": r["rule_set_version"]}
                   for r in (record(case_id).get("draft") or {}).get("rule_refs") or [] if r["option"] == option]
            return hit or {"error": "no rule results for that option"}
        return run_tool(ctx, case_id, run_no, fn, needs_case=False)

    @app.tool()
    def get_document_fact(case_id: str, run_no: int, document_type: str) -> dict:
        """A document's date, pages and extracted fields."""
        def fn(_):
            hit = [x for x in record(case_id).get("documents") or [] if x["document_type"] == document_type]
            return hit[0] if hit else {"error": "no such document"}
        return run_tool(ctx, case_id, run_no, fn, needs_case=False)

    @app.tool()
    def list_findings(case_id: str, run_no: int) -> dict:
        """The findings (flags) on the case."""
        def fn(_):
            return [{"id": f["id"], "kind": f["kind"], "document_type": f.get("document_type"), "fact": f.get("fact"),
                     "requires_ack": f.get("requires_ack"), "acknowledged": bool(f.get("acknowledged_by")), "source": f.get("source")}
                    for f in record(case_id).get("findings") or []]          # no detail: it can quote borrower text
        return run_tool(ctx, case_id, run_no, fn, needs_case=False)

    @app.tool()
    def get_deadlines(case_id: str, run_no: int) -> dict:
        """The compliance deadlines and their status."""
        def fn(_):
            return [{k: x.get(k) for k in ("name", "due_date", "status", "source_rule_id")} for x in record(case_id).get("deadlines") or []]
        return run_tool(ctx, case_id, run_no, fn, needs_case=False)

    @app.tool()
    def get_review_history(case_id: str, run_no: int) -> dict:
        """Who has reviewed the case and what they decided."""
        def fn(_):
            return [{k: x.get(k) for k in ("reviewer", "decision", "stage", "decided_at")} for x in record(case_id).get("reviews") or []]
        return run_tool(ctx, case_id, run_no, fn, needs_case=False)
