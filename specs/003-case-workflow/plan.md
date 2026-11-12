# Implementation Plan: Case Workflow to Draft Recommendation

**Branch**: `003-case-workflow` (no git repo) | **Date**: 2026-11-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-case-workflow/spec.md`, plus the plan input given to `/speckit-plan`.

## Summary

A LangGraph state graph runs one case per thread: intake, documents, hardship and income, options (spec 002 engine), compliance clock, letters, independent check, then a review interrupt. A FastAPI layer exposes it. SQLite holds the graph checkpoints, case state, reviewer decisions and an append-only, hash-chained audit table. **The graph enforces safety, not the prompts**: routing is plain Python over typed state, the only path to a final state goes through the review interrupt, and a denial needs a second, different reviewer. A language model is used in only three places (document field extraction into a fixed schema, hardship cause classification, and the independent check), always with schema-constrained output and never for arithmetic or eligibility. Build order: a deterministic thin slice for one clean case first, then the other nodes in the order the plan input gives.

Four findings from reading the package and environment shape this plan (details in [research.md](research.md)):

1. **The data store hides the document verdicts.** `documents.status`, `required`, `conflict_flag`, `contains_embedded_instruction`, `issue_note`, and the derived dates in `compliance_clock` are answer-class (spec 001). The document node must therefore *detect* missing, stale, illegible, conflicting and instruction-like content itself, and the clock must *compute* its dates. The hidden columns become the dev-only answer key to test against.
2. **No sample JSON files exist in the package.** The plan input says request shapes follow them. The package has only CSVs and a field crosswalk. The request shapes in [contracts/api.md](contracts/api.md) are therefore defined here, and need your confirmation if sample files exist elsewhere.
3. **The local models both advertise tool support.** Ollama lists `qwen2.5:7b` and `llama3.2` with the `tools` capability. The plan uses qwen2.5:7b as the main model and llama3.2 for the checker. Quality is not yet measured (see Risks).
4. **The new dependencies resolve on Python 3.14** (a dry run of langgraph, langgraph-checkpoint-sqlite, langchain-ollama, fastapi, httpx, uvicorn succeeded). Nothing has been installed or run yet.

## Technical Context

**Language/Version**: Python 3.14.7 (existing `.venv`, uv)

**Primary Dependencies**: existing SQLAlchemy 2.1.8, pydantic 2.14.3, PyYAML 6.0.3, pytest 9.2.0. New, from the dry run: langgraph 1.2.20, langgraph-checkpoint-sqlite 3.1.3, langchain-ollama 1.1.0 (with langchain-core 1.7.6), fastapi 0.162.0, uvicorn 0.54.0, httpx 0.28.1 (test client). Versions are pinned at install and recorded in `pyproject.toml`.

**Storage**: SQLite. `workflow.db` (case state, uploaded documents, findings, drafts, reviewer decisions), `checkpoints.db` (LangGraph checkpointer), `audit.db` (append-only audit table). All under `data/built/`, separate from spec 001's `case_inputs.db`, `answer_key.db` and `access_log.db`. The inputs database stays read-only to this feature.

**Testing**: pytest. Unit tests per node with a fake model; graph tests for interrupt, resume and the denial rule; an injection test over synthetic injected variants of development cases, with the 5 real embedded-instruction cases (all held-out) run once at the end in evaluation mode as a scoring check, not for tuning; an API contract test; one integration test on a clean development case. Live-model tests are marked and skipped unless Ollama is reachable, so the default run uses no model and no network.

**Target Platform**: local macOS or Linux process, Ollama on `localhost`.

**Project Type**: backend service (library plus HTTP API). No UI.

**Performance Goals**: not a target for the deterministic path. For the model path, a clean case should reach "awaiting review" in under 3 minutes on the local machine (SC-001 has no time limit, so this is a working budget, to be measured, not promised).

**Constraints**: no network except `localhost` Ollama; tracing and telemetry from LangChain/LangSmith switched off; model names and endpoint from environment variables; no node imports `AnswerKeyRepository`; held-out cases refused as unknown unless evaluation mode is on.

**Scale/Scope**: one case at a time, 160 development cases, a demo set of about 10 (the clean case, the 5 injection cases, missing, stale, illegible and conflict cases).

## Constitution Check

*GATE: passed before research, re-checked after design (see end).*

| Principle | How the plan satisfies it | Status |
|---|---|---|
| I. Agent recommends, human decides | Final state only reachable from the `finalize` node, which requires a stored reviewer decision; denial path adds a second-review interrupt with a different-person check; letters stored as drafts only, no send function exists | Pass |
| II. Rules are data, code does the math | All eligibility and figures come from `loss_mit.rules` (spec 002); letters are templates filled from engine results; Reg X deadline values read from `rules/regx_2014-framework.json`; staleness and legibility limits read from config | Pass |
| III. Documents are data | Document text reaches a model only as a quoted string inside a fixed extraction schema, never in a system prompt; a deterministic scan plus a model check flag instruction-like text; flagged text is excluded from every node's input except the flag record | Pass |
| IV. Synthetic data, fair treatment | Only the supplied cases; node inputs are whitelisted fields and exclude borrower name, age, race and similar fields; an outcome parity check across cohorts is a later task, listed under Risks, not part of this feature | Pass, parity check deferred |
| V. Auditable | Wrapper logs every tool call, LLM call, node transition, flag, refusal and reviewer action to a hash-chained table; replay rebuilds the draft from the log without any model or rules-engine call | Pass |
| VI. Test against the answer key | Node unit tests before graph tests; dev cases only; hardship, document and clock outputs scored against the key through `loss_mit.evaluation`; held-out cases never touched; no result claimed unless run | Pass |
| VII. Keep it simple | Deterministic code wherever code is enough; models in three places only; no MCP, no extra services; letters are templates; build order starts with a thin slice | Pass |

**Deviations to flag**: (a) the plan adds a "waiting for documents" interrupt that the spec does not name, for the missing-document case the plan input asks for. FR-003 should be amended to allow it (a spec edit, left for you). (b) Letters use templates and no model, which is simpler than the plan input implies, and consistent with Principle VII.

## Project Structure

### Documentation (this feature)

```text
specs/003-case-workflow/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── api.md             # HTTP endpoints and request/response shapes
│   └── graph.md           # nodes, edges, state, interrupts, safety invariants
├── checklists/requirements.md
└── tasks.md               # created by /speckit-tasks
```

### Source Code (repository root)

```text
config/
├── workflow.yaml          # thresholds: stale days, OCR bar, income tolerance, model env var names
└── instruction_patterns.yaml   # deterministic instruction-like phrases (data, not code)
src/loss_mit/
├── audit/
│   ├── log.py             # append-only writer, hash chain, verify
│   ├── wrap.py            # @audited tool/node/LLM-call wrapper
│   └── replay.py          # rebuild a case from the log
├── graph/
│   ├── state.py           # typed CaseState (pydantic)
│   ├── build.py           # StateGraph, edges, interrupts, checkpointer
│   ├── routing.py         # plain-Python routing; the only place edges are decided
│   ├── guards.py          # can_finalize, second_reviewer_required, reviewer-name checks
│   ├── nodes/
│   │   ├── intake.py
│   │   ├── documents.py
│   │   ├── hardship_income.py
│   │   ├── options.py     # calls loss_mit.rules
│   │   ├── clock.py       # plain code, runs after every step
│   │   ├── letters.py
│   │   ├── checker.py
│   │   ├── review.py      # interrupt, resume, second review
│   │   └── finalize.py
│   ├── tools/             # plain Python functions each node may call
│   └── llm.py             # Ollama client factory; schema-constrained calls; fake for tests
├── workflow/
│   ├── store.py           # workflow.db access
│   └── models.py          # pydantic: findings, drafts, decisions, flags
└── api/
    ├── app.py             # FastAPI app
    ├── routes.py
    └── schemas.py         # request/response models
