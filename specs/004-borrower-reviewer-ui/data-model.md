# Data Model: Borrower Portal and Reviewer Workbench (spec 004)

The UI holds no data of its own beyond what it displays. These are the shapes that cross the API and the two small server-side additions.

## Server-side additions (workflow.db)

- **`borrower_statement`**: `case_id` (primary key), `statement_json`, `submitted_at`. One row per case, written when the borrower submits. Never read by any rule.
- **`case_run.seed_from_store`**: integer, default 1. 0 for borrower submissions. Read by the intake node; carried in the logged submit input so a replay applies it.

## Borrower statement (request body)
`hardship_reason` (a code from the list the lookup returns), `hardship_start_date` (date, not after the system's as-of date), `monthly_income` (number, at least 0), `monthly_expenses` (number, at least 0), `keep_home` (boolean). All required.

## Borrower view (response; the allow-list)
`case_ref`, `status` (one of RECEIVED, NEEDS_MORE, UNDER_REVIEW, DECISION_MADE, NEEDS_ATTENTION), `headline`, `message`, `requests[]` (`document_type`, `label`, `reason` of MISSING, STALE or UNREADABLE, `text`), `can_upload`, `uploadable[]` (`document_type`, `label`, `sample_file_name`), `received[]` (`document_type`, `label`). **Nothing else.** A test asserts the key set of every borrower response equals this list.

| Run status | Borrower status | `can_upload` |
|---|---|---|
| RUNNING | RECEIVED | no |
| AWAITING_DOCUMENTS | NEEDS_MORE | yes, for each requested type |
| AWAITING_REVIEW, AWAITING_SECOND_REVIEW, NEEDS_RERUN | UNDER_REVIEW | no |
| FINAL | DECISION_MADE | no |
| FAILED | NEEDS_ATTENTION | no |

Request reasons come from the run's findings of kind MISSING, STALE and ILLEGIBLE only; no other finding is exposed.

## Lookup response
`required_documents[]` (`document_type`, `label`, `sample_file_name`), `hardship_reasons[]` (`code`, `label`), `as_of_date`, `existing_case_ref` (set when a run exists). Unknown and held-out loan numbers give an identical 404.

## Case list entry (reviewer)
`case_id`, `status`, `step`, `outcome` (the draft's outcome or null), `recommended_option`, `final_outcome`, `created_at`, `updated_at`, `waits_on_person`, `stage_needed` (FIRST, SECOND or null), `open_flags` (count of unacknowledged flags), `checker_verdict`. Ordered: waiting on a person first (oldest first), then the rest by last update.

## Case detail additions (reviewer)
`GET /cases/{id}` gains `borrower_statement` (the typed values, or null) and `statement_vs_record[]` (`field`, `label`, `stated`, `on_record`, `matches`) for hardship reason, start date, income, expenses and intent.

## UI state (not persisted)
- Reviewer name: component state, remembered for the session only (`sessionStorage`, guarded).
- Borrower case reference and loan number: remembered for the session only (guarded) so a refresh keeps the status page.
- Polling timers: cleared when the case is final or the page unmounts.

## Reviewer decision flow shown by the UI
```
AWAITING_REVIEW ── approve / edit ──▶ FINAL            (not a denial)
AWAITING_REVIEW ── approve a no-option draft, or reject ──▶ AWAITING_SECOND_REVIEW
AWAITING_SECOND_REVIEW ── different person agrees ──▶ FINAL
AWAITING_SECOND_REVIEW ── different person disagrees ──▶ AWAITING_REVIEW (both opinions kept)
NEEDS_RERUN ── re-run ──▶ AWAITING_REVIEW | AWAITING_DOCUMENTS
```
The UI reads the stage the API reports; it never infers who must review.

## Validation rules in the UI (mirrored by the server)
- Loan number: required, digits.
- Start date: required, not after `as_of_date`.
- Amounts: required, numeric, not negative.
- Reviewer: name required (not blank, not a reserved system name), reason required, every open flag acknowledged, edit needs an option chosen from `draft.detail.eligible_options`.
- The server's refusal text is shown as is when it differs from the page's own check.
