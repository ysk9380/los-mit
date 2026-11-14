"""Options tools (spec 006). Thin wrappers over the rules engine (graph/tools/rules_tools.py). Nothing is precomputed:
the agent calls these, and the node builds the draft from the full results kept in `_full`."""
from __future__ import annotations

from loss_mit.graph.tools.rules_tools import (compute_terms_tool, evaluate_eligibility_tool, get_rule_version_tool,
                                              prior_inputs)

from ..server import CaseData, ToolContext, run_tool

_OUTCOME = {True: "PASS", False: "FAIL", None: "UNDECIDABLE"}


def register(app, ctx: ToolContext) -> None:
    def prior(d: CaseData) -> dict:
        return prior_inputs(ctx.store.assessment(d.case_id, d.run_no) or {}, ctx.store.get_kv(d.case_id, d.run_no, "doc_summary") or {})

    @app.tool()
    def evaluate_eligibility(case_id: str, run_no: int) -> dict:
        """Run the rules engine's eligibility check for this case: each option, its outcome and its rules."""
        def fn(d: CaseData):
            snap = d.snapshot
            intent = snap["application"].get("borrower_intent")
            if intent not in (None, "RETAIN"):
                # a disposition request is out of scope (constitution): no retention option is recommended, a reviewer takes it
                elig = {"status": "CANNOT_DECIDE", "cannot_decide_reason": "OUT_OF_SCOPE", "options": [], "missing": [],
                        "scope_flags": ["DISPOSITION_REQUESTED"], "rule_set": None, "recommended_option": None}
            else:
                elig = evaluate_eligibility_tool(snap, snap["case"]["investor"], prior(d), snap["application"]["application_received_date"],
                                                 d.run["plan_choices"])
            options = [{"option": o["option"], "outcome": _OUTCOME[o.get("eligible")],
                        "rules": [{"rule_id": r["rule_id"], "passed": r["passed"]} for r in o.get("outcomes", [])]}
                       for o in elig.get("options", []) if o.get("evaluated", True)]
            return {"status": elig["status"], "recommended_option": elig.get("recommended_option"),
                    "cannot_decide_reason": elig.get("cannot_decide_reason"), "options": options,
                    "rule_set": (elig.get("rule_set") or {}).get("version"), "_full": elig}
        return run_tool(ctx, case_id, run_no, fn)

    @app.tool()
    def compute_terms(case_id: str, run_no: int, option: str) -> dict:
        """Compute the terms (payment figures) of one option with the rules engine."""
        def fn(d: CaseData):
            snap = d.snapshot
            t = compute_terms_tool(snap, option, snap["case"]["investor"], prior(d), snap["application"]["application_received_date"],
                                   d.run["plan_choices"])
            return {"option": option, "status": t.get("status"), "missing": t.get("missing", []),
                    "figures": [{"name": f["name"], "value": f["value"]} for f in t.get("figures", [])], "_full": t}
        return run_tool(ctx, case_id, run_no, fn)

    @app.tool()
    def get_rule_version(case_id: str, run_no: int) -> dict:
        """The rule set (investor and version) in effect for this case."""
        def fn(d: CaseData):
            snap = d.snapshot
            r = get_rule_version_tool(snap["case"]["investor"], snap["application"]["application_received_date"])
            return {"investor": snap["case"]["investor"], **r}
        return run_tool(ctx, case_id, run_no, fn)
