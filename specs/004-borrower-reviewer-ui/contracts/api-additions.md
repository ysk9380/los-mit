# Contract: API additions for the UI (spec 004)

These extend `specs/003-case-workflow/contracts/api.md`. Same error body: `{ "error": { "code", "message", "detail" } }`. All borrower endpoints answer an unknown loan number, a held-out loan number, a wrong case reference and a mismatched loan number with the **same** `404 CASE_NOT_FOUND` body. No sign-in: the loan number plus the case reference is the (unauthenticated) key, and the screens say so.

## Reviewer

### GET /cases
Response `200`: `{ "cases": [ CaseListEntry ] }` (data-model.md). Optional `?status=AWAITING_REVIEW` filter. Ordered with cases waiting on a person first, oldest first.

### GET /cases/{id} (extended)
Adds `borrower_statement` and `statement_vs_record[]`. Nothing else changes.

The workbench also uses, unchanged: `POST /cases/{id}/decision`, `POST /cases/{id}/rerun`.

## Borrower

### POST /borrower/lookup
Request `{ "loan_number": "3153581317" }`. Response `200` Lookup response (data-model.md). Errors: `404 CASE_NOT_FOUND`, `422 INVALID_REQUEST` (not digits).

### POST /borrower/cases
Request
```json
{ "loan_number": "3153581317",
  "statement": { "hardship_reason": "REDUCED_INCOME", "hardship_start_date": "2026-05-01",
                 "monthly_income": 9257.76, "monthly_expenses": 3369.03, "keep_home": true },
  "attach": ["FORM_710_UBAF", "HARDSHIP_LETTER", "PAYSTUB_1"] }
```
Behaviour: finds the case by loan number, opens it with `seed_from_store = false`, stores the statement, attaches a prepared synthetic document for each type in `attach` (types the case does not require are ignored with a note in the response), runs the workflow, returns the Borrower view. Response `201`. Errors: `404 CASE_NOT_FOUND`, `409 RUN_EXISTS` (detail has `case_ref`), `422 INVALID_REQUEST` (field errors in `detail.errors`, for example a future start date or a negative amount).

### GET /borrower/cases/{case_ref}?loan_number=...
Response `200` Borrower view. Error `404 CASE_NOT_FOUND`.

### POST /borrower/cases/{case_ref}/documents
Request `{ "loan_number": "...", "document_type": "BANK_STATEMENT_M2" }`. Attaches the prepared document, resumes the run, returns the Borrower view. Errors: `404 CASE_NOT_FOUND`, `409 WRONG_STATE` (case not awaiting documents; the page says the case is closed to changes), `422 INVALID_REQUEST` (a type the case does not need).

## Borrower view allow-list
`case_ref`, `status`, `headline`, `message`, `requests[]`, `can_upload`, `uploadable[]`, `received[]`. A test fails if any borrower response has another key, at any depth, and asserts no response contains a rule ID, a figure, a flag, a checker verdict or a letter.

## Changes to the case workflow (spec 003)
- `CaseWorkflowService.submit(case_id, plan_choices, seed_from_store=True)`; the logged `submit` input records the flag; replay passes it back; the intake node copies stored documents only when the run says so.
- New table `borrower_statement`; new column `case_run.seed_from_store`. Existing `workflow.db` files from earlier runs must be deleted (they are development state).
- Tests: a run with `seed_from_store = false` and no attachments pauses at AWAITING_DOCUMENTS listing every required type; with all attached it matches the seeded run's draft for a clean case; replay of a borrower-opened case matches.

## Schema export and client generation
`python scripts/export_openapi.py` writes `web/openapi.json`. `npm run gen:api` (in `web/`) writes the typed client; `npm run check:api` regenerates to a temporary folder and exits non-zero on any difference. The test run includes the check.
