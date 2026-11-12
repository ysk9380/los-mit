---

description: "Task list for Borrower Portal and Reviewer Workbench"
---

# Tasks: Borrower Portal and Reviewer Workbench

**Input**: `specs/004-borrower-reviewer-ui/` (plan.md, spec.md, research.md, data-model.md, contracts/api-additions.md, contracts/ui-routes.md, quickstart.md)

**Prerequisites**: specs 001 to 003 built and passing (`pytest tests -q` gives 583 passed with Ollama up); `data/built/*.db` present; Node 24 and npm 11 present.

**Tests**: Included and written first (pytest for the backend additions, Vitest for components against a mocked API, Playwright for the demo path against the real API). The plan input allows quick UI building with Playwright as the check, so UI tests stay few and focused on the spec's success criteria.

**Format**: `- [ ] T### [P?] [US?] Description with file path`. [P] = different files, no dependency on an unfinished task.

**Hard rules for every task**: the UI calls only `/api/*` through the generated client (`web/src/api`); nothing under `web/src` uses `fetch`, `XMLHttpRequest`, `dangerouslySetInnerHTML`, `innerHTML` or `eval` outside what the boundary test allows; the UI computes no figure; document text is always rendered as text; the borrower endpoints return only the allow-listed fields; unknown and held-out loan numbers give identical `404` bodies; no answer-class field and no held-out case is read; no letter-sending control exists; never claim a run that was not executed.

**Story order note**: US1 to US5 are P1, US6 is P2. Backend additions are placed in the story that needs them, each with its pytest first; the generated client is regenerated after each backend change (task T014 gives the command). Mocks (MSW) let screens be built before the real endpoint is wired.

## Phase 1: Setup

- [X] T001 Create `web/` with `package.json`, `tsconfig.json`, `vite.config.ts` (dev proxy: `/api` to `http://127.0.0.1:8000` with the `/api` prefix stripped), `index.html`, `src/main.tsx`, `src/app.tsx`, `src/styles.css`; add `web/node_modules/`, `web/dist/`, `web/playwright-report/`, `web/test-results/` to `.gitignore`
- [X] T002 Install dependencies listed in plan.md Technical Context (react, react-dom, react-router-dom, vite, `@vitejs/plugin-react`, openapi-typescript, openapi-fetch, vitest, jsdom, `@testing-library/react`, `@testing-library/user-event`, msw, `@playwright/test`, typescript); run `npm run build` and one trivial Vitest test; if a newest major does not work with the others, step that package down one major; pin exact versions in `web/package.json` and write the versions that actually installed into `specs/004-borrower-reviewer-ui/research.md` (replace "not installed")
- [X] T003 [P] Add npm scripts in `web/package.json`: `dev`, `dev:mock` (mode that starts MSW in the browser instead of the proxy), `build`, `test`, `gen:api`, `check:api`, `e2e`
- [X] T004 [P] Add `web/vitest.config.ts` (jsdom) and `web/tests/setup.ts` (Testing Library matchers, MSW node server start, reset, close)
- [X] T005 [P] Write base styles in `web/src/styles.css`: CSS variables for colour with a dark-mode override, readable contrast, visible focus rings, single column under 640 px with no horizontal scroll, `.banner` style for the synthetic-data notice, status badge classes that always carry text
- [X] T006 **Needs your go-ahead (network, development only)**: run `npx playwright install chromium` in `web/`; record that it ran in `specs/004-borrower-reviewer-ui/test-run.md`

**Checkpoint**: `npm run build` and `npm test` run on an empty app.

## Phase 2: Foundational (blocks every story)

