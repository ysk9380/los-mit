---

description: "Task list for Case Data Store with Sealed Answer Key"
---

# Tasks: Case Data Store with Sealed Answer Key

**Input**: `specs/001-case-data-store/` (plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md)

**Prerequisites**: plan.md, spec.md. Source package at `../ProjectSpace/LossMit_Synthetic_Test_Data/` (copy to `data/source/` in T005).

**Tests**: Included. The constitution (Principle VI) and the plan require tests, and the plan lists them.

**Format**: `- [ ] T### [P?] [US?] Description with file path`. [P] = different files, no dependency on an unfinished task.

## Phase 1: Setup

- [X] T001 Create the project skeleton from plan.md: `src/loss_mit/__init__.py`, `src/loss_mit/data/__init__.py`, `src/loss_mit/evaluation/__init__.py`, `tests/data/__init__.py`, `config/`, `data/built/`
- [X] T002 Create `pyproject.toml` (package `loss_mit`, src layout) and a pinned `requirements.txt` with SQLAlchemy 2.x, pydantic v2, PyYAML, pytest. Pin exact versions.
- [X] T003 [P] Create `.gitignore` containing `data/built/`, `.venv/`, `__pycache__/`
- [X] T004 [P] Create `src/loss_mit/config.py`: read evaluation mode and the built-data folder from environment variables. It MUST NOT contain, read, or accept any path to `answer_key.db`. Default evaluation mode is off.
- [X] T005 Copy the package's `canonical/csv` folder into `data/source/` (the source package is never edited) and mark the copy read-only. Record the source path in `data/source/README.md`.

**Checkpoint**: `pip install -r requirements.txt` works and `import loss_mit` succeeds.

## Phase 2: Foundational (blocks all stories)

**CRITICAL**: no user story starts until the contract is confirmed and gates the loader.

- [X] T006 Write `scripts/confirm_columns.py` that compares each suspect column with `ground_truth.csv` and prints match counts. Suspects: cases.hardship_type, cases.flags, applications.hardship_type, applications.hardship_status, loans.investor_reporting_action_code, loans.delinquency_reason_code, plus loans.metro2_*, loans.hud_*, documents.status vs injection_test, compliance_clock computed flags. Save output to `specs/001-case-data-store/column-confirmation.md`. Already confirmed in planning at 220/220 for the first six. Do not guess the rest.
- [X] T007 Generate a draft `config/data_contract.yaml` from `data/source/_data_dictionary.csv` with every `table.column` present once, using the schema in contracts/data-contract-schema.md. Apply the classifications from data-model.md and column-confirmation.md. Put a `note` on every DERIVED_ANSWER column. Leave `reviewed_by: null`.
- [X] T008 Implement `src/loss_mit/data/contract.py`: parse the YAML into Pydantic models; validate that every dictionary column and CSV header is classified exactly once, no unknown columns, and a DERIVED_ANSWER or AUDIT column is never placed in `inputs`; support `row_filter` and strict mode (fail if `reviewed_by` is null).
- [X] T009 [P] Write `tests/data/test_contract.py`: every column in the dictionary is classified; an unclassified column makes the loader gate fail with exit code 2 naming the column; a DERIVED_ANSWER column marked `inputs` is rejected; strict mode fails while `reviewed_by` is null.
- [X] T010 Implement `src/loss_mit/data/schema.py`: SQLAlchemy table definitions for `case_inputs.db` and `answer_key.db` built from the contract (visible columns only in inputs; hidden columns in `<table>_hidden` tables; `missing_documents` and `cohorts` in the answer key), with foreign keys per the Relationships section of data-model.md.
- [X] T011 [P] Implement `src/loss_mit/data/access_log.py`: append-only `access_log.db` with `access_log(id, ts, caller, action, case_ref, allowed, reason)`. Held-out denial entries store a hash of the case id. No function accepts answer values.

**Checkpoint**: T009 passes. A person can read `column-confirmation.md` and the draft contract.

## Phase 3: User Story 1 - Load the synthetic package (Priority: P1) MVP

**Goal**: one command builds both databases and a manifest from the source package.

**Independent Test**: build on an empty folder; counts match the source; build twice gives identical manifests.

### Tests for User Story 1

