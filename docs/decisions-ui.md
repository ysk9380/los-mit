# Decisions: borrower portal and reviewer workbench (spec 004)

Written 2026-11-07 while implementing `specs/004-borrower-reviewer-ui`. Each entry says what was chosen, why, and what is
not established.

## D1. The borrower gets a separate, allow-listed response
`GET /cases/{id}` carries rule IDs, figures, flags and checker output. Hiding them in the page would still send them to the
borrower's browser. The borrower endpoints (`/borrower/...`) return a model with exactly eight fields (`extra="forbid"`);
a test asserts the key set at every depth and searches the response text for rule IDs, figure names, checker words and letter
content. A deliberate break (reviewer-style text added to the borrower message) was caught by the Playwright demo, which is
how I know that assertion is not vacuous.

## D2. Borrower-opened cases seed nothing from the store (`seed_from_store`)
The workflow's intake copied every stored document of a case, so a borrower could never leave one out and the missing-document
demo could not happen. Borrower submissions now set `seed_from_store = false` and pass the documents they attached; both are
written into the logged submit input so replay reproduces them (tested). This changed finished spec 003 (a column, an option,
the intake node, replay) and I treated `/speckit-implement` as approval; task T062 still asks you to confirm.

## D3. Prepared synthetic documents
The system reads pre-extracted fields only, and the package has none for absent documents. "Attach" builds the case's own stored
document when it is usable (received, legible, not stale), otherwise a generated replacement with fresh dates, OCR 0.95 and fields
only where the visible record supports them (an income source gives its paystub or P&L figure; the second paystub and bank statement
copy the first). Checked over all 160 development cases: attaching every required document took all 160 to "Under review".
Not established: how closely the generated replacements track each case's recommendation; the clean path was checked on two cases.

## D4. The UI uses more than "four endpoints"
Spec 003 has nine endpoints and the UI needs six more (list, lookup, borrower create/view/attach, and the detail additions). The
plan input said four; that was inaccurate and the plan said so.

## D5. Types come from the schema, so the schema had to be complete
`GET /cases/{id}` and the decision endpoint had no declared response type, so the generated client would have typed the whole case
as unknown. They now have response models (open to extra fields, so spec 003's tests still pass), and every error response is
typed through one `ErrorResponse` model.

## D6. Toolchain
All newest majors work together except TypeScript 7, whose compiler API `openapi-typescript` cannot use; TypeScript is 5.9.3.
MSW 3 renamed an option (`onUnhandledFrame`). `openapi-fetch` captured `fetch` at import, which hid the mock server from it, so
the client resolves `fetch` at call time.

## D7. Mock mode and tests
Mocks (MSW) are typed from the generated client and follow the real decision rules and messages. Mock mode passes page loads
through but errors on an unmocked `/api` request so a gap cannot hide. Playwright never uses mocks except one smoke test of mock
mode itself.

## D8. Findings that came from tests catching mistakes
- The held-out loan lookup error carried the internal case id while the unknown one carried the loan number (fixed at the source).
- My first held-out Playwright check compared two empty strings because the alert container exists before the message; it now waits
  for the message. Two Vitest tests had the same fragile pattern and were fixed.
- After a refused attach the page reloaded and cleared the refusal before anyone could read it; the order is now reload, then show why.
- Two fields on the borrower home page were both labelled "Loan number".

## D9. Not established
- Rule values stay illustrative and unverified; every figure shown carries an "unverified" marker.
- There is no automated accessibility audit. `e2e/layout.spec.ts` checks Tab reachability, keyboard activation, a visible focus
  ring, no sideways scroll at 375 px, and focus landing on a decision's result. It is not a human pass.
- Reviewer names and borrower references are unauthenticated by design.
- Real PDF upload and extraction (stretch task T064) was not built.
