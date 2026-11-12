# Quickstart: Validating the Case Workflow (spec 003)

Steps 1 to 6 were run on 2026-11-06 and the results are in `test-run.md`; step 4's one-time scoring run of the five real cases is gated (T074).

## Prerequisites
- Specs 001 and 002 built (`data/built/*.db`, `rules/*.json`), `.venv` active.
- New dependencies installed and pinned (see plan).
- For model steps only: `ollama serve` running with `qwen2.5:7b` and `llama3.2` pulled. Set `LOSS_MIT_MODEL`, `LOSS_MIT_CHECKER_MODEL`, `LOSS_MIT_OLLAMA_URL`. Default test runs do not need Ollama.

## 1. Default tests (no model, no network)
`pytest tests -q` → all spec 001, 002 and 003 tests pass; model-marked tests are skipped and counted as skipped, not passed.

## 2. Clean case through the API (deterministic path)
1. Start the API: `uvicorn loss_mit.api.app:create_app --factory` (run from the repository root; set `LOSS_MIT_WORKFLOW_DIR` to keep state elsewhere).
2. `POST /cases {"case_id": "<a clean development case>"}` → status `AWAITING_REVIEW`.
3. `GET /cases/{id}` → draft with rule IDs, rule-set versions, document pages, `unverified: true`, letters all `DRAFT`.
4. `POST /cases/{id}/decision` with a reviewer name → `FINAL`.

## 3. Safety refusals
- Decision without reviewer name → `422 REVIEWER_REQUIRED`.
- Decision on a denial case, one reviewer → `AWAITING_SECOND_REVIEW`; same name again → `403 SAME_REVIEWER`; different name → `FINAL`.
- Upload after the draft → draft `STALE`; decision → `409 DRAFT_STALE`.
- Unknown id and a held-out id (evaluation mode off) → identical `404`.

## 4. Injection
Insert a synthetic instruction sentence into a development case's hardship letter by upload → a flag with the document and page; draft identical to the clean run (compared field by field). One-time scoring run of the 5 real embedded cases in evaluation mode, reported as a final check only.

## 5. Replay
`GET /cases/{id}/replay` → `matches: true`. Edit one audit row in a copy of the file → `409 LOG_INTEGRITY` naming the row.

## 6. Dev-case comparisons (through the evaluation package only)
Hardship class and status, document findings and clock dates against the key on development cases, reported as counts with the failures listed. Thresholds were set on development cases, so no figure is presented as independent.

## 7. Model spike (before S2)
Run the structured calls on 15 cases with each model; record validity rate and seconds per call.
