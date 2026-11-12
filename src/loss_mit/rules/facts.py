"""Build the flat fact map for one evaluation from a CaseSnapshot plus prior-step inputs.

Reads no answer-class field. A null, absent or wrong-type value becomes MISSING. A genuine "no such event"
is None (for example no prior deferral), which the expression language handles through `is_null`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from .calculators.money import to_decimal
from .expr import MISSING

HARDSHIP_CLASSES = {"TEMPORARY", "PERMANENT", "DISASTER", "IMMINENT_DEFAULT"}
HARDSHIP_STATUSES = {"RESOLVED", "ONGOING", "IMMINENT"}


@dataclass(frozen=True)
class DocumentFindings:
    complete: Optional[bool] = None
    missing: tuple = ()
    stale: tuple = ()
    illegible: tuple = ()


@dataclass(frozen=True)
class PlanChoices:
    """Servicer-selected plan choices that the rule files do not determine (see gap-register.md)."""
    forbearance_months: Optional[int] = None
    forbearance_payment_reduction: Optional[Decimal] = None  # 0.5 means payment is cut by half
    post_workout_escrow: Optional[Decimal] = None


@dataclass(frozen=True)
class PriorStepInputs:
    hardship_class: Optional[str] = None
    hardship_status: Optional[str] = None
    evaluation_income: Optional[Decimal] = None
    imminent_default_pass: Optional[bool] = None
    document_findings: DocumentFindings = field(default_factory=DocumentFindings)
    evaluation_date: Optional[date] = None
    plan_choices: PlanChoices = field(default_factory=PlanChoices)

    @classmethod
    def from_dict(cls, d: dict, evaluation_date: date, plan_choices: PlanChoices | None = None) -> "PriorStepInputs":
        df = d.get("document_findings") or {}
        inc = d.get("evaluation_income")
        return cls(
            hardship_class=d.get("hardship_class"), hardship_status=d.get("hardship_status"),
            evaluation_income=to_decimal(inc) if inc not in (None, "") else None,
            imminent_default_pass=d.get("imminent_default_pass"),
            document_findings=DocumentFindings(df.get("complete"), tuple(df.get("missing") or ()),
                                               tuple(df.get("stale") or ()), tuple(df.get("illegible") or ())),
            evaluation_date=evaluation_date, plan_choices=plan_choices or PlanChoices())


def _m(v: Any):
    """None -> MISSING; numbers -> Decimal."""
    if v is None:
        return MISSING
    if isinstance(v, bool) or isinstance(v, (str, date)):
        return v
    if isinstance(v, (int, float, Decimal)):
        return to_decimal(v)
    return v


def _imminent(prior: "PriorStepInputs"):
    """No imminent-default evaluation was run (None) means "not passed", except for an imminent-default
    hardship, where the result is required and its absence is a missing input."""
    if prior.imminent_default_pass is None and prior.hardship_class != "IMMINENT_DEFAULT":
        return False
    return prior.imminent_default_pass


def _ge(a: Optional[date], b: Optional[date]):
    return a is not None and b is not None and a >= b


def _prior_workout_facts(workouts: list) -> dict:
    """Event facts. None means no such event on file (a real value, not missing)."""
    def last(dates):
        dates = [d for d in dates if d is not None]
        return max(dates) if dates else None

    deferrals = [w for w in workouts if w.workout_type and "DEFERRAL" in w.workout_type]
    flex = [w for w in workouts if w.workout_type in ("FLEX_MOD", "FNMA_STANDARD_MOD", "HAMP")]
    trials = [w for w in workouts if w.workout_type and "TRIAL" in w.workout_type and w.plan_status == "FAILED"]
    perm = [w for w in workouts if w.permanent_option and w.plan_status != "FAILED"]
    return {
        "prior_workout_count": Decimal(len(workouts)),
        "prior_deferral_last_completion_date": last([w.completion_date or w.effective_date for w in deferrals]),
        "prior_deferral_cumulative_months": Decimal(sum(int(w.months_deferred or 0) for w in deferrals)),
        "prior_flex_mod_last_effective_date": last([w.effective_date for w in flex]),
        "prior_flex_redefault": any(bool(w.redefault_flag) for w in flex),
        "prior_failed_trial_last_date": last([w.completion_date or w.effective_date for w in trials]),
        "prior_permanent_option_last_date": last([w.completion_date or w.effective_date for w in perm]),
    }


def build_facts(case_snapshot, prior: PriorStepInputs) -> dict:
    L = case_snapshot.loan
    C = case_snapshot.case
    A = case_snapshot.application
    P = case_snapshot.property
    f: dict[str, Any] = {
        # identity of the evaluation
        "investor": _m(C.investor), "evaluation_date": _m(prior.evaluation_date),
        # loan
        "loan_type": _m(L.loan_type), "lien_position": _m(L.lien_position),
        "occupancy_status": _m(L.occupancy_status), "property_type": _m(L.property_type),
        "current_upb": _m(L.current_upb), "current_pi_payment": _m(L.current_pi_payment),
        "monthly_escrow_payment": _m(L.monthly_escrow_payment), "monthly_mi_premium": _m(L.monthly_mi_premium),
        "current_piti": _m(L.current_piti), "current_interest_rate": _m(L.current_interest_rate),
        "remaining_term_months": _m(L.remaining_term_months),
        "origination_date": _m(L.origination_date), "first_payment_date": _m(L.first_payment_date),
        "first_unpaid_installment_date": _m(L.first_unpaid_installment_date),
        "days_past_due": _m(L.days_past_due), "months_past_due": _m(L.months_past_due),
        "interest_arrearage": _m(L.interest_arrearage), "principal_arrearage": _m(L.principal_arrearage),
        "escrow_advance_balance": _m(L.escrow_advance_balance),
        "corporate_advance_balance": _m(L.corporate_advance_balance),
        "accrued_late_fees": _m(L.accrued_late_fees), "total_arrearage": _m(L.total_arrearage),
        "mod_capitalizable_amount": _m(L.mod_capitalizable_amount),
        "total_amount_to_reinstate": _m(L.total_amount_to_reinstate), "suspense_balance": _m(L.suspense_balance),
        "prior_modification_count": _m(L.prior_modification_count),
        "prior_partial_claim_total": _m(L.prior_partial_claim_total),
        "current_property_value": _m(L.current_property_value), "current_mtmltv": _m(L.current_mtmltv),
        # application as submitted
        "monthly_living_expenses": _m(A.monthly_living_expenses),
        "monthly_other_debt_payments": _m(A.monthly_other_debt_payments),
        "liquid_assets": _m(A.liquid_assets),
        # property
        "fema_disaster_declared": _m(P.fema_disaster_declared) if P else MISSING,
        # prior-step inputs
        "hardship_class": _m(prior.hardship_class if prior.hardship_class in HARDSHIP_CLASSES else None),
        "hardship_status": _m(prior.hardship_status if prior.hardship_status in HARDSHIP_STATUSES else None),
        "evaluation_income": _m(prior.evaluation_income),
        "imminent_default_pass": _m(_imminent(prior)),
        "documents_complete": _m(prior.document_findings.complete),
        # plan choices and escrow input (may be absent)
        "forbearance_months": _m(prior.plan_choices.forbearance_months),
        "forbearance_payment_reduction": _m(prior.plan_choices.forbearance_payment_reduction),
        "post_workout_escrow": _m(prior.plan_choices.post_workout_escrow),
    }
    f.update({k: (_m(v) if v is not None else None) if k.endswith("_date") else v
              for k, v in _prior_workout_facts(case_snapshot.prior_workouts).items()})
    return f


def scope_flags(case_snapshot) -> list[str]:
    L = case_snapshot.loan
    flags = []
    if L.scra_active_duty:
        flags.append("SCRA_ACTIVE_DUTY")
    if L.foreclosure_status == "REFERRED":
        flags.append("FORECLOSURE_REFERRED")
    if L.foreclosure_status == "SALE_SCHEDULED":
        flags.append("FORECLOSURE_SALE_SCHEDULED")
    if L.bankruptcy_status and L.bankruptcy_status != "NONE":
        flags.append("BANKRUPTCY_ACTIVE")
    return flags


def load_case(case_id: str, prior: PriorStepInputs, repo=None):
    """The only place the data package is touched."""
    from loss_mit.data.reads import get_case_snapshot
    return get_case_snapshot(case_id, repo)
