# Decisions: case workflow (spec 003)

Written 2026-11-06 while implementing `specs/003-case-workflow`. Each entry says what was chosen, why, and what is
not established.

## D1. Safety lives in the graph and the database, not in prompts
Edges are chosen by `src/loss_mit/graph/routing.py`, plain Python over a state that holds only ids and enumerated
fields (a test fails if a free-text field is added to the state). `finalize` is the only node that sets a case FINAL,
and a SQLite trigger on `case_run` refuses FINAL unless the stored reviewer decisions allow it (first decision present,
draft current, denial has a second reviewer with a different name who agrees). Not established: the database check is
only as strong as access to the file; a person who can edit `workflow.db` with triggers dropped can bypass it.

## D2. The data store hides the document verdicts, so the workflow detects them
`documents.status`, `required`, `conflict_flag`, `contains_embedded_instruction` and `issue_note` are answer-class
(spec 001). The workflow computes missing, stale, illegible, conflicting and instruction-like documents itself.
- **Absent documents are not in the store at all** (the contract routes them to an excluded table), so "missing" is
  measured against `config/required_documents.yaml`: five always-required documents, each income source line's
  document, the second paystub with the first, the tax return with a profit and loss statement, and one document for
  four hardship codes. It reproduces every core development case's document set exactly (checked while building it).
- **A received document with nothing extracted is normal** (IRS 4506-C and similar), so a blank extraction is not
  "illegible"; only OCR confidence below the bar is.
- **Thresholds**, all set from development data and unverified: stale after 90 days measured from the application
  received date (development: received documents are at most 43 days old, stale ones at least 111); OCR bar 0.70
  (development: illegible at most 0.587, received at least 0.82); income tolerance 10%.

## D3. Hardship and income
- Hardship class comes from the coded reason (Form 710, else the submitted application code) through
  `config/hardship_codes.yaml`; status from the stated duration. A model is used only when no code exists, and its
  result is labelled `MODEL` (free-text agreement with the key was 5 of 15 in the spike and 5 of 10 in the test).
- **Imminent default** applies only to a permanent-coded hardship under 30 days past due. A plain days-past-due rule
  misclassified four temporary or disaster cases, so the class restriction was added (a development calibration).
  The rule files define no imminent-default test, so `imminent_default_pass` is never supplied and those cases end as
  CANNOT_DECIDE with the missing input named. This is deliberate, not a pass.
- **Income** is summed from the per-source income lines. Each line is compared with the figure in its source document
  (paystub monthly gross, P&L net monthly income). Within tolerance the stated figure is used; beyond it the lower
  figure is used and a discrepancy is flagged for the reviewer. A line with no usable source document makes the
  income unresolved.

## D4. Disposition requests are declined, not recommended
Borrower intent is `RETAIN` for all 140 core development cases and `DISPOSE` for exactly the 20 disposition
scenarios. Short sale and deed in lieu are out of scope (constitution), so a `DISPOSE` case gets outcome OUT_OF_SCOPE,
no recommended option, and a flag the reviewer must acknowledge. Without this the engine recommended a retention
modification to borrowers who had asked to sell.

## D5. Letters are templates; the checker is deterministic first
Letter text comes from `config/letters/*.txt` and copies every figure from the draft's terms (the store refuses a
letter whose figure differs, and a letter's status can only be DRAFT). No function in the package can send one. The
checker recomputes eligibility and terms with the same engine from the case record alone, verifies citations and
letter figures, and a model (a different one) only judges letter text against the record. That model opinion is
advisory: it never changes the verdict, because the spike showed small local models are unreliable judges.

## D6. Audit and replay
One global hash-chained table; UPDATE and DELETE are refused by triggers; attempts through the application are
logged as REFUSAL. Replay reruns the graph with every tool and model call served from the log and the logged inputs
applied in order. Nested audited calls get keys under their parent; the first version did not, and replay served the
wrong logged result to the call after a nested one (found by the checker integration, fixed, and covered by a unit test).

## D7. Compliance clock
Computed in code from Reg X parameters after every node. Business days are Monday to Friday with no holiday calendar
(this matches the key's acknowledgment date for all 160 development cases). The evaluation clock uses the latest
required document's received date as the complete-application date, because the key's complete-application date has no
visible basis; computed evaluation dates are earlier than the key's in 125 of 139 development cases, so the clock
errs early.

## D8. Deviations from the plan and spec, for your decision
- The graph state is a `TypedDict`, not a pydantic model (LangGraph reducers are simpler with it); the data-model note
  said pydantic. Behaviour is the same.
- The workflow store uses `sqlite3` directly rather than SQLAlchemy Core (fewer moving parts for ten small tables).
- The "awaiting documents" pause needs spec FR-003 amended (task T076).
- Added beyond the plan: `POST /cases/{id}/actions` (asks the clock whether an action may proceed), a DISPOSITION
  out-of-scope outcome, and an MET/NOT_PROTECTED status on deadlines.
- The constitution needs no amendment for this feature (T078).

## D9. Not established
- Rule values are illustrative and unverified; every figure shown carries `unverified: true`.
- Request shapes are this plan's own (no sample JSON files in the package).
- The parity check across cohorts (constitution IV) is not part of this feature.
- The five real embedded-instruction cases are held out and have not been run (task T074 waits for your go-ahead).
