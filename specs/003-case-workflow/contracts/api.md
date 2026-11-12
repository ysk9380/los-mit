# Contract: HTTP API (spec 003)

JSON over HTTP, FastAPI. No sign-in; the reviewer name is part of the body and is recorded as unauthenticated. **Request shapes below are defined by this plan, because the package has no sample JSON files (research R8). Please confirm or supply the samples.**

Errors: `{ "error": { "code": "<CODE>", "message": "...", "detail": {...} } }`. Unknown case and held-out case without evaluation mode give the same `404 CASE_NOT_FOUND`.

## POST /cases
Request
```json
{ "case_id": "LM-2026-00001",
  "plan_choices": { "forbearance_months": 6, "forbearance_payment_reduction": 0.5, "post_workout_escrow": 412.10 } }
```
`plan_choices` optional. Response `201`: `{ "case_id", "status", "thread_id" }`; the run starts and returns once it pauses or finishes the synchronous part. Errors: `404 CASE_NOT_FOUND`, `409 RUN_EXISTS`.

## POST /cases/{id}/documents
Request (one document; call repeatedly)
```json
{ "document_type": "PAYSTUB_1", "document_date": "2026-09-15", "received_date": "2026-10-07",
  "page_count": 1, "ocr_confidence": 0.93,
  "extracted_fields": { "employer": "...", "gross_pay_period": 2886.08, "page_citation": "p1" },
  "embedded_text_sample": null }
```
Matches the data dictionary's `documents` columns that are SUBMITTED. Response `200`: `{ "document_type", "replaced": bool, "case_status" }`. If the run was awaiting documents it resumes; if a draft exists it becomes `STALE` and the case `NEEDS_RERUN`. Errors: `404`, `422 INVALID_DOCUMENT`.

## POST /cases/{id}/resume
`{ "actor": "intake-clerk-1", "proceed_incomplete": true }`. Continues a run that is `AWAITING_DOCUMENTS` without more uploads. Records the actor. Does not decide anything.

## POST /cases/{id}/rerun
Starts a new run after `NEEDS_RERUN`. Previous draft becomes `SUPERSEDED`.

## GET /cases/{id}
Response `200`
```json
{ "case_id": "...", "status": "AWAITING_REVIEW", "step": "checker",
  "draft": { "version": 1, "status": "DRAFT", "outcome": "RECOMMENDED", "recommended_option": "...",
             "terms": [ { "name": "post_workout_pi", "value": "1234.56",
                          "rule_id": "FNMA-...", "rule_set_version": "2026.01", "unverified": true } ],
             "citations": [ { "fact": "evaluation_income", "document_type": "PAYSTUB_1", "page": "p1" } ],
             "requires_second_review": false },
  "findings": [ ... ], "deadlines": [ ... ], "letters": [ { "letter_type": "...", "status": "DRAFT" } ],
  "checker": { "verdict": "AGREES", "checks": [ ... ] },
  "reviews": [ ... ] }
```
Query `?include=log` adds the audit entries; `GET /cases/{id}/log` returns them alone, and `GET /cases/{id}/replay` runs a replay from the log and returns `{ "matches": bool, "differences": [...] }` or `409 LOG_INTEGRITY` with the broken `seq`.

## POST /cases/{id}/decision
Request
```json
{ "reviewer": "Reviewer A", "stage": "FIRST", "decision": "ACCEPT",
  "chosen_option": null, "reason": "Figures match the record.",
  "acknowledged_finding_ids": ["F-1", "F-3"] }
```
`decision` is `ACCEPT`, `CHANGE_OPTION` (needs `chosen_option`, which must be one the engine found eligible) or `REJECT`. Response `200`: `{ "status": "FINAL" | "AWAITING_SECOND_REVIEW" | "AWAITING_REVIEW" }`.
Refusals, all logged: `422 REVIEWER_REQUIRED`, `422 REVIEWER_RESERVED`, `409 WRONG_STATE`, `409 DRAFT_STALE`, `409 STATE_CHANGED` (another action won), `422 FLAGS_NOT_ACKNOWLEDGED`, `403 SAME_REVIEWER`, `422 OPTION_NOT_ELIGIBLE`.

## Guarantees (each has a test)
1. No request sequence reaches `FINAL` without a stored FIRST decision, and a denial outcome without a stored SECOND decision by a different name.
2. Nothing in the API sends a letter.
3. Every refusal appends an audit entry.

## Differences found when the contract was checked against the running app (T070)

Compared with `contracts/openapi.json`, generated from the app on 2026-11-06:
- **Added endpoint** `POST /cases/{id}/actions` with `{ "action": "CONTINUE_FORECLOSURE", "actor": "clerk-1" }`. It only asks the compliance clock whether an action may proceed and logs the answer; it performs nothing. `409 ACTION_BLOCKED` carries `detail.blocked_by[{deadline, rule, due_date}]`; `422 REVIEWER_REQUIRED` / `REVIEWER_RESERVED` apply to the actor name.
- **Added error codes**: `REASON_REQUIRED` (422), `INVALID_DECISION` (422), `INVALID_REQUEST` (422, unknown field or malformed body), `ACTION_BLOCKED` (409), `FINAL_REFUSED` (409, the database refused FINAL).
- **`GET /cases/{id}` also returns** `run_no`, `round`, `final_outcome`, `thread_id`, and `assessment` (hardship class and status, evaluation income and the per-source income lines with page citations).
- **`GET /cases/{id}/log`** returns `{ "case_id", "entries": [...] }`; `GET /cases/{id}/replay` returns `{ "matches", "differences" }` or `409 LOG_INTEGRITY` with `detail.seq`.
- **Unknown id and held-out id** give a byte-identical `404 CASE_NOT_FOUND` on every endpoint (tested on all nine).
- **Statuses** that can appear in `deadlines[].status`: `UPCOMING`, `DUE_SOON`, `OVERDUE`, `MET`, `CANNOT_COMPUTE`, `NOT_PROTECTED`.
- **Request shapes are still this plan's own** (no sample JSON files exist in the package): task T075 asks you to confirm them.
