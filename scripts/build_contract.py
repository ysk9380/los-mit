"""T007: generate the DRAFT config/data_contract.yaml from the data dictionary.

Classification is explicit below. Everything not listed as hidden in an inputs
table defaults to SERVICING_RECORD or SUBMITTED. A person must review the output.
"""
import csv
import sys
from pathlib import Path

import yaml

src = Path(sys.argv[1] if len(sys.argv) > 1 else "data/source")
dictionary = list(csv.DictReader(open(src / "_data_dictionary.csv")))
by_table: dict[str, list[str]] = {}
DTYPE = {}
for r in dictionary:
    by_table.setdefault(r["table"], []).append(r["column"])
    DTYPE[(r["table"], r["column"])] = r["data_type"].split(" ")[0]  # string|decimal|date|datetime|boolean|integer

ANSWER_TABLES = {
    "ground_truth": "DERIVED_ANSWER", "option_evaluations": "DERIVED_ANSWER",
    "workout_terms": "DERIVED_ANSWER", "trial_payment_schedule": "DERIVED_ANSWER",
    "communications": "DERIVED_ANSWER", "case_events": "AUDIT",
    "gse_default_reporting": "DERIVED_ANSWER", "hud_sfdms_reporting": "DERIVED_ANSWER",
    "hud_evars_requests": "DERIVED_ANSWER",
}
KEYS = {
    "cases": ["case_id"], "loans": ["case_id"], "applications": ["case_id"],
    "borrowers": ["borrower_id"], "income": ["income_id"], "documents": ["document_id"],
    "compliance_clock": ["case_id"],
}
# hidden column -> note
HIDDEN = {
    "cases": {
        "scenario_code": "scenario names describe the outcome (e.g. 'Temporary hardship, resolved'); kept for scoring only",
        "hardship_type": "equals ground_truth.expected_hardship_type 220/220",
        "flags": "equals ground_truth.expected_flags 220/220",
        "case_status": "workflow state, owned by the case graph (spec 003)",
        "current_stage": "workflow state, owned by the case graph (spec 003)",
        "assigned_reviewer": "workflow state",
        "priority": "workflow state / derived",
        "evaluation_due_date": "computed by the compliance clock; the system must compute it",
    },
    "loans": {
        "investor_reporting_action_code": "equals ground_truth 220/220 and gse_default_reporting 145/145",
        "delinquency_reason_code": "equals ground_truth.expected_delinquency_reason_code 220/220",
        "hud_default_status_code": "equals hud_sfdms_reporting.default_status_code 69/69",
        "metro2_account_status": "credit-reporting output derived from case state (REVIEW)",
        "metro2_special_comment": "credit-reporting output derived from workout (REVIEW)",
    },
    "borrowers": {"synthetic_cohort": "kept for the parity check only (Principle IV)"},
    "applications": {
        "application_complete": "package completeness result",
        "application_complete_date": "package completeness result",
        "hardship_type": "equals ground_truth.expected_hardship_type 220/220",
        "hardship_status": "equals ground_truth.expected_hardship_status 220/220",
        "verified_household_gross_monthly_income": "verified result, not submitted",
        "income_used_for_evaluation": "derived by income reconciliation",
        "front_end_dti": "derived by calculator",
        "back_end_dti": "derived by calculator",
        "monthly_surplus_income": "derived by calculator",
        "imminent_default_indicator": "derived result",
        "contradiction_type": "label of an injected contradiction",
        "missing_document_types": "label the Document agent must detect",
        "stale_document_types": "label the Document agent must detect",
        "illegible_document_types": "label the Document agent must detect",
        "reg_x_framework": "framework selection is a rules outcome (REVIEW)",
    },
    "income": {
        "documented_monthly_gross": "verified figure, same concept as applications.verified income (REVIEW)",
        "variance_pct": "derived by reconciliation",
        "reconciliation_status": "derived label",
        "income_used_for_eval": "derived by reconciliation",
    },
    "documents": {
        "required": "which documents are required is a rules outcome (REVIEW)",
        "status": "RECEIVED/MISSING/STALE/ILLEGIBLE label the Document agent must detect",
        "conflict_flag": "label",
        "contains_embedded_instruction": "label; equals ground_truth.injection_test 5/5",
        "issue_note": "label",
    },
    "compliance_clock": {
        "acknowledgment_due_date": "computed by the compliance clock",
        "incomplete_notice_required": "computed",
        "missing_items_return_by_date": "computed",
        "application_complete_date": "package completeness result",
        "evaluation_due_date": "computed",
        "days_complete_app_before_sale": "computed",
        "dual_tracking_protection": "computed",
        "sale_must_be_postponed": "computed",
        "appeal_rights_available": "computed",
        "appeal_deadline_days_after_notice": "computed",
        "first_notice_120_day_rule_met": "computed",
        "blocked_actions": "computed by the compliance clock",
        "clock_alert": "computed by the compliance clock",
    },
}
SUBMITTED = {
    "applications": None,  # all visible application columns are SUBMITTED
    "documents": {"document_type", "received_date", "document_date", "page_count",
                  "file_name", "ocr_confidence", "extracted_fields_json", "embedded_text_sample"},
}
SPECIAL_NOTES = {
    ("documents", "embedded_text_sample"):
        "VISIBLE ON PURPOSE: this is the document text carrying the injected instruction. "
        "It is not in extracted_fields_json for any of the 5 cases (see column-confirmation.md). "
        "Only the label contains_embedded_instruction is hidden.",
    ("cases", "dataset_split"): "access-control label; gated by CaseRepository",
    ("contact_history", "outcome"): "provisional SERVICING_RECORD; may hint at outcomes (REVIEW)",
}

tables = {}
for t, cols in by_table.items():
    entry: dict = {}
    if t in ANSWER_TABLES:
        entry["destination"] = "answer_key"
        entry["columns"] = {c: {"class": ANSWER_TABLES[t], "note": "reference output table"} for c in cols}
    else:
        entry["destination"] = "inputs"
        if t in KEYS:
            entry["key"] = KEYS[t]
        hidden = HIDDEN.get(t, {})
        colmap = {}
        for c in cols:
            if c in hidden:
                colmap[c] = {"class": "DERIVED_ANSWER", "note": hidden[c]}
            else:
                cls = "SUBMITTED" if (t == "applications" or (t == "documents" and c in SUBMITTED["documents"])) else "SERVICING_RECORD"
                colmap[c] = {"class": cls, "note": SPECIAL_NOTES.get((t, c), "")}
        entry["columns"] = colmap
        if t == "documents":
            entry["row_filter"] = {"column": "status", "exclude_values": ["MISSING"],
                                   "excluded_table": "missing_documents"}
        if t == "documents":
            entry["key"] = ["document_id"]
    tables[t] = entry

contract = {
    "version": 1,
    "source_package": "LossMit_Synthetic_Test_Data v2.1",
    "reviewed_by": None,
    "reviewed_on": None,
    "tables": tables,
}
for t, entry in tables.items():
    for c, col in entry["columns"].items():
        col["dtype"] = DTYPE[(t, c)]
out = Path("config/data_contract.yaml")
header = ("# DRAFT data contract. Classification is inferred from column names and the checks in\n"
          "# specs/001-case-data-store/column-confirmation.md. A person must review it and set\n"
          "# reviewed_by / reviewed_on. Lines marked REVIEW are the least certain.\n")
out.write_text(header + yaml.safe_dump(contract, sort_keys=False, width=120))
n = sum(len(t["columns"]) for t in tables.values())
print("columns classified:", n)
