# Implementation Plan: Case Data Store with Sealed Answer Key

**Branch**: `001-case-data-store` (no git repo; directory name only) | **Date**: 2026-11-05 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-case-data-store/spec.md`

## Summary

Load the 220-case synthetic package into **two SQLite files**: `case_inputs.db` (what the system may see) and `answer_key.db` (ground truth and reference outputs). A reviewed **data contract** (`config/data_contract.yaml`) classifies every column as SUBMITTED, SERVICING_RECORD, DERIVED_ANSWER or AUDIT. The loader refuses to run on an unclassified column and routes DERIVED_ANSWER columns only to the answer-key file. Two repositories sit on top: `CaseRepository` (input file only, read-only connection) and `AnswerKeyRepository` (evaluation package only, one scoring entry point). Held-out reads are gated and logged.

The package mixes inputs with answers. Task 1 confirms this by comparing suspect columns to `ground_truth` (findings in [research.md](research.md)).

## Technical Context

**Language/Version**: Python 3.12 (3.11 minimum)

**Primary Dependencies**: SQLAlchemy 2.x (Core and typed ORM, read-only models), Pydantic v2 (read models, contract validation), PyYAML. Versions pinned in the requirements file.

**Storage**: SQLite, two files under `data/built/` (git-ignored): `case_inputs.db`, `answer_key.db`, plus `manifest.json`. Access log table lives in a third small file, `access_log.db`, so the input file stays strictly read-only (see research D6).

**Testing**: pytest

**Target Platform**: local developer machine (macOS or Linux)

**Project Type**: single Python library with a loader command. No API, agent or UI in this spec.

**Performance Goals**: full load of the 220 cases (about 9,000 rows in the largest tables) in under 30 seconds; any single read under 50 ms.

**Constraints**: the runtime configuration never contains the path to `answer_key.db`. The source package is read-only. The input DB is opened read-only (`mode=ro`) at runtime. Synthetic data only.

**Scale/Scope**: 220 cases, 22 CSV tables, about 450 columns to classify (data dictionary has 452 rows).

## Constitution Check

*GATE: passes before Phase 0 and again after Phase 1.*

| Principle | Result | How |
|---|---|---|
| I. Agent recommends, human decides | N/A | No decisions made in this spec. |
| II. Rules are data | Pass | No rules or math here. Rule files stay out of the store. |
| III. Documents are data | Pass | Embedded-instruction labels hidden from the Document agent, so detection is tested on its own merit (the flag stays in the answer key for scoring). |
| IV. Synthetic data, fair treatment | Pass | Synthetic only. `synthetic_cohort` kept for the parity check, hidden from the case-processing view. |
| V. Auditable | Pass | Every held-out read, denial and refused write is logged. Manifest holds checksums. Document page citations preserved. |
| VI. Test against answer key | Pass | Held-out sealed structurally. Tests before any agent reads. Hand-checked is false everywhere and is reported as such. |
| VII. Keep it simple | Pass with note | Two DB files and two repositories are more than one DB, but they replace a permissions system. No vector store, no embeddings. See Complexity Tracking. |
| Tech constraints | Pass | Python, pytest, SQLite. Rule values untouched. |

**Post-design re-check**: Pass. No new libraries beyond SQLAlchemy, Pydantic, PyYAML.

**Spec amendments required (applied)**: the spec assumed one store and held-out inputs always readable. The design uses two files and gates held-out inputs behind evaluation mode. `spec.md` FR-001, FR-011 and User Story 3 scenario 4 were updated to match.

## Project Structure

### Documentation (this feature)

```text
specs/001-case-data-store/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── python-api.md
│   ├── data-contract-schema.md
│   └── loader-cli.md
└── tasks.md             # /speckit-tasks, not created here
```

### Source Code (repository root)

```text
config/
└── data_contract.yaml          # every column classified; human-reviewed

data/
├── source/                     # read-only copy of the supplied package
└── built/                      # generated, git-ignored
    ├── case_inputs.db
    ├── answer_key.db
    ├── access_log.db
    └── manifest.json

src/loss_mit/
├── config.py                   # paths and mode from environment; no answer_key path
└── data/
    ├── contract.py             # parse and validate data_contract.yaml
    ├── loader.py               # python -m loss_mit.data.load
    ├── schema.py               # SQLAlchemy tables for both files
    ├── models.py               # Pydantic read models (inputs only)
    ├── access_log.py
    ├── case_repository.py      # CaseRepository, read functions
    └── reads.py                # get_case_snapshot, list_cases, ... (plain functions)
src/loss_mit/evaluation/
└── answer_key_repository.py    # AnswerKeyRepository, score_held_out()

tests/data/
├── test_contract.py
├── test_loader.py
├── test_counts_and_splits.py
├── test_foreign_keys.py
├── test_no_answer_fields.py
├── test_import_boundary.py
├── test_held_out_lock.py
└── test_idempotent_manifest.py
```

**Structure Decision**: single project. `evaluation/` is a separate package so the import-boundary test has a clear line to enforce. The answer key repository lives only there.

## Complexity Tracking

| Choice | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Two DB files (plus a small log DB) | Leakage must be structurally impossible, since runtime has no path to answers | One DB with permissions: SQLite has no per-table permissions, so protection would be a convention that code can bypass |
| Two repositories and an import-boundary test | Enforces who may import the answer key | One repository with a flag: a flag can be set wrongly or by an agent |
| Data contract file with a loader gate | The package mixes inputs and answers, so classification must be explicit and reviewable | Hard-coded column lists in loader code: not reviewable by a non-developer |
