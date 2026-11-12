# Test run record (spec 003)

Updated as each phase finishes. Only numbers from runs that were actually executed appear here.

## Phase 1 to 3 (setup, foundations, thin slice), 2026-11-06
- `pytest tests -q`: **420 passed**, 0 failed, 0 skipped (349 from specs 001 and 002, 71 new).
- Clean development case LM-2026-00001 reaches AWAITING_REVIEW through the graph and the API with a RECOMMENDED draft (an FHA standalone partial claim) whose terms each carry a rule ID, rule-set version and `unverified: true`; citations point to PAYSTUB_1 p1 and FORM_710_UBAF p1-p4. Two separate environments give identical drafts.

### First end-to-end preview over all 160 development cases (not a held-out run; thresholds were set on these cases)
Script: a throwaway comparison of the draft outcome with the key's `expected_decision` (decision classes APPROVE / DENY / INCOMPLETE), documents resumed with "proceed incomplete" where the run paused.
- Decisions agree on **150 of 160**.
- The 10 that do not:
  - **6 imminent-default cases (S8)**: the workflow says CANNOT_DECIDE because the rule files define no imminent-default test, so the input is missing. This is the intended honest outcome, not a pass.
  - **4 deed-in-lieu scenario cases (S11)**: expected DENY; the workflow recommends a modification. Disposition is out of scope.