- [X] T012 [P] [US1] `tests/data/test_counts_and_splits.py`: cases 220, ground_truth 220, loans 220; split 160 DEVELOPMENT and 60 HOLDOUT; 140 development with scenario S1-S9 and 20 with S10-S11; documents in inputs 1,674 and `missing_documents` 58; every case has exactly one ground_truth row.
- [X] T013 [P] [US1] `tests/data/test_foreign_keys.py`: with `PRAGMA foreign_key_check` clean in each file, and the case_id sets of `case_inputs.db` and `answer_key.db` equal.
- [X] T014 [P] [US1] `tests/data/test_idempotent_manifest.py`: load twice into temp folders; `manifest.json` byte-identical; no duplicate rows.
- [X] T015 [P] [US1] `tests/data/test_loader.py`: a source folder with a missing file, a missing column, a case without an answer-key row, or a split value other than DEVELOPMENT/HOLDOUT exits non-zero (2 for contract, 3 for source) and leaves an existing `data/built` unchanged.

### Implementation for User Story 1

- [X] T016 [US1] Implement `src/loss_mit/data/loader.py`: read CSVs from `--source`, apply the contract (routing columns and `row_filter`), build both DBs into temp files, validate counts, foreign keys and splits (FR-004), then atomically rename into `data/built`. Store `verify_against_source` and `hand_checked` values unchanged (FR-014).
- [X] T017 [US1] Add `src/loss_mit/data/manifest.py` and write `data/built/manifest.json`: SHA-256 of source and built files, row counts per table per DB, contract version. No timestamps.
- [X] T018 [US1] Add the CLI entry in `src/loss_mit/data/load.py` (`python -m loss_mit.data.load --source <folder> [--out data/built] [--strict]`) with exit codes 0/2/3 and the printed load report from contracts/loader-cli.md (rows per table, split counts, excluded documents, manifest path).
- [X] T019 [US1] Run the loader against `data/source`, run T012-T015, and paste the real counts into `column-confirmation.md` notes. Report failures as they are.

**Checkpoint**: US1 works alone. `pytest tests/data -k "counts or foreign or idempotent or loader"` passes.

## Phase 4: User Story 2 - Read-only lookups (Priority: P1)

**Goal**: plain Python read functions that return typed models and cannot write.

**Independent Test**: look up a known case, compare with the source CSV, try every write path.

### Tests for User Story 2

- [X] T020 [P] [US2] `tests/data/test_no_answer_fields.py`: no field of any Pydantic read model is classified DERIVED_ANSWER or AUDIT in the contract; no returned object for `LM-2026-00001` carries hardship type, status labels, or document status.
- [X] T021 [P] [US2] `tests/data/test_reads.py`: for at least 10 development cases, loan, payments (due_date ascending), prior workouts, documents and application match the source CSV exactly; an unknown id raises `CaseNotFound`; a document with source status MISSING is absent from `get_documents`.
- [X] T022 [P] [US2] `tests/data/test_read_only.py`: insert, update, delete and DDL through the repository connection raise `ReadOnlyViolation`; the file checksum is unchanged; each attempt appears in `access_log.db`.

### Implementation for User Story 2

- [X] T023 [P] [US2] Implement `src/loss_mit/data/models.py`: Pydantic v2 read models from data-model.md (CaseSummary, LoanFacts, BorrowerFacts, ApplicationAsSubmitted, IncomeLine, PaymentRecord, PriorWorkout, DocumentRecord with parsed extracted fields and `page_citation`, ComplianceDates, CaseSnapshot). Generate fields from the contract's input columns only.
- [X] T024 [US2] Implement `src/loss_mit/data/case_repository.py`: `CaseRepository` opening `case_inputs.db` with SQLite `mode=ro`; no import of anything from `loss_mit.evaluation`; raise `ReadOnlyViolation` and log on write attempts; raise `CaseNotFound`.
- [X] T025 [US2] Implement `src/loss_mit/data/reads.py` with `get_case_snapshot`, `list_cases`, `get_loan`, `get_payment_history`, `get_prior_workouts`, `get_documents`, `get_application_as_submitted`, matching contracts/python-api.md. `list_cases` default split is DEVELOPMENT.
- [X] T026 [US2] Run T020-T022 and the quickstart step 3. Fix any visible label found.

**Checkpoint**: US1 and US2 work together. A clean case can be read end to end.

