# Research: Agent Evaluation with Self-Hosted Langfuse

Facts marked **verified** were checked on this machine on 2026-12-12. Everything else is a decision or an assumption, and says so.

## R1. Langfuse Python client on Python 3.14

- **Decision**: pin `langfuse==5.3.0`.
- **Verified**: installed into a scratch venv built from the project's Python 3.14.7; it imports, and `Langfuse` exposes `create_dataset`, `create_dataset_item`, `get_dataset`, `run_experiment`, `create_score`, `start_as_current_observation`, `start_observation`, `create_trace_id`, `flush` and `shutdown`. It declares `Requires-Python >=3.11,<4.0` and pulls `opentelemetry-api/sdk/exporter-otlp-proto-http >=1.45`, `httpx`, `pydantic 2`, `backoff`, `wrapt`.
- **Not yet verified**: that 5.3.0 talks to the pinned server image without errors. Checked in the first implementation task with a running server.
- **Alternatives**: 3.x client (older API, would need a downgrade later); raw HTTP (rejected in plan).

## R2. Running Langfuse locally

- **Decision**: vendor upstream's `docker-compose.yml` as `deploy/langfuse/compose.yml`, run with `podman compose`.
  - Drop `langfuse-ai-gateway` (only for Langfuse's own model features, out of scope).
  - Bind every published port to `127.0.0.1` (upstream publishes web `3000` and MinIO `9090` on all interfaces).
  - Publish only what the developer needs: web on `127.0.0.1:3000`, MinIO on `127.0.0.1:9090`. Postgres, ClickHouse and Redis stay internal.
  - Set `TELEMETRY_ENABLED=false` (upstream default is `true`; that would send usage data out, against FR-017).
  - Replace every `# CHANGEME` default with a value from a git-ignored `deploy/langfuse/.env`; ship `.env.example`.
  - Use Langfuse's headless initialisation (`LANGFUSE_INIT_ORG_*`, `LANGFUSE_INIT_PROJECT_*`, `LANGFUSE_INIT_USER_*`) so the project and its API keys exist on first start and match `LOSS_MIT_LANGFUSE_PUBLIC_KEY` / `SECRET_KEY`.
  - Pin `LANGFUSE_IMAGE_TAG` to an exact 4.x release at least two weeks old (latest is v4.98.0, published 2026-12-11, too new to pin), and pin the other images to exact tags.
- **Verified**: upstream compose (fetched 2026-12-12) uses `langfuse/langfuse:4` and `langfuse-worker:4`, ClickHouse `26.3.62.3`, Redis 7, Postgres 17 and MinIO. `/usr/local/bin/docker-compose` exists (installed by Podman Desktop), so `podman compose` has a provider. None of ports 3000, 3030, 5432, 6379, 8123, 9000, 9090, 9091 is in use.
- **Verified**: the Podman machine `podman-machine-default` exists (libkrun, 5 CPUs, 3.725 GiB, 93 GiB disk) and is **stopped**.
- **Done by the owner and verified**: the Podman machine is now 4 CPUs, 8 GiB, running. Whether 8 GiB is enough for all six containers is checked on first start.
- **Alternatives**: Langfuse Cloud (off-machine, rejected); Arize Phoenix (lighter, single container, but the owner chose Langfuse); installing Docker Desktop (not needed with Podman).

## R3. A Langfuse outage must not affect a case

- **Verified**: with the client pointed at a closed port and `timeout=2`, creating 51 nested spans (including client start) took 0.41 s, and an explicit `flush()` failed in 0.91 s without raising. `shutdown()` returned at once.
- **Decision**:
  - The client exports in its background thread. Nothing on a case's path calls `flush`.
  - Flush only at the end of an evaluation run and at process shutdown, bounded by the client timeout (2 s).
  - Every observer callback is wrapped so that any exception is logged once as a warning and swallowed.
  - If the client cannot be created, tracing turns itself off for the process and logs why.
- **To measure in implementation (SC-003)**: a full scripted case with tracing on against a closed port, against the same case with tracing off. The difference must be under 2 s.

## R4. Where tracing hooks in

- **Decision**: an observer called from `audit/wrap.py`.
  - `node_scope.__enter__/__exit__` opens and closes a **workflow-step span**.
  - `_call` brackets the real call with start and end. `LLM_CALL` becomes a **generation** with the model name; `TOOL_CALL` becomes a **tool** span.
  - `log_event("AGENT_STEP", ...)` closes the previous **agent-step span** for that agent and opens the next. `AGENT_STOP`, the answer and node end close it.
  - The audit layer already sees every node, model call and tool call, so a trace cannot show a call the audit log does not have, and the nesting matches the log (Story 3 test).
- **Replay**: when `ctx.source` is set (replay mode) the observer does nothing.
- **One trace per case run**: the trace id is `create_trace_id(seed=f"{case_id}#{run_no}")`. Nodes that run in separate requests (before and after an interrupt, or a re-run) join the same trace.
- **Alternatives**: decorating the agent loop and MCP client directly (more places to change, and it could drift from the audit log); building traces afterwards from the audit log (no real durations, because audit entries carry one timestamp).

## R5. Keeping withheld text out of traces

- **Decision**: pass a `mask` function to the client.
  - It removes every key starting with `_` at any depth, the same rule `registry.model_view` applies before a model sees a tool result.
  - It caps any string at 2,000 characters and any list at 200 items, with a marker that it was cut.
- **Rule**: inputs and outputs are exported only after masking. Tool inputs are the bound `case_id`/`run_no` plus the model's arguments; outputs are the tool results.
- **Test**: a tool result with `_evidence` holding an injection sentence never appears in an exported span (in-memory exporter).

## R6. Testing without a server or a model

- **Verified**: `Langfuse(...)` accepts `span_exporter` and `tracer_provider`. Tests pass an OpenTelemetry `InMemorySpanExporter` and read the finished spans. No network is needed.
- **Decision**: tests use the existing scripted policies (`tests/fixtures/agent_scripts.py`) and `make_env`. The evaluation script's dataset and scoring code is tested with an in-memory fake of the few client methods it calls.

## R7. Held-out cases never reach Langfuse

- **Verified**: `CaseWorkflowService` refuses a case that `case_visible` rejects (`graph/service.py:62`). Held-out cases are visible only in evaluation mode (`LOSS_MIT_EVALUATION_MODE=on`, `data/case_repository.py:79`).
- **Decision**, three independent guards:
  1. `get_tracer()` returns the no-op tracer whenever evaluation mode is on.
  2. The dataset is built only from `AnswerKeyRepository.development_answers()`.
  3. The evaluation script refuses to start if evaluation mode is on.
- **Test**: the fourth focused check. With tracing on and evaluation mode on, a run sends nothing. The dataset builder never yields a `HOLDOUT` id.

## R8. Experiments, labels and scores

- **Decision**: use `run_experiment` with `data=dataset.items`, `run_name=<label>`, `max_concurrency=1` (one Ollama, one SQLite workflow directory), a task that runs one case, and item-level evaluators that return the scores. Run metadata: label, main and checker model, `config/agents.yaml` hash, rule-bundle versions, answer-key hash from `data/built/manifest.json`, the git commit.
- **Label uniqueness**: before starting, list the dataset's runs and refuse if the label exists.
- **Interrupted run**: scores are written per item as each finishes, so finished cases keep theirs. The run's metadata gets `status=incomplete` unless the loop finishes.
- **Fallback if `run_experiment` does not link our case trace to the dataset item** (to check in implementation): run the items in a plain loop and link each item's trace to the run through the dataset-run-items API. The scores and comparison view are the same.
- **Each case runs in a fresh temporary workflow directory**, as in `agent_report.py`, so evaluation never touches `var/`.

## R9. What is scored and how (FR-009, FR-010)

All scores are exact comparisons in `evaluation/scorers.py`, from the stored case record and one `ground_truth` row (fields verified in `answer_key.db`).

| Score | Type | Rule |
|---|---|---|
| `outcome_match` | boolean | `DECISION[draft.outcome] == expected_decision`, using the map in `tests/integration/test_hardship_dev.py` (`RECOMMENDED→APPROVE_RECOMMENDED`, `NO_RETENTION_OPTION→DENY`, `CANNOT_DECIDE→INCOMPLETE_NOTICE`). Disposition scenarios S10/S11 expect `OUT_OF_SCOPE` with no option. A case with no draft (agent stopped) scores false. |
| `option_match` | boolean, only where an option is expected | `draft.recommended_option == expected_option` |
| `figures_match` | boolean, only where a figure is expected | post-workout PITI (106 development cases) and P&I (53) within `terms_tolerance_usd`; the comment names any figure outside it |
| `findings_match` | boolean, plus `findings_unmapped` count | Set of expected flags, translated by `config/evaluation.yaml`, against the set present in the record. Proposed map, to be confirmed against the record in implementation and reviewed by a person: `CONTRADICTORY_DOCUMENTS→CONFLICT finding`, `FORECLOSURE_SALE_SCHEDULED→scope flag FORECLOSURE_SALE_SCHEDULED`, `DUAL_TRACKING_SALE_BLOCKED→DUAL_TRACKING_PROTECTION`, `SCRA_PROTECTED→SCRA_ACTIVE_DUTY`, `DISPOSITION_REFERRAL→DISPOSITION_REQUESTED`, `DENIAL_REQUIRES_SECOND_REVIEWER→the case requires a second reviewer`. `PRIOR_WORKOUT_ON_FILE` has no counterpart found yet: counted as unmapped, never guessed. |
| `agent.<NAME>.result` | categorical | `COMPLETED` or the stop reason (`UNSUPPORTED_CLAIM`, `STEP_LIMIT`, ...) |
| `agent.<NAME>.steps`, `agent.<NAME>.seconds` | numeric | from the stored agent run |

- **Why not more**: hardship class and status and income are already scored by `test_hardship_dev.py`. They could be added as further scores later, but the spec does not ask for them.
- **Incomplete-package case**: if a case pauses for documents, the runner follows the same step as `test_hardship_dev.py` (an intake clerk resumes it) before scoring.

## R10. A small fixed sample instead of a full run

- **Decision**: the owner does not need full runs. The dataset and every run use six development cases, listed in `config/evaluation.yaml`. The list was picked from the answer key by coverage, not at random, so that runs stay comparable:

| Case | Scenario | Investor | Expected | What it exercises |
|---|---|---|---|---|
| LM-2026-00001 | S1 temporary, resolved | FHA | approve, FHA standalone partial claim | figures (PITI) |
| LM-2026-00012 | S1 temporary, resolved | Freddie Mac | approve, repayment plan | `SCRA_PROTECTED` flag, figures |
| LM-2026-00067 | S3 permanent | Fannie Mae | deny | second reviewer, `DISPOSITION_REFERRAL` |
| LM-2026-00111 | S4 incomplete package | Fannie Mae | incomplete notice | document agent's missing-document path |
| LM-2026-00142 | S5 contradictory documents | FHA | approve, partial claim | `CONTRADICTORY_DOCUMENTS` (conflict finding), figures |
| LM-2026-00191 | S9 foreclosure sale scheduled | Fannie Mae | approve, Flex Modification | `FORECLOSURE_SALE_SCHEDULED`, figures |

- **Not in the sample**: disposition scenarios S10/S11, which the system declines as out of scope, and S2, S6, S7 and S8. Adding a case is a config change. The dataset name includes a hash of the list, so a changed sample gives a new dataset and old runs stay comparable within theirs.
- **Time**: an estimate of 3 to 6 minutes, from one measured case. SC-007 (under 10 minutes) is checked on the first real run.
- **Limit of the sample**: six cases show regressions on these paths. They are not a rate, and any report of a run must say "6 development cases". Since the rules were set on the development cases, the scores are consistency figures.
