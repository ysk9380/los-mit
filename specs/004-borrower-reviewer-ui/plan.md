# Implementation Plan: Borrower Portal and Reviewer Workbench

**Branch**: `004-borrower-reviewer-ui` (no git repo) | **Date**: 2026-11-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-borrower-reviewer-ui/spec.md`, plus the plan input given to `/speckit-plan`.

## Summary

A small React and TypeScript web app (Vite) in `web/` with two areas: a borrower portal (intake form with one attach control per required document, status page with missing-item requests and extra upload) and a reviewer workbench (case list, case detail, decision panel with a second-reviewer step). It is a client of the case workflow's HTTP API and nothing else. The API client is generated from the FastAPI OpenAPI schema; the UI imports only that client. Vitest covers components against a mocked API (MSW); one Playwright spec runs the demo path against the real API. Plain CSS, no state library, polling plus a manual refresh button.

Five findings from reading spec 003's code shaped this plan. The first one corrects the plan input.

1. **The API does not have "four endpoints", and the UI needs more than the API has.** Spec 003 exposes nine, and none of them is a case list, a borrower-safe view, a lookup by loan number or a way to keep the borrower's statement. The plan adds six small endpoints and one field (contracts/api-additions.md). The UI still talks only to the API; the additions are server-side work done first, in this feature.
2. **A borrower view must be a different server response, not a hidden part of the reviewer response.** `GET /cases/{id}` returns rule IDs, figures, flags and checker output. Hiding them in the page would still send them to the borrower's browser, which breaks spec FR-006 and SC-003. The borrower endpoints return a separate, allow-listed shape, and a test fails if it ever carries more.
3. **The demo's "missing document" cannot happen with the current intake.** The workflow's intake seeds every document the case's stored record has, so a borrower can never leave one out. Borrower submissions therefore use a new mode, `seed_from_store = false`: only the documents the borrower attaches count. The attached documents are prepared synthetic documents built server-side (the case's own stored document when it is usable, otherwise a generated replacement), so the demo works on any development case. This is a change to spec 003's intake and its replay input; it is covered by tests there.
4. **Playwright's browsers are not installed on this machine** (`~/Library/Caches/ms-playwright` is absent). A one-time browser download is a task; it needs network access once, at development time only. The system itself still makes no outside calls.
5. **The newest package versions resolve today** (react 19.3.1, vite 8.3.6, typescript 7.0.2, vitest 5.1.0, playwright 1.65.0, msw 3.0.4, openapi-typescript 7.13.0, openapi-fetch 0.17.0, react-router-dom 7.18.5). I have not installed or run any of them; compatibility between the newest majors (Vite 8 with its React plugin, TypeScript 7) is unchecked, and the first task pins whatever installs cleanly.

## Technical Context

**Language/Version**: TypeScript (the version that installs cleanly with Vite; see finding 5) on Node 24.21.0 / npm 11.19.0 (both present). Backend additions in Python 3.14 (existing `.venv`).

**Primary Dependencies (web)**: react and react-dom 19.3.1, react-router-dom 7.18.5, vite 8.3.6 with `@vitejs/plugin-react` 6.2.1, openapi-typescript 7.13.0 and openapi-fetch 0.17.0 (generated types and a thin typed `fetch` wrapper). Dev: vitest 5.1.0, jsdom 31.0.0, `@testing-library/react` 16.3.3, `@testing-library/user-event` 14.6.8, msw 3.0.4, `@playwright/test` 1.65.0. Versions are pinned exactly in `web/package.json` after the first clean install.

**Storage**: none in the browser except an optional remembered case reference and loan number (`sessionStorage`, wrapped in try/catch). Server side: one new table (`borrower_statement`) and one new column (`case_run.seed_from_store`) in `workflow.db`.

**Testing**: Vitest + Testing Library + MSW for components and screens; pytest for the six backend additions; one Playwright spec file (the demo path, plus the denial path) against the real API with real graph and local database files in a temporary folder; a drift check that fails if the generated client no longer matches the API schema.

**Target Platform**: current desktop and phone browsers; dev servers on localhost (Vite on 5173, API on 8000 behind a Vite proxy at `/api`, so no CORS configuration).

**Project Type**: web application (frontend `web/` plus the existing backend).

**Performance Goals**: none beyond "feels immediate": the workflow answers in about two seconds with models (measured in spec 003: 1.2 to 1.9 s per case).

**Constraints**: the UI makes requests only to `/api/*`; React renders all document text as text (never as markup); no real login; no real borrower data; no letter-sending control; no calculation in the UI (figures are shown exactly as the API returns them).

**Scale/Scope**: about 8 screens or components per area, 160 development cases, one reviewer and one borrower at a time.

## Constitution Check

| Principle | How the plan satisfies it | Status |
|---|---|---|
| I. Agent recommends, a human decides | The workbench shows a draft and offers only approve, edit and reject under a typed name; a denial shows a second-review step that the API enforces (the UI cannot bypass it); letters show as DRAFT with no send control | Pass |
| II. Rules are data, code does the math | The UI computes nothing; every figure, rule ID and version is displayed exactly as the API returns it | Pass |
| III. Documents are data, not instructions | Quoted instruction text and all document-derived strings are rendered as plain text by React; a test feeds markup and script-like text and asserts it appears literally; the injection flag is shown first and labelled as ignored data | Pass |
| IV. Synthetic data and fair treatment | Synthetic cases only; the form asks for no protected attribute; the portal and workbench state that the demo uses synthetic data | Pass |
| V. Everything is auditable | Every UI action goes through the API and is logged there; the borrower submission and each upload add INPUT entries (so replay still works); a reviewer name is recorded as unauthenticated | Pass |
| VI. Test against the answer key | The UI has no answer-key access; the demo path is checked by Playwright against the real API; any number reported is from a run | Pass |
| VII. Keep it simple | Plain CSS, no state library, polling and a refresh button, a thin borrower side, no real file extraction | Pass |

Technical-constraints check: "The UI is React with TypeScript and talks only to the API" is met. **Deviations to flag**: (a) the plan input says the UI calls "the four documented endpoints"; the real set is larger and needs additions (finding 1). (b) The intake gains a `seed_from_store` option in spec 003 (finding 3), a change to a finished feature.

## Project Structure

### Documentation (this feature)

```text
specs/004-borrower-reviewer-ui/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── api-additions.md     # the six new endpoints, the extra field, error codes
│   └── ui-routes.md         # routes, screens, components, data flow, boundary rules
├── checklists/requirements.md
└── tasks.md                 # created by /speckit-tasks
```

### Source Code (repository root)

```text
src/loss_mit/
├── api/
│   ├── borrower.py          # NEW router: lookup, create, view, attach (borrower-safe shapes)
│   ├── reviewer.py          # NEW router: GET /cases (list)
│   └── app.py               # includes both routers
├── data/reads.py            # + find_case_by_loan_number (visible fields only)
└── graph/
    ├── prepared_documents.py   # NEW: build a prepared synthetic document for a case and type
    └── (intake, service, store: seed_from_store, borrower_statement)
scripts/export_openapi.py    # NEW: writes web/openapi.json from the app
web/
├── package.json, vite.config.ts, tsconfig.json, index.html
├── openapi.json             # generated schema (committed, drift-checked)
├── src/
│   ├── api/                 # generated types + the one thin client; the ONLY place that calls fetch
│   ├── borrower/            # IntakeForm, DocumentUploads, CaseStatus, BorrowerHome
│   ├── reviewer/            # CaseList, CaseDetail, DecisionPanel, Flags, Letters, Citations
│   ├── mocks/               # MSW handlers typed from the generated client; browser and node setups
│   ├── app.tsx, main.tsx, styles.css
├── tests/                   # Vitest component and screen tests, boundary test
└── e2e/                     # Playwright: demo path and denial path against the real API
tests/integration/           # pytest for the backend additions (test_borrower_api.py, test_case_list.py, ...)
```

**Structure Decision**: one repository, `web/` beside `src/`, as the plan input asks. The UI package imports nothing from the Python side and the Python side serves no UI.

## Build Order (slices)

| Slice | Content | Exit check |
|---|---|---|
| S0 backend | `find_case_by_loan_number`, prepared documents, `seed_from_store`, `borrower_statement`, `GET /cases`, borrower endpoints with the safe view, detail additions, openapi export | pytest for each addition passes; the borrower view carries only the allow-listed fields; a spec 003 replay still matches |
| S1 web skeleton and client | Vite app, two routes, generated client, drift check, MSW handlers, boundary test | `npm test` runs a first component test; client regenerates with no diff |
| S2 borrower | IntakeForm, DocumentUploads, CaseStatus with polling and extra upload | Vitest for validation, per-type attach, missing request disappearing; runs in mock mode in a browser |
| S3 reviewer | CaseList, CaseDetail, DecisionPanel, flags, letters, second review | Vitest for ordering, flags first, name and reason and acknowledgement required, denial prompts a second reviewer |
| S4 real API and Playwright | switch from mocks to the real API, demo path spec, denial spec, network-boundary assertion | **Playwright demo path passes against the real API** (the plan's done-when) |
| S5 polish | keyboard and narrow-screen pass, wording, README run steps | manual checklist done and recorded |

Cut order if time runs out: S5, then the denial Playwright spec (the Vitest denial test stays), then polling (the refresh button stays).

## Key Design Decisions

Full reasoning in [research.md](research.md).

- **D1 Borrower endpoints are separate and allow-listed** (finding 2). The response model lists the permitted fields; a test compares every borrower response's keys to that list.
- **D2 Borrower submissions seed nothing from the store** (finding 3). Only attached documents count, so leaving one out genuinely pauses the case. Prepared documents are built server-side from the case's visible facts and stored documents; the UI only chooses a document type.
- **D3 The generated client is the only network code.** `web/src/api` holds generated types and one `fetch` wrapper; a boundary test fails if `fetch`, `XMLHttpRequest` or a backend import appears anywhere else in `web/src`, and Playwright asserts every request in the demo goes to `/api/`.
- **D4 Mock first, real later, same code.** MSW handlers implement the new endpoints from the generated types so screens and Vitest tests run without the backend; a mode variable switches the dev app between mocks and the proxy. Playwright never uses mocks.
- **D5 Status wording is a fixed mapping server-side**, not computed in the UI: received, we need more from you, under review, decision made, and a neutral "something went wrong on our side" for a failed run.
- **D6 Reviewer decisions reuse the existing endpoint** (`POST /cases/{id}/decision`); edit means change-option to one the engine found eligible, taken from `draft.detail.eligible_options`; the UI does not decide who needs a second reviewer, it shows what the API reports.
- **D7 Polling every 5 seconds on the status page and the case list**, stopped when the case is final, plus a refresh button.
- **D8 Plain CSS** with CSS variables and a narrow-screen layout; no component library.

## Risks

| Risk | Handling |
|---|---|
| The UI grows beyond the demo path | the cut order above; each screen maps to a spec story; nothing outside them |
| The API schema changes and the client goes stale | the client is regenerated by one script; a drift check in the test run fails on any difference; the generated types make a renamed field a compile error |
| Backend additions delay the UI | S0 is small and first; MSW lets S1 to S3 proceed in parallel |
| Newest package majors may not work together | the first task installs and pins versions that pass a build and a test; fall back one major if not |
| Playwright browser download | one-time, development only, noted as a task; the e2e needs it |
| A borrower view leaks reviewer data | separate allow-listed response, key-set test, Playwright asserts the borrower pages' responses contain no rule IDs |
| Rendering document text as markup | React text rendering only; a test with markup and script-like text; no `dangerouslySetInnerHTML` (boundary test greps for it) |
| Mismatch between the borrower's statement and the record confuses reviewers | the detail view shows each statement value beside the value on record and labels it as the borrower's unverified statement |
| Accessibility regressions | native controls and labels, a keyboard-only manual pass in S5; no automated accessibility audit is planned (a gap) |
| "Real login" absent | stated on every screen; reviewer names and borrower references are unauthenticated by design |

## Constitution Check (after design)

No new violations. The two deviations above are flagged for your decision.

## Complexity Tracking

| Item | Why needed | Simpler option rejected because |
|---|---|---|
| Separate borrower router and view model | FR-006 and SC-003 need reviewer data never to reach the borrower's browser | hiding fields in the page still sends them |
| `seed_from_store` option in spec 003 | the missing-document demo cannot happen otherwise | a special demo case would not let a borrower choose what to attach |
| Prepared-document factory | the system reads pre-extracted fields and the package has none for absent documents | making the borrower type extracted fields is not a demo |
| MSW mocks | UI work and Vitest need an API that does not depend on the backend's state | a hand-written fake server is more code than handlers |
