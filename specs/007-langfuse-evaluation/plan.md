# Implementation Plan: Agent Evaluation with Self-Hosted Langfuse

**Branch**: `feature/ysk/agent-only` (spec directory `007-langfuse-evaluation`; a separate branch is the owner's choice) | **Date**: 2026-12-12 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-langfuse-evaluation/spec.md`

## Summary

Add a local evaluation workbench: a self-hosted Langfuse started with Podman, a tracing observer that turns the audit layer's existing events into one Langfuse trace per case run (off by default, never on the case's critical path), and an evaluation script that loads a fixed sample of six development cases as a Langfuse dataset, runs them through the real workflow under a unique label in a few minutes, and records deterministic per-case scores against the answer key. Comparison between runs uses Langfuse's own dataset-run view. Held-out cases cannot reach Langfuse: the runtime already refuses them outside evaluation mode, tracing is forced off in evaluation mode, and the dataset is built only from development rows.

The design hangs tracing on the audit wrapper (`audit/wrap.py`) rather than on the agent loop, so every traced call is a call the audit log also records, the hot path gains one guarded function call per event, and the audit log stays the record of truth.

## Technical Context

**Language/Version**: Python 3.14.7 (project venv). Langfuse Python client **5.3.0** verified to install and import on it (research R1).

**Primary Dependencies**: existing stack (FastAPI, LangGraph, official `mcp`, Ollama client) plus `langfuse==5.3.0` (brings OpenTelemetry API/SDK and OTLP HTTP exporter). Langfuse server: upstream v4 images, pinned to an exact tag at least two weeks old (research R2).

**Storage**: unchanged SQLite stores. Langfuse keeps its own data in its containers (Postgres, ClickHouse, Redis, MinIO volumes) on the same machine.

**Testing**: pytest. Tests use an in-memory span exporter passed to the Langfuse client and scripted agents, so they need neither the Langfuse server nor a model (research R6).

**Target Platform**: the developer's macOS machine; Langfuse in Podman 6 (`podman compose` with the `docker-compose` binary Podman Desktop installed). Podman machine verified at 4 CPUs, 8 GiB, running (2026-12-12).

**Project Type**: existing single project (Python package + scripts + web app); this feature adds a module, a script and a compose file.

**Performance Goals**: tracing adds no more than 2 s to a case with the workbench down (FR-003, SC-003); measured 51 spans plus client start in 0.41 s and a failed flush in 0.91 s against a closed port (research R3). No flush happens on a case's path.

**Constraints**: nothing leaves the machine (all Langfuse ports bound to 127.0.0.1, Langfuse telemetry off); held-out cases never reach Langfuse; withheld text masked out of traces; runtime still cannot open the answer key.

**Scale/Scope**: a fixed sample of six development cases per run (research R10), covering all three investors, approval, denial and an incomplete package, and four answer-key flags. Target under 10 minutes per run (SC-007). Estimate 3 to 6 minutes, from one case reaching review in about 35 s in spec 006 (one case, not a rate). No full 160-case run.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design (below).*

| Principle | Check | Result |
|---|---|---|
| I. Human decides | Langfuse and the evaluation script cannot approve, deny, finalize or send. Evaluation runs stop at review like any other run; nobody decides them. | Pass |
| II. Rules are data, code does math | Scorers are code; no model scores. Rules and calculators are untouched. | Pass |
| III. Documents are data | Underscore keys (untrusted text, bulky engine output) are masked out of every span before export (R5). | Pass |
| IV. Synthetic data, fair treatment | Only synthetic development cases are uploaded; nothing new about borrowers is collected. | Pass |
| V. Auditable | Tracing reads the audit layer's events and never writes, reorders or removes an audit entry; replay does not trace and does not need Langfuse. | Pass |
| VI. Tested against the answer key; held-out never used; no unrun claims | Only `development_answers()` feeds the dataset; tracing is off in evaluation mode (the only mode in which held-out cases run); held-out scoring stays in the existing local `score_held_out`. The development scores are consistency figures, because the rules were set on these same cases (as `tests/integration/test_hardship_dev.py` already says). | Pass |
| VII. Keep it simple | New library (`langfuse`) and a new local multi-container service. Permitted by the v1.3.0 amendment (2026-12-12), which names the self-hosted Langfuse workbench; also justified below. | Pass |
| Technical Constraints: local only, settings from env file | Langfuse runs locally; address and keys come from `.env`; the compose file's secrets come from a git-ignored env file. | Pass |

