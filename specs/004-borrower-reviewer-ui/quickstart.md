# Quickstart: Validating the Borrower Portal and Reviewer Workbench (spec 004)

Nothing here has been run yet. Each step states the expected outcome, to be recorded in `test-run.md` once executed.

## Prerequisites
- Specs 001 to 003 built (`data/built/*.db`), `.venv` active, Node 24 and npm 11.
- `cd web && npm install` (versions pinned after the first clean install), then once: `npx playwright install chromium` (network, development only).
- Delete any older `data/built/workflow.db`, `audit.db`, `checkpoints.db` (the schema gained a table and a column).

## 1. Backend additions
`pytest tests -q` → the existing suite plus the new tests for the list, the lookup, the borrower endpoints (allow-list key set, identical 404s, `seed_from_store`), the detail additions and the replay of a borrower-opened case all pass.

## 2. Client generation and drift check
`python scripts/export_openapi.py && cd web && npm run gen:api && npm run check:api` → no difference.

## 3. Component tests
`cd web && npm test` → Vitest passes against the mocked API: intake validation, per-type attach, missing request disappearing, case list ordering, flags first, decision requirements, denial prompting a second reviewer, markup shown literally, boundary tests.

## 4. Mock mode, by hand
`npm run dev:mock` → open the printed address; walk borrower then reviewer with no backend running.

## 5. Real API, by hand
Terminal 1: `LOSS_MIT_WORKFLOW_DIR=$(mktemp -d) .venv/bin/python -m uvicorn loss_mit.api.app:create_app --factory --port 8000`. Terminal 2: `cd web && npm run dev`. Open `/borrower`, loan 3153581317, attach every row, submit → "Under review". Open `/reviewer`, open that case, enter a name, tick any flags, approve with a reason → final with the name, time and reason.

## 6. Playwright demo path (the done-when)
`cd web && npm run e2e` → starts the real API (temporary state folder) and the dev server itself, then: submits a clean case; submits a second case with one document left out and sees "We need more from you" naming it; attaches it and sees "Under review"; opens both in the reviewer area and decides (approve, then edit and reject on others); takes a denial through first review, a refused same-name second review, and a different second reviewer to final. Every request is asserted to go to `/api/`.

## 7. Keyboard and phone-width pass (manual, S5)
Complete the borrower flow and a reviewer decision with the keyboard only; resize to 375 px wide and confirm no horizontal scroll.