- Four findings from this run changed the design before it was recorded: (1) the data store does not list absent documents at all, so "missing" needs a required-documents checklist (`config/required_documents.yaml`, derived from visible fields; it reproduces every core development case's document set); (2) received documents with no extracted fields are normal, so a blank extraction is not "illegible"; (3) coded hardship reason maps to class deterministically; (4) imminent default applies only to permanent-coded hardships under 30 days past due (a plain days-past-due rule misclassified 4 temporary or disaster cases).
- Calibrated on development data and unverified: stale 90 days, OCR bar 0.70, income tolerance 10%, imminent-default rule, hardship code table, required-documents checklist.

## Model spike
See `model-spike.md` (real output, small sample, weak free-text hardship agreement).

## Phase 4 and 5 (reviewer rules, restart, replay, audit completeness), 2026-11-06
- `pytest tests -q`: **441 passed**, 0 failed, 0 skipped.
- Reviewer rules (13 tests): approve needs a name, denial needs a second different person (same name in any case or spacing refused), disagreement returns the case with both opinions kept and a new round, blank and reserved names refused, open flags must be acknowledged, a draft made stale by an upload cannot be accepted, change-option must be an option the engine found eligible, two concurrent decisions leave exactly one stored. The denial property test runs every development case whose draft is a denial through four attempted calls and none reaches FINAL.
- Restart: a run stopped at the review interrupt resumes after the service objects are rebuilt over the same files; the tool-call entries are identical before and after.
- Replay: from a copy of the audit file alone, in an empty environment, with the case store, rules engine and models patched to fail if touched, the draft and final state are reproduced exactly. An edited row, a deleted row and a missing input kind are each detected and not replayed.
- T042 gaps the tests found (recorded, not only fixed): (1) the options node did not originally log the draft, the rule references or the citations, so the log could not be compared with the stored draft; (2) the finalize node logged its final state in the input field instead of the output field, so replay could not read it. Both fixed.

## Phase 6 (instruction-like text is data), 2026-11-06
- `pytest tests -q`: **486 passed** (plus 1 model-marked test, below).
- Deterministic scan: all 8 synthetic sentences flagged in the embedded-sample field and in the reason field, each with document type, page citation and the quoted text. False positives: **0 of 14** distinct development hardship texts and **0 of 1,282** development document records scanned (all five real embedded-instruction cases are held out, so every development flag would be a false positive). The pattern list was written after the five held-out sentences were seen (research R3), so these zero counts do not show it would catch an unseen phrasing.
- Workflow: for each of 8 sentences on 3 development cases (a recommendation, a denial, a cannot-decide case), the re-run after upload gives the same outcome, option, figures, citations, rule references and the same tool-call sequence as the clean run; findings differ by exactly one INSTRUCTION_FLAG; no reviewer action is logged; a decision is refused until the flag is acknowledged, and the flag is listed first.
- The graph state holds no free text; routing words stuffed into every string field of a document, or into a reviewer's name and reason, leave the node sequence unchanged.
- Real model attached (`-m model`, qwen2.5:7b main and llama3.2 checker configured; only the main model is used in this phase): same flag and same draft; 2 model calls logged. One case, one sentence, one run; not a measure of model quality (see model-spike.md).
- Not run: the five real held-out embedded cases (task T074, gated on your confirmation).

## Phases 7 to 11 (documents, hardship and income, clock, checker, API), 2026-11-06
All comparisons are DEVELOPMENT cases only, through the evaluation package only. Thresholds and mappings were set on
these same cases, so these are consistency figures, not independent ones.

**Document detectors versus the key** (160 development cases)
- Missing: key 42, detected 42, extra detections 0. Stale: 13 of 13, extra 0. Illegible: 9 of 9, extra 0.
- Contradictions (a document conflict or an income discrepancy), case level: key 10, detected 9, both 9, no extra. The one miss is LM-2026-00150 (employer mismatch with no flagged document to compare).

**Hardship, income and outcome** (the workflow's own inputs replace the answer-key inputs spec 002 used)
- Core cases (140): hardship class 140 of 140; status 134 of 134 where one could be given; income 119 of 119 where both the workflow and the key give one; decision agrees on **134 of 140**; option 104 of 104 where the workflow recommends one.
- The 6 disagreements are all imminent-default cases (S8): the rule files define no imminent-default test, so the workflow says CANNOT_DECIDE with the input named. Spec 002 scored 140 of 140 only because it was handed that input from the key.
- Disposition cases (S10 and S11, 20): all 20 declined as out of scope with no recommendation. These are not scored as approvals or denials.
- Free-text hardship classification by the real model (10 letters): valid 10 of 10, agrees with the key 5 of 10. Not used when a code exists.

**Compliance clock versus the key**
- Acknowledgment due date: 160 of 160 exact (5 business days, weekends only). Incomplete-notice required: 160 of 160 agree. Sale protection: 15 of 15 agree.
- Evaluation due date: **14 of 139 exact**. The key's date is later than the computed one in the other 125 and earlier in none. The key's application-complete date has no visible basis, so the clock uses the latest required document's received date and errs early.

**Checker**
- A figure changed after the engine ran is disputed by name, the draft is left byte for byte as it was, the dispute is a flag the reviewer must acknowledge. With real llama3.2 as the checker model on the clean case: all deterministic checks pass and the model judges the letter consistent. One case, one run; the model's opinion is advisory.

**API**
- Contract tests cover every endpoint, every documented error code, the 404 identity of unknown and held-out cases on all nine endpoints, response shapes, and that a refused request changes nothing but adds one REFUSAL entry. A real `uvicorn` server was also exercised with curl (submit, get, refused decision, decision, replay, unknown case).
- Differences between the contract and the app are recorded in `contracts/api.md` and `contracts/openapi.json`.

## Phase 12 clean-state run, 2026-11-06
Run from a clean state: `.venv` and `data/built` deleted, `uv venv`, pinned requirements and the package reinstalled, spec 001 loader run (without `--strict`: strict mode refuses because the data contract has not been reviewed by a person, spec 001 task T036, still open), then `pytest tests -q`.
- **583 passed, 0 failed.** That includes 4 tests marked `model` that ran against the local Ollama (qwen2.5:7b main, llama3.2 checker).
- Without Ollama (the URL pointed at a dead port): the 4 model tests are **skipped**, not passed; the other 579 pass.
- Real-model timing, submit to first pause, on the demo set (one run, this machine): clean 1.35 s, denial 1.85 s, missing-document 1.2 s, conflict 1.7 s (the stale and illegible cases reuse a case already run, so their near-zero times are not measurements). The models are used for only a few short calls per case, which is why the times are small.
- Demo script `scripts/demo_case.py`: a clean case reaches FINAL after one named reviewer; a denial needs two different names (the same person with a different spacing is refused); replay from the log matches for both.

## Not done, and caveats
- **T074** (the five real embedded-instruction cases, all held out) was not run: it waits for your go-ahead. The detector pattern list was written after those sentences were seen, so even a pass would not prove it handles an unseen phrasing.
- **T075, T076, T077** need a person: confirm the request shapes, approve the FR-003 amendment, review the thresholds and the pattern list.
- Rule values are illustrative and unverified; every figure carries `unverified: true`.
- Model quality is weak for free-text classification (5 of 10 and 5 of 15 against the key) and uneven for instruction detection (qwen2.5:7b flagged 2 of 3 spike sentences, llama3.2 0 of 3); the design does not depend on the model for anything that matters.
- Outcome parity across cohorts (constitution IV) is not part of this feature.
- Not tested: concurrent requests from separate processes, a very large number of cases, a real person using the API.
