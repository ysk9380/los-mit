# Research: Case Data Store with Sealed Answer Key

All Technical Context items are resolved. No NEEDS CLARIFICATION remain. Items marked **Confirm** are assumptions for task 1 or the human review.

## Finding F1 - The package mixes inputs and answers (verified in planning)

Compared with `ground_truth.csv` on the real package (220 rows each, exact match):

| Source column | Matches ground_truth column | Rows matching |
|---|---|---|
| cases.hardship_type | expected_hardship_type | 220 / 220 |
| cases.flags | expected_flags | 220 / 220 |
| applications.hardship_type | expected_hardship_type | 220 / 220 |
| applications.hardship_status | expected_hardship_status | 220 / 220 |
| loans.investor_reporting_action_code | expected_investor_reporting_action_code | 220 / 220 |
| loans.delinquency_reason_code | expected_delinquency_reason_code | 220 / 220 |

**New beyond the brief:** `loans.investor_reporting_action_code` and `loans.delinquency_reason_code` are answers, not servicing facts. Likely the same for `loans.metro2_*`, `loans.hud_default_status_code` and `loans.hud_*` columns (**Confirm** in task 1; each is derived from the same scenario).

Other confirmed leak routes:
- `documents.status` has RECEIVED 1647, MISSING 58, STALE 17, ILLEGIBLE 10. **A MISSING row existing at all tells the agent the document is missing.** Plan: MISSING-status rows are not loaded into `case_inputs.db` (an absent document is an absent row). They stay in the answer key for scoring.
- `documents.required` encodes which documents the rules demand. That is a rule outcome. Hidden, because the Document agent should derive required items from the rule files (spec 003/later).
- `documents.contains_embedded_instruction` is True on 5 rows, matching `ground_truth.injection_test` True on 5 cases. Hidden, with `embedded_text_sample`. The embedded text itself may still appear inside `extracted_fields_json` or file content, which is the realistic test.
- `compliance_clock`: the date columns are facts, but `blocked_actions`, `clock_alert`, `sale_must_be_postponed`, `incomplete_notice_required`, `dual_tracking_protection`, `first_notice_120_day_rule_met` are outputs of the compliance logic (**Confirm**). Dates stay as SERVICING_RECORD. The computed fields go to the answer key.
- `cases.current_stage`, `case_status`, `assigned_reviewer`, `priority`: workflow state, not intake facts. Hidden from the case-processing view (**Confirm**; spec 003 owns live state).

Whole-table reference outputs go to `answer_key.db`: ground_truth, option_evaluations, workout_terms, trial_payment_schedule, communications, case_events, gse_default_reporting, hud_sfdms_reporting, hud_evars_requests.

## Decisions

### D1 - Two database files, not one with permissions
- **Decision**: `case_inputs.db` and `answer_key.db`, built separately.
- **Rationale**: SQLite has no per-table permissions. With separate files the runtime configuration simply does not contain the answer key path, so no agent, API or tool can reach it by mistake or by prompt.
- **Alternatives**: one file with views (views are bypassable by name); an application-level flag (a convention, not a barrier); an encrypted answer file (adds key handling for no gain in a local capstone).

### D2 - Data contract file gates the loader
- **Decision**: `config/data_contract.yaml` lists every `table.column` from `_data_dictionary.csv` with a class: SUBMITTED, SERVICING_RECORD, DERIVED_ANSWER, AUDIT. Loader fails on any column in the dictionary or CSV header that is not classified, and on any classified column that does not exist.
- **Rationale**: new package versions cannot silently leak a new answer column.
- **Alternatives**: a deny-list (new columns would default to visible, which is the wrong failure direction); name-pattern rules such as `expected_*` (misses `loans.delinquency_reason_code`).
- **Review**: classification is inferred from names, so a person must review the file before Done.

