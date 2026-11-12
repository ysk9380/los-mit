# Loss mitigation demo: borrower portal and reviewer workbench

A small React and TypeScript app (Vite) with two areas. It is a client of the case workflow's HTTP API and nothing else.
Demo data is synthetic. There is no real login: a borrower returns with a case reference and loan number, and a reviewer
types a name that is not authenticated. Letters are drafts; nothing here can send one.

## Run it

Install once: `cd web && npm install`, and for the browser tests `npx playwright install chromium` (development only).

| Goal | Command |
|---|---|
| Screens only, no backend (mock mode) | `npm run dev:mock` then open the printed address |
| Against the real API | Terminal 1 (repo root): `LOSS_MIT_WORKFLOW_DIR=$(mktemp -d) .venv/bin/python -m uvicorn loss_mit.api.app:create_app --factory --port 8000`. Terminal 2: `cd web && npm run dev`, open `/borrower` or `/reviewer` |
| Component tests (mocked API) | `npm test` |
| End-to-end tests (real API, real graph) | `npm run e2e` (starts the API on a fresh state folder and two dev servers itself) |
| Build | `npm run build` |

The real API reads `data/built/` (built by `python -m loss_mit.data.load --source data/source`) and runs without a model unless
`LOSS_MIT_MODEL`, `LOSS_MIT_CHECKER_MODEL` and `LOSS_MIT_OLLAMA_URL` are set.

## Regenerating the API client

The client in `src/api/schema.d.ts` is generated from the API's OpenAPI schema. After any change to the API:

```
python scripts/export_openapi.py && cd web && npm run gen:api
```

`npm run check:api` fails if the committed client no longer matches `openapi.json`, and the Python test
`tests/unit/test_openapi_export.py` fails if `openapi.json` no longer matches the running app.

## Layout

```
src/api/        generated types and the ONE client (the only place that makes network requests)
src/borrower/   BorrowerHome, IntakeForm, DocumentUploads, CaseStatus
src/reviewer/   CaseList, CaseDetail (+ Flags, Recommendation, Citations, CheckerReport, Deadlines, Letters,
                StatementVsRecord, History), DecisionPanel
src/mocks/      MSW handlers typed from the generated client, used by Vitest and by `dev:mock`
tests/          Vitest component and screen tests, plus the boundary test
e2e/            Playwright: demo path, denial path, layout and keyboard checks, mock-mode smoke
```

## Boundary rules (each has a test)

1. `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource` and `sendBeacon` appear only under `src/api` (and the mocks do not use them).
2. Nothing renders or evaluates markup or code from data: no `dangerouslySetInnerHTML`, `innerHTML` or `eval`.
3. No Node, SQLite or backend module is imported by the app.
4. Borrower pages never use the reviewer endpoints (`/cases`); they use `/borrower/*` only.
5. In the Playwright run every request goes to the app's own origin and every data request goes to `/api/`.
6. The generated client matches the schema.

## What the borrower side is, and is not

The borrower form looks the case up by loan number. What the borrower types is kept as their statement and shown to the
reviewer beside the record; it does not change the system's recommendation, which comes from the stored synthetic case.
"Attach sample document" adds a prepared synthetic document with its pre-extracted fields; no file is read.
