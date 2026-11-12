"""Deterministic rules engine and terms calculator (spec 002). No network, no model."""
from .engine import compute_terms, evaluate_eligibility, run_method
from .facts import DocumentFindings, PlanChoices, PriorStepInputs, build_facts, load_case, scope_flags
from .loader import NoRuleSet, RuleFileError, RuleSetIndex, load_rule_sets
from .results import (EligibilityResult, EligibilityStatus, Figure, Missing, OptionEvaluation, RuleOutcome,
                      RuleSetRef, Terms)
from .versions import get_regx_parameter, get_rule_version

__all__ = [
    "compute_terms", "evaluate_eligibility", "run_method", "DocumentFindings", "PlanChoices", "PriorStepInputs",
    "build_facts", "load_case", "scope_flags", "NoRuleSet", "RuleFileError", "RuleSetIndex", "load_rule_sets",
    "EligibilityResult", "EligibilityStatus", "Figure", "Missing", "OptionEvaluation", "RuleOutcome", "RuleSetRef",
    "Terms", "get_regx_parameter", "get_rule_version",
]