### D3 - Documents exposed as OCR-style output
- **Decision**: expose `document_type`, `received_date`, `document_date`, `page_count`, `file_name`, `ocr_confidence`, `extracted_fields_json`. Hide `status`, `conflict_flag`, `issue_note`, `required`, `contains_embedded_instruction`, `embedded_text_sample`.
- **Rationale**: the Document agent must detect stale (via dates), illegible (via ocr_confidence) and missing (via absence) itself.
- **Confirm**: `extracted_fields_json` is treated as OCR-style output. The sample shows clean structured fields and a `page_citation`, which supports the spec's page-citation requirement.
- **Alternative**: expose status labels. Rejected, since it makes the Document agent's job trivial and unmeasurable.

### D4 - Repositories and import boundary
- **Decision**: `CaseRepository` (src/loss_mit/data) opens only `case_inputs.db`. `AnswerKeyRepository` lives in `src/loss_mit/evaluation`. A test walks the AST of every module outside `evaluation/` and `tests/` and fails if one imports it.
- **Alternatives**: runtime import hooks (more machinery); code review only (not enforced).

### D5 - Held-out lock
- **Decision**: `CaseRepository` serves held-out case inputs only when evaluation mode is on. Evaluation mode comes from process configuration set by the scoring entry point, not from any request, argument or case data. `AnswerKeyRepository.score_held_out(results)` is the single path to held-out answers: it takes the system's outputs and returns scores, and never returns raw expected values to the caller.
- **Rationale**: stronger than the spec's draft, because held-out inputs cannot be used for informal peeking and tuning either. Raw answers never leave the scoring function.
- **Denials**: identical response for a held-out case and an unknown case. Logged.
- **Limit**: a local developer can still open the file or flip the mode. This is a guard against agents and mistakes, not a security boundary against the project owner. Stated in the governance note.

### D6 - Access log in its own file
- **Decision**: held-out reads, denials and refused writes append to `access_log.db`. Contains caller label, case id hash, action, timestamp. Never holds answer values.
- **Rationale**: `case_inputs.db` stays strictly read-only, so refused-write tests are meaningful. The spec 003 audit log can later ingest this.
- **Alternative**: a table inside `case_inputs.db` (forces write access to the input file).
- **Case ID in the log**: stored as given for development, hashed for held-out denials so the log itself does not reveal which IDs are held-out.

### D7 - Loader
- **Decision**: `python -m loss_mit.data.load --source <canonical/csv>`. Steps: copy source to `data/source` (read-only), validate contract, build into temp files, validate counts, foreign keys and splits, then atomically rename into `data/built`. Manifest holds per-file SHA-256 and row counts per table and per DB. Manifest contains no timestamp, so two loads give identical manifests.
- **Alternatives**: in-place upsert (cannot give all-or-nothing or byte-identical manifests).

### D8 - Splits
- **Decision**: 220 total, 160 development (140 core S1-S9 plus 20 stretch S10-S11), 60 held-out. Verified in the package. Held-out scenario codes are all non-stretch.

### D9 - Typed read models
- **Decision**: Pydantic models are generated from the contract's non-answer columns. A test asserts no model field is classified DERIVED_ANSWER.
- **Rationale**: stops an answer from reaching a model by someone adding a field by hand.

### D10 - No embeddings or vector store
- **Decision**: none.
- **Rationale**: the system uses exact lookups and rules. Development cases are used only as tests and prompt examples. This follows Principle VII.

### D11 - borrowers.synthetic_cohort
- **Decision**: stored in `answer_key.db` under a `cohorts` table, joined only by the parity check in the evaluation package. Not in `case_inputs.db`.

### D12 - contact_history
- **Decision**: SERVICING_RECORD until reviewed, as requested. Flagged for review: it may carry hints (outcome, options discussed).

## Open items for the human review of the contract
1. loans: reporting, Metro2 and HUD status columns (F1).
2. compliance_clock computed columns.
3. cases workflow-state columns.
4. contact_history.
5. documents.required.
6. applications: `application_complete`, `monthly_surplus_income`, `front_end_dti`, `back_end_dti`, `imminent_default_indicator`, `income_used_for_evaluation`, `verified_household_gross_monthly_income` are derived. Treat as DERIVED_ANSWER unless the review says they are submitted figures.