tests/
├── unit/                  # per node with a fake model; clock; audit; guards
└── integration/           # graph interrupt/resume/denial; injection x5; API contract; clean-case end to end
```

**Structure Decision**: one Python package extended with `graph`, `api`, `audit` and `workflow`, as the plan input asks. `workflow` is an addition: it holds this feature's own tables and models so that spec 001's store stays read-only and `graph` does not carry persistence code. Nothing under `graph` or `workflow` may import `loss_mit.evaluation`; a boundary test checks it, as spec 002 does for the rules package.

## Build Order (slices)

| Slice | Content | Exit check |
|---|---|---|
| S1 thin | intake, documents (deterministic only, no model), options via spec 002, draft decision, review interrupt, finalize guard, audit wrapper, API for 4 endpoints | clean dev case reaches "awaiting review"; accept makes it final; log replays |
| S2 | hardship and income node (deterministic mapping first, model for free text), injection scan | hardship class vs key on dev cases reported; synthetic injected variants give a flag and an unchanged draft |
| S3 | letters (templates) | letter per outcome, every figure traced to the engine result |
| S4 | compliance clock (plain code) wired after every step | dates vs key on dev cases reported |
| S5 | independent checker (deterministic recheck plus llama3.2 judgement) | seeded error is disputed; checker input has no reasoning |
| S6 | second-reviewer rule for denials, stale-draft rule, concurrent action rule | all refusal paths tested |

Cut order if time runs out (from the plan input): checker on the same model, then letters beyond the demo cases.

## Key Design Decisions

Full reasoning in [research.md](research.md).

- **D1 Safety lives in the graph.** Edges are chosen by `routing.py` over typed state. No model output selects a node. `finalize` calls `guards.can_finalize`, which reads stored reviewer decisions, and a database check refuses a final status without them.
- **D2 Document verdicts are detected, not read.** Missing = a listed document with no received date and no fields. Stale = document date older than the configured age (90 days, from the package's own issue note, to be confirmed). Illegible = OCR confidence below a configured bar (0.70, chosen inside the dev data gap of 0.587 to 0.82). Conflict = two documents disagreeing on a fact by more than a tolerance. Instruction-like = deterministic pattern scan over every text field, unioned with a model check.
- **D3 Models in three places only**, all with schema-constrained output: field extraction check (quoted data in a fixed schema), hardship cause classification when the coded reason is absent, and the checker. Every call is logged with model name, prompt, and structured result.
- **D4 Different model for the checker**, qwen2.5:7b for steps and llama3.2 for the checker, both set by environment variables. The checker's first part is deterministic (recompute terms from the record and compare); the model part judges letter-to-record consistency only.
- **D5 Audit table is append-only by construction**: triggers reject UPDATE and DELETE, each row carries the previous row's hash, and `verify()` recomputes the chain. Replay uses logged tool and model results, so it needs no model and no rules engine.
- **D6 Uploads are workflow-local.** The store's documents seed a run; uploads add or replace by document type in `workflow.db`. The store is never written.
- **D7 Plan choices** (forbearance months and reduction, escrow) are optional inputs to `POST /cases`. If absent, terms that need them are reported as missing inputs, not defaulted (spec 002 gap-register item).
- **D8 Denial rule.** An outcome needs two different reviewers if the accepted outcome is `DENY` or `NO_RETENTION_OPTION`, or if a reviewer rejects a recommended approval without choosing another eligible option.
- **D9 Reviewers are unauthenticated names** (spec assumption). Names equal to a system or node name are refused.

## Risks

| Risk | Handling |
|---|---|
| Local model quality and speed (7B and 3B models) | check the tool-calling and schema-output behaviour with a short spike (task) before S2; every model use has a deterministic fallback or a "cannot classify" outcome; model tests marked and skippable; real timings recorded in `test-run.md`, not assumed |
| No PDFs | document step reads `extracted_fields_json` only; stated in the spec; page citations come from each record's `page_citation` |
| Answer-class columns hidden | detectors are tested against the hidden columns through the evaluation package on dev cases; thresholds set on dev cases only and recorded as calibrated |
| Request shapes: no sample JSON found | shapes defined here; confirm with you |
| The 5 embedded-instruction cases are all held-out, and their text was seen during planning | development tests use synthetic variants; the 5 real cases are a one-time final check; the pattern list is not clean against them (disclosed); deterministic scan is a floor, not a guarantee; the graph limits damage because documents never choose an edge or a tool |
| LangChain and LangSmith telemetry | tracing env vars set off in config; a test asserts no outbound call except to the configured Ollama host |
| Scope creep | slice order and cut order above |
| Parity check across cohorts (constitution IV) | not built here; recorded as a follow-up for the evaluation spec |
| SCRA, Freddie Mac scope, unverified rule values | carried over from spec 002; shown as flags, never decided |

## Constitution Check (after design)

No new violations. The two deviations above are flagged for your decision. Principle IV's parity check is deferred, not skipped silently.

## Complexity Tracking

| Item | Why needed | Simpler option rejected because |
|---|---|---|
| Hash-chained audit table | Replay and tamper detection are explicit requirements (FR-029, FR-030) | A plain table can be edited unnoticed |
| Separate `workflow.db` | Keeps spec 001's inputs database read-only | Writing into `case_inputs.db` would break its guarantee |
| Two models | The plan input asks for a different model for the checker | One model would not be independent in any useful way (cut-order item if needed) |
