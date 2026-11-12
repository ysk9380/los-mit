"""Remove each fact in turn. A needed fact gives CANNOT_DECIDE naming it. An unneeded fact changes nothing."""
import dataclasses

import pytest

from loss_mit.rules import EligibilityStatus, evaluate_eligibility, load_rule_sets

from .factory import RULES
from .support import prior_for

IDX = load_rule_sets(RULES, use_cache=False)
CID = "LM-2026-00002"  # FNMA, repayment plan recommended after reinstatement is ineligible

LOAN_NEEDED = ["current_piti", "total_arrearage", "monthly_living_expenses", "monthly_other_debt_payments",
               "total_amount_to_reinstate", "liquid_assets"]
LOAN_NOT_NEEDED = ["months_past_due", "origination_date", "prior_modification_count", "days_past_due",
                   "current_property_value", "mod_capitalizable_amount"]


def blank(s, field):
    if field in ("monthly_living_expenses", "monthly_other_debt_payments", "liquid_assets"):
        return s.model_copy(update={"application": s.application.model_copy(update={field: None})})
    return s.model_copy(update={"loan": s.loan.model_copy(update={field: None})})


def test_baseline(snap, answers):
    s = snap(CID)
    r = evaluate_eligibility(s, "FNMA", prior_for(answers, CID, s), IDX)
    assert r.status == EligibilityStatus.RECOMMENDED and r.recommended_option == "REPAYMENT_PLAN"


@pytest.mark.parametrize("field", LOAN_NEEDED)
def test_needed_fact_missing_cannot_decide(snap, answers, field):
    s = snap(CID)
    r = evaluate_eligibility(blank(s, field), "FNMA", prior_for(answers, CID, s), IDX)
    assert r.status == EligibilityStatus.CANNOT_DECIDE, field
    assert r.recommended_option is None
    assert field in {m.fact for m in r.missing}, (field, [m.fact for m in r.missing])
    assert all(m.rule_id for m in r.missing)


@pytest.mark.parametrize("field", LOAN_NOT_NEEDED)
def test_unneeded_fact_missing_changes_nothing(snap, answers, field):
    s = snap(CID)
    r = evaluate_eligibility(blank(s, field), "FNMA", prior_for(answers, CID, s), IDX)
    assert r.status == EligibilityStatus.RECOMMENDED and r.recommended_option == "REPAYMENT_PLAN"


@pytest.mark.parametrize("field,reason", [("hardship_class", "MISSING_INPUT"), ("hardship_status", "MISSING_INPUT"),
                                          ("evaluation_income", None), ("document_findings", "MISSING_INPUT")])
def test_prior_step_input_missing(snap, answers, field, reason):
    s = snap(CID)
    p = prior_for(answers, CID, s)
    if field == "document_findings":
        from loss_mit.rules import DocumentFindings
        p = dataclasses.replace(p, document_findings=DocumentFindings())
    else:
        p = dataclasses.replace(p, **{field: None})
    r = evaluate_eligibility(s, "FNMA", p, IDX)
    assert r.status == EligibilityStatus.CANNOT_DECIDE and r.recommended_option is None
    assert r.missing