- [X] T007 [P] Write `tests/integration/test_seed_from_store.py` first: a run opened with `seed_from_store=False` and no attachments pauses at AWAITING_DOCUMENTS listing every required type as missing; with every required document attached from `prepared_document` the draft equals the seeded run's draft for a clean development case; the logged `submit` input records the flag; replay of such a run matches (`loss_mit.audit.replay.replay`); an existing seeded run is unchanged
- [X] T008 Implement `seed_from_store` in the workflow: add column `seed_from_store integer not null default 1` to `case_run` in `src/loss_mit/workflow/store.py` (and a `create_run` parameter), a `seed_from_store` parameter on `CaseWorkflowService.submit` in `src/loss_mit/graph/service.py` that is written into the logged `submit` INPUT, `src/loss_mit/audit/replay.py` passing it back, and `src/loss_mit/graph/nodes/intake.py` copying stored documents only when the run says so
- [X] T009 [P] Write `tests/unit/test_prepared_documents.py` first: a stored document of the type that is received, has OCR at or above `ocr_min_confidence` and is not older than `stale_days` at the application date is used as is; a stale, low-OCR or absent one gives a generated replacement with `received_date` equal to the application received date, `document_date` 7 days earlier, OCR 0.95 and a `page_citation` of `p1`; an income source line gives the figure to its paystub (`monthly_gross_calc`) or profit-and-loss (`net_monthly_income`) document; `PAYSTUB_2` and `BANK_STATEMENT_M2` copy the first; any other type has no extracted fields; output is deterministic; no answer-class field is read
- [X] T010 Implement `prepared_document(snapshot, document_type)` and `sample_file_name` in new `src/loss_mit/graph/prepared_documents.py` using `config/workflow.yaml` limits (no numbers in code) and `snapshot['income']`/`snapshot['documents']`
- [X] T011 [P] Write `tests/integration/test_loan_lookup.py` first: `find_case_by_loan_number` returns the case id for a development loan number; an unknown loan number and a held-out loan number both raise the same `CaseNotFound`; a non-digit input is rejected before any query
- [X] T012 Implement `find_case_by_loan_number(loan_number, repo=None)` in `src/loss_mit/data/reads.py` using `CaseRepository.execute` on `loans` (a visible column) then `require_case` so held-out behaves as unknown
- [X] T013 [P] Write `tests/unit/test_openapi_export.py` first: `scripts/export_openapi.py` output equals `create_app(...).openapi()`; then implement `scripts/export_openapi.py` writing `web/openapi.json` (sorted keys, indented)
- [X] T014 Wire client generation: `web/package.json` script `gen:api` runs `openapi-typescript openapi.json -o src/api/schema.d.ts`; add `web/src/api/client.ts` creating the one typed client (`createClient<paths>({ baseUrl: "/api" })`, the only place `fetch` is used) and `web/src/api/errors.ts` turning the API's `{error:{code,message,detail}}` body into a typed error; add `web/scripts/check-api.mjs` and script `check:api` that regenerates into a temporary folder and exits non-zero on any difference from the committed `src/api/schema.d.ts` and `openapi.json`; document the full regenerate command (`python scripts/export_openapi.py && npm run gen:api`) at the top of `web/src/api/client.ts`
- [X] T015 [P] Write `web/tests/boundary.test.ts` first (fails until files exist, then must pass for good): scans `web/src` and asserts (1) `fetch(`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon` appear only under `web/src/api`; (2) no `dangerouslySetInnerHTML`, `innerHTML`, `eval(` anywhere; (3) no import of `node:*`, `fs`, `sqlite*` or a path outside `web/`; (4) files under `web/src/borrower` never contain the strings `"/cases"` or `'/cases'` (borrower pages use only `/borrower/*`)
- [X] T016 [P] Create the mock layer `web/src/mocks/{handlers.ts,fixtures.ts,browser.ts,server.ts}`: handlers typed from `schema.d.ts`, with in-memory state, one fixture factory per scenario named in ui-routes.md; start empty and add each endpoint in its story phase; `browser.ts` starts MSW only in `dev:mock` mode
- [X] T017 Build the app shell in `web/src/app.tsx`: routes exactly as in contracts/ui-routes.md, a `Layout` with the "synthetic data, no real login, names are not authenticated" banner on every page, a Landing page at `/` with two links; `web/tests/app.test.tsx` checks every route renders and the banner is on each

**Checkpoint**: `pytest tests -q` still gives 583 passed plus the new tests; `npm test` and `npm run check:api` pass.

## Phase 3: User Story 1 - A borrower submits a clean case and sees where it stands (P1)

**Goal**: lookup by loan number, an intake form with one attach control per required document, submit, a status page that shows only borrower-safe information.

**Independent Test**: `web/tests/IntakeForm.test.tsx`, `web/tests/CaseStatus.test.tsx` and `tests/integration/test_borrower_api.py` pass; mock mode walks the whole flow.

### Tests first

- [X] T018 [P] [US1] Write `tests/integration/test_borrower_api.py` first (lookup, create, view): `POST /borrower/lookup` returns `required_documents` (from `required_documents` over the case snapshot), `hardship_reasons` (the codes in `config/hardship_codes.yaml` with labels), `as_of_date`, `existing_case_ref`; unknown and held-out loan numbers give byte-identical `404 CASE_NOT_FOUND` on lookup, create, view and attach; `POST /borrower/cases` with every required type attached returns `201` and status `UNDER_REVIEW` for a clean development case; the typed statement is stored in `borrower_statement`; every borrower response has exactly the keys `case_ref,status,headline,message,requests,can_upload,uploadable,received` at every depth and its JSON contains no rule ID, no figure name, no flag text, no checker verdict and no letter; `422 INVALID_REQUEST` with field errors for a non-digit loan number, a start date after `as_of_date`, a negative income or expenses, an empty reason, a missing `keep_home`; `409 RUN_EXISTS` with `detail.case_ref` on a second submission; types the case does not require are ignored with a note; viewing with a wrong loan number gives the same 404
- [X] T019 [P] [US1] Write `web/tests/IntakeForm.test.tsx` first (MSW): every field has a visible label; submitting with an empty or invalid field shows a message beside that field, moves focus to the first one, and keeps the other values; a start date after `as_of_date` and a negative amount are refused with "Start date" and "Income" wording; one attach row per required type showing "Not attached" or the sample file name after Attach; a valid submit calls the client once with the typed values and attached types and then shows the case reference and status; an unknown loan number shows the single "we could not find that loan" message
- [X] T020 [P] [US1] Write `web/tests/CaseStatus.test.tsx` first (MSW): shows the status badge text and plain message; shows nothing else from the case; a Refresh button refetches; polling every 5 s (fake timers) stops once the status is "Decision made"; returning with reference and loan number shows the same status; a wrong loan number shows the same "could not find" message

### Implementation

- [X] T021 [US1] Add `src/loss_mit/api/borrower.py` with the router, pydantic models (`extra="forbid"`), the statement validators exactly as data-model.md says ("`hardship_start_date` (date, not after the system's as-of date), `monthly_income` (number, at least 0), `monthly_expenses` (number, at least 0), `keep_home` (boolean). All required."), the `BorrowerView` allow-list, the status table (RUNNING to RECEIVED; AWAITING_DOCUMENTS to NEEDS_MORE; AWAITING_REVIEW, AWAITING_SECOND_REVIEW, NEEDS_RERUN to UNDER_REVIEW; FINAL to DECISION_MADE; FAILED to NEEDS_ATTENTION) with fixed headline and message text, and `POST /borrower/lookup`, `POST /borrower/cases`, `GET /borrower/cases/{case_ref}`; `create` finds the case with `find_case_by_loan_number`, calls `service.submit(case_id, {}, seed_from_store=False)` after staging the prepared documents named in `attach`, and stores the statement; include the router in `src/loss_mit/api/app.py`
- [X] T022 [US1] Add the `borrower_statement` table (`case_id` primary key, `statement_json`, `submitted_at`) and `put_statement`/`get_statement` methods to `src/loss_mit/workflow/store.py`; log the submission as an INPUT entry named `borrower_submit` (statement and attached types) so the audit log shows it
- [X] T023 [US1] Regenerate the client (`python scripts/export_openapi.py && cd web && npm run gen:api`) and add MSW handlers for `/borrower/lookup`, `/borrower/cases`, `/borrower/cases/{ref}` with fixtures `clean` and `unknown` in `web/src/mocks/handlers.ts`
- [X] T024 [P] [US1] Build `web/src/borrower/BorrowerHome.tsx`: loan number field; calls lookup; goes to `/borrower/apply` carrying the lookup result in router state, or to the existing case when `existing_case_ref` is set; a second block to return to a case with reference and loan number
- [X] T025 [US1] Build `web/src/borrower/IntakeForm.tsx` and `web/src/borrower/DocumentUploads.tsx` per contracts/ui-routes.md (labelled fields, reason list from the lookup, per-field messages, values kept on error, one attach row per required type with an "Attach sample document" button and the sample file name, Submit always enabled, focus to the first error)
- [X] T026 [US1] Build `web/src/borrower/CaseStatus.tsx`: status badge with text, headline and message from the API, Refresh button, 5 s polling cleared on unmount and when the status is DECISION_MADE or NEEDS_ATTENTION, reference and loan number remembered for the session in `sessionStorage` inside try/catch; requests and extra upload are added in US2
- [X] T027 [US1] Run `pytest tests/integration/test_borrower_api.py`, `npm test`, `npm run check:api`; walk the clean flow in `npm run dev:mock`; record counts in `specs/004-borrower-reviewer-ui/test-run.md` (create it now, update each phase)

**Checkpoint**: a borrower can submit a clean case and see "Under review" in mock mode and through pytest against the real router.

## Phase 4: User Story 2 - A borrower with a missing document is asked for it and can add it (P1)

**Goal**: leaving a row unattached makes the case "We need more from you" naming the item; attaching it resumes the case.

**Independent Test**: `tests/integration/test_borrower_api.py` (attach tests) and `web/tests/MissingItems.test.tsx` pass.

### Tests first

- [X] T028 [P] [US2] Extend `tests/integration/test_borrower_api.py` first: submitting without `BANK_STATEMENT_M2` gives `NEEDS_MORE` with a request whose `document_type` is `BANK_STATEMENT_M2`, a `label`, `reason` of `MISSING` and plain `text`; `POST /borrower/cases/{ref}/documents` with that type returns `UNDER_REVIEW` and no request; with two items outstanding, attaching one removes only that request and the case stays `NEEDS_MORE`; attaching when the case is not awaiting documents gives `409 WRONG_STATE`; a type the case does not need gives `422 INVALID_REQUEST`; a unit test of the reason mapping: findings of kind MISSING, STALE and ILLEGIBLE become reasons MISSING, STALE and UNREADABLE with their plain-language texts, and no other finding kind appears
- [X] T029 [P] [US2] Write `web/tests/MissingItems.test.tsx` first (MSW, stateful): status "We need more from you" lists each requested item in plain words with an Attach button; clicking Attach for one item removes only that request and, when none remain, shows "Under review"; stale and unreadable wording shown for those reasons; a case that is no longer awaiting documents shows "closed to changes" and no Attach buttons

### Implementation

- [X] T030 [US2] Add `POST /borrower/cases/{case_ref}/documents` to `src/loss_mit/api/borrower.py`: checks the loan number, builds `prepared_document`, calls `service.upload`, returns the Borrower view; the `requests` list is built from the run's findings of kind MISSING, STALE and ILLEGIBLE only, with the fixed texts ("We have not received your {label}.", "Your {label} is too old. Please send a newer one.", "We could not read your {label}. Please send a clearer copy.")
- [X] T031 [US2] Regenerate the client; extend the MSW handlers with a stateful borrower case (documents attached, requests recomputed) and a fixture `needs_more`
- [X] T032 [US2] Extend `web/src/borrower/CaseStatus.tsx` with the request list, per-request Attach button calling the attach endpoint, request removal on success, the "closed to changes" message, error display for refusals
- [X] T033 [US2] Run `pytest tests/integration/test_borrower_api.py`, `npm test`; walk the missing-document flow in `npm run dev:mock`; record counts in `test-run.md`

**Checkpoint**: the missing-document flow works in mock mode and against the real router in pytest.

## Phase 5: User Story 3 - A reviewer opens a case and sees what the system recommends and why (P1)

**Goal**: a case list and a case detail with flags first, recommendation, rule IDs with versions, citations, checker, deadlines, draft letters and the borrower's statement beside the record.

**Independent Test**: `tests/integration/test_case_list.py`, `web/tests/CaseList.test.tsx`, `web/tests/CaseDetail.test.tsx` pass.

### Tests first

- [X] T034 [P] [US3] Write `tests/integration/test_case_list.py` first: `GET /cases` returns `CaseListEntry` fields from data-model.md; entries waiting on a person come first, oldest first, then the rest by last update; `?status=AWAITING_REVIEW` filters; `stage_needed` is `SECOND` for a denial after its first review; `open_flags` counts unacknowledged flags and drops after acknowledgement; an empty system returns an empty list; `GET /cases/{id}` now has `borrower_statement` (null for a case not opened through the portal) and `statement_vs_record[]` with `field`, `label`, `stated`, `on_record`, `matches` for hardship reason, start date, income, expenses and intent
- [X] T035 [P] [US3] Write `web/tests/CaseList.test.tsx` first: renders reference, status, outcome, age and a "waits on you" marker in the order the API gives; shows the open-flag count; Refresh refetches; empty list message
- [X] T036 [P] [US3] Write `web/tests/CaseDetail.test.tsx` first (MSW fixtures `recommended`, `injection_flag`, `checker_dispute`, `cannot_decide`, `out_of_scope`): flags render before the recommendation; the instruction flag shows document, page and the quoted text and says "treated as data, ignored"; each figure shows its rule ID, rule-set version and an "unverified" marker with the "illustrative rule values" note; citations show document and page; checker verdict and each check; deadlines with source rule and status; each letter is headed "DRAFT, not sent" and no element or role named send exists; the statement is shown beside the record; a cannot-decide and an out-of-scope case show the reason and no recommendation; **a flag whose quoted text is `<img src=x onerror=alert(1)><script>x</script>` appears as literal text and creates no `img` or `script` element**

### Implementation

- [X] T037 [US3] Add `list_runs()` to `src/loss_mit/workflow/store.py`, `src/loss_mit/api/reviewer.py` with `GET /cases` and the entry builder (outcome, recommended option, waits_on_person, stage_needed, open_flags, checker_verdict, created_at, updated_at), and the ordering; include the router in `app.py`; extend `CaseWorkflowService.get` with `borrower_statement` and `statement_vs_record` (comparison function in `src/loss_mit/graph/statement.py`: exact match for reason code and date, to the cent for money, boolean for intent against `borrower_intent == "RETAIN"`)
- [X] T038 [US3] Regenerate the client; add MSW handlers for `GET /cases` and `GET /cases/{id}` with the fixtures named in T036
- [X] T039 [US3] Build `web/src/reviewer/CaseList.tsx` (5 s polling and Refresh, rows link to the detail, reviewer name field kept for the session in `sessionStorage` inside try/catch)
- [X] T040 [US3] Build `web/src/reviewer/CaseDetail.tsx` and its parts `Flags.tsx`, `Recommendation.tsx`, `Citations.tsx`, `CheckerReport.tsx`, `Deadlines.tsx`, `Letters.tsx`, `StatementVsRecord.tsx`, `History.tsx` per contracts/ui-routes.md (flags first; every dynamic string rendered as React text; no send control)
- [X] T041 [US3] Run `pytest tests/integration/test_case_list.py`, `npm test`, `npm run check:api`; record counts in `test-run.md`

**Checkpoint**: a reviewer can list and open cases in mock mode and see every item the spec names.

## Phase 6: User Story 4 - A reviewer approves, edits or rejects, under their own name (P1)

**Goal**: the decision panel with name, reason, flag acknowledgement and the three choices, showing the API's refusals unchanged.

**Independent Test**: `web/tests/DecisionPanel.test.tsx` and `tests/integration/test_reviewer_paths.py` pass.

### Tests first

- [X] T042 [P] [US4] Write `tests/integration/test_reviewer_paths.py` first (API level, mirrors the demo): on three separate development cases a named reviewer approves one, changes the option on one (a case with at least two eligible options, found by running the workflow), and rejects one (which then waits for a second reviewer); each result carries the reviewer's name, time and reason in `reviews`; the same calls with a blank name, a reserved name or an unacknowledged flag are refused with the documented codes and change nothing
- [X] T043 [P] [US4] Write `web/tests/DecisionPanel.test.tsx` first (MSW): Approve, Edit and Reject each require a name and a reason and a tick for every open flag, with a message naming what is missing; Edit offers only `draft.detail.eligible_options` and needs one chosen; a refusal from the API (reviewer name reserved, flags not acknowledged, draft out of date) is shown with the API's message and the page state is unchanged; when the draft is stale the panel offers Re-run and no decision buttons; a case with no recommendation offers no Approve; a final case shows no controls; the panel says reviewer names are not authenticated; the success view shows name, time, reason and outcome; a second click while a request is in flight does not send twice

### Implementation

- [X] T044 [US4] Build `web/src/reviewer/DecisionPanel.tsx`: name, reason, one checkbox per open flag (ids from `findings` with `requires_ack` and no acknowledgement), three actions, error display of the API message, Re-run action calling `POST /cases/{id}/rerun`, in-flight guard, focus moved to the result; the stage comes from the API's `status` (AWAITING_REVIEW is FIRST, AWAITING_SECOND_REVIEW is SECOND), never inferred
- [X] T045 [US4] Mount the panel in `CaseDetail.tsx`; add stateful MSW handlers for `POST /cases/{id}/decision` and `/rerun` that return the same error codes and messages as the real API (REVIEWER_REQUIRED, REVIEWER_RESERVED, FLAGS_NOT_ACKNOWLEDGED, DRAFT_STALE, WRONG_STATE, OPTION_NOT_ELIGIBLE, REASON_REQUIRED)
- [X] T046 [US4] Run `pytest tests/integration/test_reviewer_paths.py`, `npm test`; record counts in `test-run.md`

**Checkpoint**: approve, edit and reject work in mock mode and at the API level on three separate cases.

## Phase 7: User Story 5 - A denial cannot be completed without a second reviewer (P1)

**Goal**: the second-review step, visible and unbypassable in the UI.

**Independent Test**: `web/tests/SecondReview.test.tsx` passes; the real denial path is in Phase 9.

- [X] T047 [P] [US5] Write `web/tests/SecondReview.test.tsx` first (MSW stateful): accepting a no-option draft or rejecting a recommendation shows "Awaiting second review" and no final outcome; the panel in second mode shows the first reviewer's name, decision and reason and offers Agree and Disagree; the same name in another capitalisation or with spaces is refused with the API's message and the case stays awaiting second review; a different name agreeing shows the case final as a denial with both names and reasons; disagreeing returns the case to first review with both opinions listed; no control completes a denial with one reviewer
- [X] T048 [US5] Extend `web/src/reviewer/DecisionPanel.tsx` with second-review mode (first reviewer's name, decision, reason from `reviews`; Agree and Disagree mapped to ACCEPT and REJECT at stage SECOND; reason required) and `History.tsx` to list every review with stage, name, time and reason; extend the MSW decision handler to follow the same stage rules as the API (different name required, disagreement returns to first review)
- [X] T049 [US5] Run `npm test`; record counts in `test-run.md`

**Checkpoint**: the second-reviewer behaviour is covered at component level; Phase 9 proves it against the real API.

## Phase 8: User Story 6 - The interface is a client of the system, never a back door (P2)

**Goal**: the boundary holds and failure is visible.

- [X] T050 [P] [US6] Write `web/tests/failure.test.tsx` first (MSW returning a network error and a 500): IntakeForm shows a clear message and keeps everything entered; CaseStatus and CaseList show a message and keep the last good data; no internal trace or stack is shown
- [X] T051 [P] [US6] Write `web/tests/heldout.test.tsx` first: the borrower lookup and the reviewer detail route both render the same message for an unknown reference and for one the API answers with the identical 404 (the real-API proof is in Phase 9)
- [X] T052 [US6] Make T050 and T051 pass in the components (error boundary component `web/src/ErrorNotice.tsx`; no swallowed errors); run `web/tests/boundary.test.ts` and `npm run check:api`; record counts in `test-run.md`

**Checkpoint**: boundary test, failure handling and the identical-404 behaviour all pass in mock mode.

## Phase 9: Real API and the demo path (the plan's done-when)

- [X] T053 Choose and record the demo cases in `web/e2e/cases.ts` by running the workflow (not by reading the answer key): (a) a development case that is clean with all documents attached, (b) a second clean case for the missing-document path, (c) a clean case with at least two eligible options for the edit step, (d) a case whose draft is a no-retention option, (e) one more case to reject; store each loan number and case reference; confirm each loan number is a development case and add one held-out loan number only if it can be taken from `ground_truth.csv` without reading anything else
- [X] T054 Write `web/playwright.config.ts` and `web/e2e/global-setup.ts`: a fresh temporary folder for `LOSS_MIT_WORKFLOW_DIR` per run, `LOSS_MIT_BUILT_DIR` pointing at `data/built`, `webServer` entries starting `uvicorn loss_mit.api.app:create_app --factory --port 8000` and `npm run dev`, a helper `web/e2e/helpers/network.ts` that records every request and fails the test if any goes outside the app's origin under `/api/` or if a borrower page requests `/api/cases`
- [X] T055 Write `web/e2e/demo.spec.ts` (the demo path): borrower opens `/borrower`, enters loan (a), fills the form, attaches every row, submits, sees "Under review"; borrower submits loan (b) leaving `BANK_STATEMENT_M2` unattached, sees "We need more from you" naming it, attaches it, sees "Under review"; reviewer opens `/reviewer`, sees both cases waiting, opens (a), sees rule IDs with the version, citations, checker verdict and DRAFT letters, enters a name and reason, approves, sees the final outcome with name, time and reason; then edits (c) to another eligible option and rejects (e) (which waits for a second reviewer); asserts the borrower pages never exposed a rule ID
- [X] T056 Write `web/e2e/denial.spec.ts`: borrower submits (d); reviewer accepts the no-option draft as "Alice"; status is "Awaiting second review" and not final; "alice " as second reviewer is refused with the API's message; "Bob" agrees and the case is final as a denial showing both names and reasons; a held-out loan number and a made-up loan number show the identical message on the borrower page
- [X] T057 Run `npm run e2e` against the real API; fix any gap in the UI or the backend additions; record the real pass and fail counts, durations and every failure in `test-run.md`; **the plan is done when the demo path passes here**

**Checkpoint**: Playwright demo path and denial path pass against the real API.

## Phase 10: Polish and cross-cutting

- [X] T058 [P] Keyboard-only and 375 px pass. **Done as an automated stand-in (`web/e2e/layout.spec.ts`), not by hand**: Tab reachability, keyboard activation, visible focus ring, no sideways scroll at 375 px, focus landing on a decision's result. A human keyboard and screen-reader pass is still open; an automated accessibility audit is not planned (a gap)
- [X] T059 [P] Write `web/README.md`: how to install, run in mock mode, run against the real API, regenerate the client, run the tests and the end-to-end run, and the boundary rules
- [X] T060 [P] Write `docs/decisions-ui.md`: borrower endpoints separate and allow-listed, `seed_from_store`, prepared documents, generated client and drift check, mock-first with MSW, polling interval, plain CSS, what is not established
- [X] T061 Full clean-state run: delete `web/node_modules`, `web/dist`, `data/built` and the workflow files; reinstall; `pytest tests -q`; `cd web && npm ci && npm run check:api && npm test && npm run e2e`; write the real counts and every caveat into `specs/004-borrower-reviewer-ui/test-run.md`
- [ ] T062 **Human**: approve the changes to spec 003 (the `seed_from_store` option, the new table and column) and confirm that the UI uses the nine existing endpoints plus the six additions rather than "four endpoints"
- [ ] T063 **Human**: read the borrower wording (status headlines, request texts, the "synthetic data" banner) and the reviewer labels; change anything misleading
- [ ] T064 Stretch, only if time remains and you ask for it: real PDF upload and extraction for two or three demo cases (not part of this feature's success criteria)

## Dependencies

- Phase 1 then Phase 2, which blocks everything. T006 (browser download) is needed only by Phase 9.
- US1 (Phase 3) needs T007 to T017. US2 needs US1's router and view. US3 needs T014 to T017 and the `GET /cases/{id}` detail (spec 003) only; it does not need US1 or US2, so it can run in parallel with US2. US4 needs US3's `CaseDetail`. US5 needs US4. US6 needs the screens it checks (US1 to US4).
- Phase 9 needs everything above and T006.
- Regenerate the client (T014's command) after every backend change; `check:api` must pass before a phase is closed.

## Parallel examples

- Phase 2: T007+T008, T009+T010, T011+T012, T013, T015, T016 as independent groups; T014 after T013.
- US1: T018, T019, T020 together; then T024 beside T025 after T023.
- US3 and US2 can proceed in parallel after Phase 2 (different files).
- Phase 10: T058, T059, T060 together.

## Implementation strategy

MVP is Phases 1 to 3 plus Phase 5: a borrower can submit a clean case and a reviewer can see the draft with its evidence, in mock mode and through the real endpoints in pytest. Then US4 and US5 (the human-in-the-loop moment), then US2 and US6. Phase 9 is the check that matters: do not call the feature done before the Playwright demo path passes against the real API. Cut order if time runs out: Phase 10 polish, then `denial.spec.ts` (the Vitest second-review test stays), then 5 s polling (the Refresh buttons stay). The stretch task T064 is excluded unless you ask.
