"""Calculation method registry. Methods are code; which one an option uses, and its parameters, come from the rule file."""
from . import forbearance, modification, partial_claim, payment_deferral, reinstatement, repayment_plan

METHODS = {
    "reinstatement": reinstatement.run,
    "repayment_plan": repayment_plan.run,
    "payment_deferral": payment_deferral.run,
    "forbearance": forbearance.run,
    "modification": modification.run,
    "partial_claim": partial_claim.run,
}
METHOD_NAMES = set(METHODS)
