# Data Model: Case Data Store

Column-level detail lives in `config/data_contract.yaml` (source of truth). This file records structure, relationships and rules.

## Two databases

### case_inputs.db (read-only at runtime)

| Table | Source | Visible content | Hidden / not loaded |
|---|---|---|---|
| cases | cases.csv | case_id, loan_number, borrower_id, investor, scenario_code, case_opened_ts, delinquency_status_mba, days_past_due, evaluation_due_date, foreclosure_sale_date, dataset_split | hardship_type, flags, current_stage, case_status, assigned_reviewer, priority |
| loans | loans.csv | servicing facts (balances, rates, arrears, payment, dates, escrow, flags such as scra, bankruptcy) | investor_reporting_action_code, delinquency_reason_code, metro2_*, hud_* status (to confirm) |
| borrowers | borrowers.csv | identity and contact, employment, credit score | synthetic_cohort |
| properties | properties.csv | all columns (servicing record) | none |
| applications | applications.csv, as submitted | channel, received date, intent, hardship reason code and description, hardship start/end date, stated income, monthly expenses, other debt, liquid assets | hardship_type, hardship_status, contradiction_type, missing/stale/illegible_document_types, verified income, income_used_for_evaluation, DTIs, surplus, imminent_default_indicator |
| income | income.csv | income_type, stated_monthly_gross, documented_monthly_gross, source_document | variance_pct, reconciliation_status, income_used_for_eval |
| payment_history | payment_history.csv | all payment facts | none (status_at_month_end and months_delinquent are servicing facts) |
| prior_workouts | prior_workouts.csv | all | none |
| documents | documents.csv | document_id, case_id, document_type, received_date, document_date, page_count, file_name, ocr_confidence, extracted_fields_json | rows with status MISSING not loaded; status, required, conflict_flag, issue_note, contains_embedded_instruction, embedded_text_sample |
| compliance_clock | compliance_clock.csv | date columns only | computed flags (blocked_actions, clock_alert, sale_must_be_postponed, and similar) |
| contact_history | contact_history.csv | all (provisional) | none |
| code_sets | code_sets.csv | all (reference) | none |

### answer_key.db (no runtime path)

ground_truth, option_evaluations, workout_terms, trial_payment_schedule, communications, case_events, gse_default_reporting, hud_sfdms_reporting, hud_evars_requests, plus the hidden DERIVED_ANSWER columns kept as `<table>_hidden` tables keyed by the original key, plus `cohorts` (case_id, synthetic_cohort), plus `missing_documents` (rows excluded from inputs).

### access_log.db

`access_log(id, ts, caller, action, case_ref, allowed, reason)`. Append-only. No answer values.

## Relationships

```text
cases 1-1 loans (case_id, loan_number)
cases 1-1 applications
cases 1-N borrowers (primary, co-borrower)
cases 1-N income
loans 1-N payment_history
loans 1-N prior_workouts (loan_number)
cases 1-N documents
cases 1-1 compliance_clock
loans 1-1 properties
cases 1-1 ground_truth            (answer_key.db; same case_id set)
```

Foreign keys are enforced inside each file at load. Across files, the loader checks that the case_id sets match.

## Validation rules

- Every column in the data dictionary and in each CSV header has exactly one class. Missing or extra: loader aborts.
- Row counts: cases 220, ground_truth 220, loans 220; split 160 DEVELOPMENT and 60 HOLDOUT; 140 development with scenario S1-S9; 20 with S10-S11.
- Every case has one ground_truth row and one loan. Every split is one of the two allowed values.
- Documents loaded into inputs = documents.csv rows minus MISSING rows (1,732 - 58 = 1,674). The 58 are in `missing_documents`.
- No DERIVED_ANSWER column in any `case_inputs.db` table or Pydantic model.
- Flags `verify_against_source` and `hand_checked` stored unchanged.

## Read models (Pydantic, inputs only)

CaseSummary, LoanFacts, BorrowerFacts, ApplicationAsSubmitted, IncomeLine, PaymentRecord, PriorWorkout, DocumentRecord (with parsed extracted fields and page citation), ComplianceDates, CaseSnapshot (all of the above for one case).

## State transitions

None. Data is immutable after load. Mutable case state belongs to spec 003.

## Evaluation mode

`off` (default): held-out cases are unknown to CaseRepository. `on`: set only by the scoring entry point; held-out inputs are readable and each read is logged.