## Phase 5: User Story 3 - Seal the held-out answers (Priority: P1)

**Goal**: held-out answers and inputs are unreachable except through evaluation mode and one scoring entry point.

**Independent Test**: every non-evaluator path fails to produce a held-out answer; the scorer returns scores for all 60.

### Tests for User Story 3

- [X] T027 [P] [US3] `tests/data/test_import_boundary.py`: walk the AST of every module under `src/` outside `loss_mit/evaluation/`, plus `config.py`, and fail if any imports `AnswerKeyRepository` or opens `answer_key.db`; also assert `config.py` and environment loading never produce an `answer_key.db` path.
- [X] T028 [P] [US3] `tests/data/test_held_out_lock.py`: with evaluation mode off, a held-out case id gives `CaseNotFound` with text identical to an unknown id; `list_cases(split="HOLDOUT")` is denied; counts and error text contain no held-out value; each denial is in `access_log.db` with a hashed case ref; with mode on, the 60 inputs are readable and each read is logged.
- [X] T029 [P] [US3] `tests/data/test_answer_key_repository.py`: `development_answers()` returns 160; `score_held_out(results)` returns scores for 60 cases and never returns raw expected values; a grep of the log DB for any held-out expected value finds none.

### Implementation for User Story 3

- [X] T030 [US3] Add evaluation-mode gating and the identical-denial behaviour to `CaseRepository` in `src/loss_mit/data/case_repository.py`. Evaluation mode is read from process configuration only, never from an argument or request.
- [X] T031 [US3] Implement `src/loss_mit/evaluation/answer_key_repository.py` with `AnswerKeyRepository`, `development_answers(case_id=None)`, and `score_held_out(results)`. It compares decision, option and payment (within the case `terms_tolerance_usd`) and returns scores only. It takes the answer key path from an argument supplied by the scoring script, not from `config.py`.
- [X] T032 [US3] Implement the `cohorts` access only inside `src/loss_mit/evaluation/` for the parity check (a stub function `cohort_of(case_id)`), so `synthetic_cohort` never appears in the case view.
- [X] T033 [US3] Run T027-T029 and quickstart step 4. Report any leakage found.

**Checkpoint**: all three stories pass independently and together.

## Phase 6: Polish and Done checks

- [X] T034 [P] Run `pytest tests/data -q` from a clean checkout (fresh venv, delete `data/built`, rebuild with the loader) and record the real results in `specs/001-case-data-store/test-run.md`, including failures.
- [X] T035 [P] Write `docs/decisions.md` with the two recorded decisions: two DB files instead of one with permissions (leakage structurally impossible, not a convention), and no embeddings or vector store (lookups and rules only; development cases serve as tests and prompt examples). Add the limit that a local developer can still open the file or flip the mode.
- [ ] T036 Human review of `config/data_contract.yaml`: go through the open items in research.md (loans reporting/Metro2/HUD columns, compliance_clock computed flags, cases workflow columns, contact_history, documents.required, derived application figures). A person sets `reviewed_by` and `reviewed_on`. Not done until a person does it.
- [ ] T037 Confirm the assumption that `extracted_fields_json` is OCR-style output with the project owner, and note the answer in `research.md` D3.
- [X] T038 Update the specs checklist: tick the Definition of Done in the constitution (tests pass, audit log written, no answer in models) in `specs/001-case-data-store/test-run.md`.

## Dependencies and order

- Phase 1 then Phase 2, then stories. T006 -> T007 -> T008 -> T010.
- US1 (T016-T019) needs Phase 2. US2 needs US1 built data. US3 needs US2's repository (T024) and the answer key DB from US1.
- T036 (human review) is required before `--strict` passes; US work can proceed in non-strict mode.

## Parallel examples

- Phase 1: T003, T004 together.
- Phase 2: T009 and T011 together after T008.
- US1 tests: T012-T015 together (write first, expect failure until T016-T018).
- US2: T020-T023 together.
- US3 tests: T027-T029 together.
- Polish: T034, T035 together.

## Implementation strategy

- **MVP**: Phase 1, Phase 2, US1. This gives a verified, classified store. Stop and have the contract reviewed (T036) before building more.
- Then US2 (nothing else can read data without it), then US3 (needed before any held-out run).
- Tests are written first in each story and must fail before implementation.