**Re-check after Phase 1 design**: unchanged. The design adds no write path to any store and no model scoring. Held-out cases have three independent guards (research R7). Withheld text is masked before export (R5). Traces are built from the audit layer's own events (R4), so they cannot claim a call the audit log does not hold. Principle VII was settled by the v1.3.0 amendment.

**Principle VII (decided)**: the owner chose to amend; the text below is what v1.3.0 adopted. Original recommendation: amend the constitution to v1.3.0 the same way as for MCP: add to Principle VII bullet 3 "A local, self-hosted evaluation workbench (Langfuse) is permitted for developers; it is off the case path, holds development cases only, and is never the audit record", and add a Technical Constraints line for it. The plan can proceed on the justification alone; the owner decides whether to amend (spec, Constitution Check).

## Project Structure

### Documentation (this feature)

```text
specs/007-langfuse-evaluation/
├── plan.md              # this file
├── research.md          # Phase 0: decisions R1-R9
├── data-model.md        # Phase 1: dataset item, run, scores, trace shape
├── quickstart.md        # Phase 1: start Langfuse, switch tracing on, load, run, compare
├── contracts/
│   ├── settings.md      # .env keys and the Langfuse compose env file
│   ├── eval-cli.md      # scripts/eval_langfuse.py commands, outputs, exit codes
│   └── trace-shape.md   # what one case trace contains and what it never contains
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
src/loss_mit/
├── tracing/                     # NEW: optional, off by default
│   ├── __init__.py              # get_tracer(): a no-op unless LOSS_MIT_TRACING=on and evaluation mode is off
│   ├── observer.py              # receives audit-layer events, builds spans, never raises
│   └── mask.py                  # removes underscore keys and caps sizes before export
├── audit/wrap.py                # CHANGED: calls the observer at node start/end, call start/end, events (guarded)
├── graph/service.py             # CHANGED: one trace per (case, run); shutdown flush with a timeout
├── evaluation/
│   ├── answer_key_repository.py # unchanged (development_answers, score_held_out)
│   └── scorers.py               # NEW: pure functions, record + answer row -> scores
config/
└── evaluation.yaml              # NEW: the six sample case ids, answer-key flag -> case-record flag map, reviewed_by/on
scripts/
└── eval_langfuse.py             # NEW: dataset | run --label | status
deploy/langfuse/
├── compose.yml                  # NEW: upstream compose, trimmed and localhost-bound, pinned tags
└── .env.example                 # NEW: secrets template; the real .env is git-ignored
tests/
├── unit/test_scorers.py         # NEW
├── unit/test_tracing_mask.py    # NEW
└── integration/test_tracing.py  # NEW: off by default, outage, nesting vs audit log, held-out never traced
docs/
├── RUNNING.md                   # CHANGED: evaluation workbench section
└── evaluation.md                # NEW: how to read and compare runs; what the scores mean
```

**Structure Decision**: keep the single-project layout. Tracing is its own package so it can be absent; the runtime imports `langfuse` only when tracing is switched on. The evaluation script lives in `scripts/` next to `agent_report.py` and reuses its way of running cases (temporary workflow directory, in-process tool server, `submit_with_attack(..., None)`).

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| New local service: Langfuse (web, worker, Postgres, ClickHouse, Redis, MinIO) in Podman | Owner requires repeatable, case-by-case comparison of agent runs with a UI (spec WHY). | Extending `agent_report.py` with a per-case diff gives no trace view and no run browser; hosted LangSmith or Langfuse sends data off the machine. |
| New library: `langfuse` (and OpenTelemetry) | The supported client for traces, datasets, dataset runs and scores. | Calling Langfuse's HTTP API by hand would re-implement batching, retries and the OTLP format. |
| New config file `config/evaluation.yaml` | The answer key's flag names differ from the case record's finding and scope-flag names; the map must be data that a person reviews (Principle II). | Hard-coding the map hides a judgement in code. |
