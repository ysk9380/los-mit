"""Spec 002 engine wrapped as audited tools. The workflow computes nothing itself: eligibility and every figure
come from loss_mit.rules. Results are returned as plain JSON so a replay can serve them from the log."""
from __future__ import annotations

from datetime import date
from functools import lru_cache

from loss_mit.audit.wrap import audited


@lru_cache(maxsize=1)
def _index():
    from loss_mit.rules import load_rule_sets
    from loss_mit.graph.settings import RULES_DIR
    return load_rule_sets(RULES_DIR, use_cache=False)


def _prior(prior: dict, evaluation_date: str, plan_choices: dict):
    from decimal import Decimal
    from loss_mit.rules import PlanChoices, PriorStepInputs
    pc = PlanChoices(
        forbearance_months=plan_choices.get("forbearance_months"),
        forbearance_payment_reduction=(Decimal(str(plan_choices["forbearance_payment_reduction"]))
                                       if plan_choices.get("forbearance_payment_reduction") is not None else None),
        post_workout_escrow=(Decimal(str(plan_choices["post_workout_escrow"]))
                             if plan_choices.get("post_workout_escrow") is not None else None))
    return PriorStepInputs.from_dict(prior, date.fromisoformat(evaluation_date), pc)


def _snapshot(snapshot: dict):
    from loss_mit.data.models import CaseSnapshot
    return CaseSnapshot.model_validate(snapshot)


@audited("evaluate_eligibility")
def evaluate_eligibility_tool(snapshot: dict, investor: str, prior: dict, evaluation_date: str,
                              plan_choices: dict) -> dict:
    from loss_mit.rules import evaluate_eligibility
    res = evaluate_eligibility(_snapshot(snapshot), investor, _prior(prior, evaluation_date, plan_choices), _index())
    return res.model_dump(mode="json")


@audited("compute_terms")
def compute_terms_tool(snapshot: dict, option: str, investor: str, prior: dict, evaluation_date: str,
                       plan_choices: dict) -> dict:
    from loss_mit.rules import compute_terms
    t = compute_terms(_snapshot(snapshot), option, _index(), _prior(prior, evaluation_date, plan_choices),
                      investor=investor)
    return t.model_dump(mode="json")


@audited("get_rule_version")
def get_rule_version_tool(investor: str, on_date: str) -> dict:
    from loss_mit.rules import get_rule_version
    r = get_rule_version(investor, date.fromisoformat(on_date), _index())
    return r.model_dump(mode="json") if hasattr(r, "model_dump") else {"version": str(r)}


@audited("get_regx_parameters")
def get_regx_parameters_tool(on_date: str) -> dict:
    """All Reg X parameters in effect on a date, with the rule-set reference they came from."""
    rs = _index().in_effect("REGX", date.fromisoformat(on_date))
    return {"parameters": {k: (str(v) if not isinstance(v, (int, float, str)) else v) for k, v in rs.parameters.items()},
            "version": rs.version, "effective_date": str(rs.effective_date)}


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
