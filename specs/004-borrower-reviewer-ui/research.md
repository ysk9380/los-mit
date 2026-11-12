# Research and Decisions: Borrower Portal and Reviewer Workbench (spec 004)

Facts come from files and tools in this repo on 2026-11-07. Anything not run is marked.

## R1. What the existing API offers and what the UI needs
- **Existing (spec 003, `contracts/openapi.json`)**: nine endpoints: submit, upload document, resume, rerun, get case, get log, replay, check action, decision. `GET /cases/{id}` returns the full reviewer view: draft, terms with rule IDs and versions, citations, findings (flags), deadlines, letters, checker, reviews, assessment.
- **Missing for this feature**: a list of cases (the workbench), a look-up by loan number (the form), a borrower-safe status view (the portal), a way to attach a document by type without sending extracted fields, and a place to keep the borrower's typed statement.
- **Decision**: add six small endpoints (contracts/api-additions.md) and one field on the case view. The plan input's "four documented endpoints" is not accurate, and the plan says so.

## R2. Why the borrower response must be a separate shape
`GET /cases/{id}` carries rule IDs, figures, recommendations, flags and checker output. Spec FR-006 says the borrower must not see them and SC-003 counts zero. A page that hides fields still receives them in the browser's network traffic. Decision: separate `/borrower/...` endpoints returning an allow-listed model, with a test comparing every response's keys to the list. Alternatives considered: one endpoint with a "view" parameter (rejected: one mistake leaks reviewer data).

## R3. Missing-document demo and `seed_from_store`
- Spec 003's intake copies every stored document of the case into the run (`intake` node). So a borrower cannot leave a document out, and a case with an organically missing document exists only where the package itself omits one.
- Facts: of 160 development cases, 21 have an incomplete application in the key. The package's absent documents have no extracted fields at all (blank rows kept only in the answer key), so there is nothing to attach for them.
- **Decision**: borrower submissions run with `seed_from_store = false`, so only what the borrower attaches counts. Attached documents are prepared server-side from visible data (R4). The flag is stored on the run and carried in the logged submit input so replay reproduces it.
- Alternatives: use only the 21 incomplete cases for the missing-document demo (rejected: the borrower would not choose anything; and the missing item cannot be uploaded because no document exists for it).

## R4. Prepared synthetic documents
- **Decision**: `prepared_document(snapshot, type)`: if the case's stored record has a usable document of that type (received, OCR at or above the bar, not stale at the application date) use it as is; otherwise generate a replacement with a fresh scan date, OCR 0.95, a page citation of `p1`, and fields only where the visible record supports them (an income source line gives the figure for its paystub or profit-and-loss statement; the second paystub and second bank statement copy the first; everything else has no extracted fields, as many real package documents do).
- **Why**: the system reads pre-extracted fields only; a replacement must not invent numbers that would trigger conflicts. File names come from the stored record's `file_name` or `<case>_<type>.pdf`.
- **Not established**: how closely the generated documents reproduce each case's recommendation; the Playwright run on two cases checks the clean path only, and the demo set is checked in S4.

## R5. Required document types for the form
`required_documents` already exists in spec 003 (`graph/tools/document_tools.py`), driven by `config/required_documents.yaml` from the case's income source lines and hardship code. The lookup endpoint calls it on the case snapshot, so the form shows what the system says is needed (spec assumption), not a list hard-coded in the UI.

## R6. Generated client
- **Decision**: `scripts/export_openapi.py` writes `web/openapi.json`; `openapi-typescript` turns it into types and `openapi-fetch` is the thin typed `fetch` wrapper. A `check:api` script regenerates into a temporary folder and diffs; the test run fails on any difference.
- **Versions installed and pinned (2026-11-07)**: openapi-typescript 7.13.0, openapi-fetch 0.17.0. Note: openapi-typescript needs the TypeScript 5 compiler API, so TypeScript is pinned to 5.9.3, not 7.
- Alternatives: hand-written fetch calls (rejected: the mismatch risk the plan input names); a full code generator for a whole SDK (rejected: heavier than needed).

## R7. Mock first
MSW (msw 3.0.4 on the registry) intercepts `fetch` in jsdom for Vitest and in the browser for a mock dev mode. Handlers are typed from the generated client, so a schema change breaks them at compile time. Spec 003 is finished, so the mocks guard against the new endpoints and backend state, not against spec 003.

## R8. Environment
- Node 24.21.0 and npm 11.19.0 are installed. `web/` does not exist yet.
- Playwright browsers are not installed (`~/Library/Caches/ms-playwright` absent): `npx playwright install chromium` is a one-time development download.
- Installed and checked on 2026-11-07: react 19.3.1, react-dom 19.3.1, react-router-dom 7.18.5, vite 8.3.6, @vitejs/plugin-react 6.2.1, vitest 5.1.0, jsdom 31.0.0, msw 3.0.4, @playwright/test 1.65.0, openapi-fetch 0.17.0, openapi-typescript 7.13.0, **typescript 5.9.3** (TypeScript 7.0.2 broke openapi-typescript, which calls the compiler's `ts.factory`; stepped down). MSW 3 renamed `onUnhandledRequest` to `onUnhandledFrame`. Build and tests pass with this set.

## R9. Rendering document text safely
Hardship letters and quoted instruction text are untrusted data (constitution III). React escapes text by default; the plan forbids `dangerouslySetInnerHTML`. A Vitest test renders a flag whose quoted text is HTML and script-like and asserts the characters appear literally and no element is created.

## R10. Demo data
Loan numbers are unique (220 of 220). Candidate demo cases (development, from earlier runs): LM-2026-00001 (loan 3153581317, clean, FHA partial-claim recommendation), LM-2026-00002 (a second clean case, used for the missing-document path by leaving an attachment out), LM-2026-00067 (loan 7814779032, a no-retention-option draft for the second-reviewer path). Held-out loan numbers must behave as unknown.

## R11. Status wording
Server-side mapping (data-model.md): RUNNING to "Received"; AWAITING_DOCUMENTS to "We need more from you"; AWAITING_REVIEW, AWAITING_SECOND_REVIEW and NEEDS_RERUN to "Under review"; FINAL to "Decision made"; FAILED to a neutral "Something went wrong on our side; a person has been told". The borrower is never told the outcome (letters are not sent in this feature).

## R12. Statement versus record
The borrower's typed values do not drive the rules (spec decision). The reviewer sees each beside the value on record, labelled as an unverified statement; a difference is information, not a blocking flag, so it does not add an acknowledgement step.
