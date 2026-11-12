# Contract: UI routes, screens and boundary (spec 004)

## Routes

| Route | Screen | Spec stories |
|---|---|---|
| `/` | Landing: two links, "synthetic data, no real login" banner | all |
| `/borrower` | BorrowerHome: enter loan number (looks the case up); or return to a case with reference and loan number | US1, US2 |
| `/borrower/apply` | IntakeForm with DocumentUploads and Submit | US1 |
| `/borrower/case/:ref` | CaseStatus: status, requests, extra upload, refresh | US1, US2 |
| `/reviewer` | CaseList (reviewer name entry kept for the session) | US3 |
| `/reviewer/case/:id` | CaseDetail with Flags, Recommendation, Citations, Checker, Deadlines, Letters, StatementVsRecord, DecisionPanel | US3, US4, US5 |

## Screens and the API call each makes

| Screen / component | Calls |
|---|---|
| BorrowerHome | `POST /borrower/lookup` |
| IntakeForm + DocumentUploads | `POST /borrower/cases` |
| CaseStatus (poll every 5 s and on Refresh) | `GET /borrower/cases/{ref}` |
| CaseStatus extra upload | `POST /borrower/cases/{ref}/documents` |
| CaseList (poll every 5 s) | `GET /cases` |
| CaseDetail | `GET /cases/{id}` |
| DecisionPanel | `POST /cases/{id}/decision`, `POST /cases/{id}/rerun` |

Every call goes through the one client in `web/src/api`.

## Behaviour the screens must show

- **IntakeForm**: labelled fields; per-field messages on submit; entered values kept on error; one attach row per required type showing "Not attached" or the sample file name; Submit stays enabled (leaving a row unattached is allowed: it is how the missing-document case is made); the unknown-loan message is identical for unknown and held-out.
- **CaseStatus**: status badge and plain message; one request line per missing, stale or unreadable item with an Attach button; the request disappears when supplied; "closed to changes" when not awaiting documents; no other case data.
- **CaseList**: reference, status, outcome, age, "waits on you" marker, open-flag count; ordering as the API gives.
- **CaseDetail**: flags first (instruction flag with document, page and quoted text labelled "treated as data, ignored"; income discrepancy; overdue deadline; checker dispute), then the recommendation or "cannot decide"/"no option"/"out of scope" with its reason, figures with rule ID, rule-set version and an "unverified" marker, citations with document and page, the checker verdict and checks, deadlines with source rule and status, letters each headed "DRAFT, not sent" with no send control, the borrower's statement beside the record, and the review history with names, times and reasons.
- **DecisionPanel**: reviewer name field (labelled "not authenticated"), reason, a tick for each open flag, Approve, Edit (choose from eligible options), Reject; shown for the stage the API reports (FIRST or SECOND); second-review mode shows the first reviewer's name, decision and reason and offers Agree and Disagree; when the draft is stale it offers Re-run instead; for a case with no recommendation it offers no Approve; the API's refusal text is shown unchanged; no controls on a final case.

## Boundary rules (each has a test)
1. `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource` and `navigator.sendBeacon` appear only under `web/src/api`.
2. No file under `web/src` imports a Node, SQLite or backend module or reads a path outside `web/`.
3. No `dangerouslySetInnerHTML`, `innerHTML` or `eval` anywhere in `web/src`.
4. In the Playwright run every network request goes to the app's own origin under `/api/`, none to another host.
5. Borrower pages never request `/cases` or `/cases/{id}`.
6. The generated client matches the schema (`check:api`).

## Accessibility and layout
Native form controls with visible labels; focus moves to the first error on a failed submit and to the result after a decision; every action reachable by keyboard; a single-column layout under 640 px with no horizontal scroll; colour is never the only signal (status and flag text is always shown).

## Mock mode
`npm run dev:mock` starts the app with MSW handlers (typed from the generated client) instead of the proxy, so screens can be developed and shown without the backend. Vitest uses the same handlers. Playwright never uses them.
