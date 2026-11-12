# Data Model: Case Workflow (spec 003)

All tables live in `data/built/workflow.db` unless noted. Spec 001's inputs database is read-only here. Field lists are the contract; types are indicative.

## Entities

### case_run
| Field | Notes |
|---|---|
| case_id (PK) | must exist in the store and be visible to the caller; one row per case (FR-004) |
| status | `RUNNING`, `AWAITING_DOCUMENTS`, `AWAITING_REVIEW`, `AWAITING_SECOND_REVIEW`, `FINAL`, `NEEDS_RERUN`, `FAILED` |
| step | last completed node |
| input_digest | hash of everything the draft was built from; changes on upload (stale-draft rule) |
| plan_choices_json | optional servicer inputs (forbearance months, reduction, escrow) |
| created_at, updated_at | |

`FINAL` can only be written by `finalize` and only if `guards.can_finalize` holds; a database check refuses `FINAL` when no accepted decision row exists for the run.

### uploaded_document
case_id, document_type, document_date, received_date, page_count, ocr_confidence, extracted_fields_json, embedded_text_sample, source (`STORE` or `UPLOAD`), uploaded_at. Unique by (case_id, document_type): an upload replaces the earlier row of the same type and the old row is kept in the audit log.

### extracted_fact
case_id, document_type, field, value, page_citation, legible (bool). Every fact used downstream references one of these.

### finding
id, case_id, kind (`MISSING`, `STALE`, `ILLEGIBLE`, `CONFLICT`, `INCOME_DISCREPANCY`, `UNCLASSIFIED_HARDSHIP`, `INSTRUCTION_FLAG`, `OVERDUE_DEADLINE`, `CHECKER_DISPUTE`, `SCOPE_FLAG`), severity, document_type (nullable), page_citation (nullable), detail, quoted_text (for instruction flags), requires_ack (bool), acknowledged_by, acknowledged_at.

### hardship_income_assessment
case_id, hardship_class, hardship_status, classification_basis (`CODED`, `MODEL`, `NONE`), support_citation, stated_income, documented_income, evaluation_income (nullable), income_basis, discrepancy (bool). Nothing here uses a protected attribute.

### draft_recommendation
case_id, version, status (`DRAFT`, `STALE`, `ACCEPTED`, `SUPERSEDED`), outcome (`RECOMMENDED`, `NO_RETENTION_OPTION`, `CANNOT_DECIDE`, `OUT_OF_SCOPE`), recommended_option, terms_json (every figure with rule_id, rule_set_version, inputs_used, unverified), rule_refs, citations, input_digest, requires_second_review (bool, derived from outcome), checker_report_id.

### draft_letter
case_id, draft_version, letter_type, body, figures_json (each figure points to a terms figure), status always `DRAFT`. No column or function marks a letter sent.

### deadline
case_id, name, source_rule_id, derived_from (date field), due_date, status (`UPCOMING`, `DUE_SOON`, `OVERDUE`, `CANNOT_COMPUTE`), blocks (list of action names).

### checker_report
id, case_id, draft_version, model, verdict (`AGREES`, `DISPUTES`), checks_json (name, result, detail), input_manifest_json (the exact keys passed in, stored so tests can prove no reasoning text was supplied).

### reviewer_decision
id, case_id, draft_version, stage (`FIRST`, `SECOND`), reviewer, decision (`ACCEPT`, `CHANGE_OPTION`, `REJECT`), chosen_option (nullable), reason, acknowledged_finding_ids, created_at. A unique key on (case_id, draft_version, stage) lets only one concurrent action win.

### audit_entry (`data/built/audit.db`)
seq (autoincrement), case_id, ts, kind (`NODE_START`, `NODE_END`, `TOOL_CALL`, `LLM_CALL`, `RULE_REF`, `CITATION`, `FLAG`, `REFUSAL`, `REVIEWER_ACTION`, `INTERRUPT`, `RESUME`, `STATE`), node, name, input_json, output_json, rule_refs, citations, prev_hash, entry_hash. Triggers abort UPDATE and DELETE; any attempt that reaches the application is itself appended as a `REFUSAL`.

### Checkpoints (`data/built/checkpoints.db`)
Owned by the LangGraph SQLite checkpointer, keyed by thread id = case id. Not read by anything else.

## Graph state (`graph/state.py`)

A typed pydantic `CaseState` holds ids and small structured results, never raw documents beyond the quoted fields:
`case_id`, `snapshot_ref`, `documents` (list of ids), `findings` (ids), `assessment` (id), `eligibility` (serialised spec 002 result), `terms` (id), `draft_version`, `deadlines`, `checker_report_id`, `review` (`stage`, `first_reviewer`), `status`.
Each node receives only its slice (see contracts/graph.md). Model reasoning text is never stored in state.

## State transitions

```
RUNNING ──docs missing──▶ AWAITING_DOCUMENTS ──upload or resume──▶ RUNNING
RUNNING ──draft + checker done──▶ AWAITING_REVIEW
AWAITING_REVIEW ──ACCEPT / CHANGE_OPTION, outcome not a denial──▶ FINAL
AWAITING_REVIEW ──decision that is a denial──▶ AWAITING_SECOND_REVIEW
AWAITING_SECOND_REVIEW ──different reviewer agrees──▶ FINAL
AWAITING_SECOND_REVIEW ──different reviewer disagrees──▶ AWAITING_REVIEW (both opinions kept)
AWAITING_REVIEW | AWAITING_SECOND_REVIEW ──upload or input change──▶ NEEDS_RERUN ──rerun──▶ RUNNING
any ──step failure──▶ FAILED (resume from last logged step)
```
Only one edge enters `FINAL` for each of two origin states, and both go through `finalize`.

## Validation rules

- `reviewer` is non-empty after trim and not in the reserved list; SECOND reviewer differs (case-insensitive) from FIRST.
- A decision needs every `requires_ack` finding id listed in `acknowledged_finding_ids`.
- A decision for a draft whose `status` is not `DRAFT` is refused.
- `terms_json` entries without `rule_id` and `rule_set_version` cannot be saved.
- A letter's figure must equal the referenced terms figure at save time.
