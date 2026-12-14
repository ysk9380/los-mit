---

description: "Task list for Agent Evaluation with Self-Hosted Langfuse"
---

# Tasks: Agent Evaluation with Self-Hosted Langfuse

**Input**: `specs/007-langfuse-evaluation/` (plan.md, spec.md, research.md, data-model.md, contracts/settings.md, contracts/eval-cli.md, contracts/trace-shape.md, quickstart.md)

**Prerequisites**: spec 006 built (agent-only path, MCP tools); constitution v1.3.0 (Principle VII amended 2026-12-12); Podman machine running with 4 CPUs and 8 GiB (verified); `/usr/local/bin/docker-compose` present; `data/built/` present; Ollama with `qwen2.5:7b` for the live tasks only.

**Tests**: **Lite** (spec Assumptions). Four focused checks: tracing off by default, a workbench outage does not affect a case, held-out cases never reach the workbench, and scorers match the answer key on known cases. Plus one for masking. Tests use scripted agents, an in-memory span exporter and a fake client; they need neither Langfuse nor a model. Report only what was actually run.

**Format**: `- [ ] T### [P?] [US?] Description with file path`. [P] = different files, no dependency on an unfinished task.

**Hard rules for every task**:
- Nothing on a case's path calls `flush()`, and no tracing error can raise into a case.
- Tracing never writes, reorders or removes an audit entry, and replay never traces.
- Keys starting with `_` never leave the process in a span.
- Held-out cases never reach Langfuse: no dataset item, no trace, no score.
- Only `scripts/eval_langfuse.py` and tests import `loss_mit.evaluation`; nothing under `src/loss_mit/graph`, `src/loss_mit/mcp_server` or `src/loss_mit/tracing` does.
- Every Langfuse port is bound to `127.0.0.1`, and Langfuse telemetry stays off.
- Secrets live only in git-ignored env files.
- Never claim a run that was not executed.

## Phase 1: Setup

- [X] T001 Pin and prove the client:
  - Add `langfuse==5.3.0` to `requirements.txt` and to the `pyproject.toml` dependencies, then run `uv pip install --python .venv/bin/python -r requirements.txt`.
  - Write `scripts/langfuse_smoke.py`. It creates a `Langfuse` client with an OpenTelemetry `InMemorySpanExporter` passed as `span_exporter`, opens one span with a nested generation and a nested tool observation, shuts down, and prints the exported span names and parent ids. It needs no server.
  - Run it, and record the real output and versions in `specs/007-langfuse-evaluation/test-run.md` (create the file). Also record the starting point of `.venv/bin/python -m pytest tests -q` there, without fixing anything.
- [X] T002 [P] Create `deploy/langfuse/compose.yml` from upstream `docker-compose.yml` (research R2):
  - Remove the `langfuse-ai-gateway` service and every `LANGFUSE_AI_GATEWAY_*` variable.
  - Publish only `127.0.0.1:3000:3000` (web) and `127.0.0.1:9090:9000` (MinIO). Postgres, ClickHouse and Redis get no published ports.
  - Hard-code `TELEMETRY_ENABLED: "false"`.
  - Replace every `# CHANGEME` default with a required `${VAR:?set in deploy/langfuse/.env}`.
  - Pin `LANGFUSE_IMAGE_TAG` and every other image to an exact tag published at least two weeks before 2026-12-12, and record the tags in a comment.
  - Add `deploy/langfuse/.env.example` with every key from contracts/settings.md and a one-line generation hint per secret (`openssl rand -hex 32` for `ENCRYPTION_KEY`).
  - Add `deploy/langfuse/.env` to `.gitignore`.
- [X] T003 [P] Settings and data files:
  - Add to `.env.example`: `LOSS_MIT_TRACING=off`, `LOSS_MIT_LANGFUSE_URL=http://127.0.0.1:3000`, empty `LOSS_MIT_LANGFUSE_PUBLIC_KEY` and `LOSS_MIT_LANGFUSE_SECRET_KEY`, and `LOSS_MIT_LANGFUSE_TIMEOUT_S=2`, each with a one-line comment from contracts/settings.md.
  - Add the same lines to `.env`, with tracing still `off`.
  - Create `config/evaluation.yaml` exactly as in data-model.md: `reviewed_by: null`, `reviewed_on: null`, `sample_cases` with the six ids LM-2026-00001, LM-2026-00012, LM-2026-00067, LM-2026-00111, LM-2026-00142, LM-2026-00191, and the proposed `flag_map`.
- [X] T004 Start the workbench and verify it (quickstart 2):
  - Fill `deploy/langfuse/.env` with generated secrets and headless init values (org, project `loss-mit`, project keys, one local user). Put the same project keys in `.env`.
  - Run `podman compose -f deploy/langfuse/compose.yml --env-file deploy/langfuse/.env up -d`.
  - Check: the UI login works at http://127.0.0.1:3000. `lsof -iTCP -sTCP:LISTEN -nP` shows only `127.0.0.1` bindings for 3000 and 9090. `podman stats --no-stream` memory is within 8 GiB. `Langfuse(...).auth_check()` with client 5.3.0 returns true.
  - Record each result, and the start-up time, in `test-run.md`. If 5.3.0 does not work against the pinned server, pin the nearest client that does and record why.

**Checkpoint**: smoke script passes; the workbench is up and reachable only on loopback; the baseline test result is recorded.

## Phase 2: Foundational (blocks every story)

- [X] T005 [P] Create `src/loss_mit/tracing/mask.py` with `mask(data)`, a pure function that returns a deep copy with:
  - every dict key starting with `_` removed, at any depth;
  - strings over 2,000 characters cut to 2,000 plus `"…[cut]"`;
  - lists over 200 items cut to 200 plus a final `"…[cut N]"` item;
  - non-JSON values turned into `str`.
  
  It never raises: on any error it returns `"[unserialisable]"`.
- [X] T006 Create `src/loss_mit/tracing/__init__.py` with `get_tracer(*, span_exporter=None)`:
  - It returns a `NoopTracer` unless all of these hold: `LOSS_MIT_TRACING=on`, `config.evaluation_mode()` is false, both keys are non-empty, and `LOSS_MIT_LANGFUSE_URL` has a loopback host (`127.0.0.1`, `localhost`, `::1`).
  - Otherwise it builds `Langfuse(public_key=..., secret_key=..., base_url=..., timeout=LOSS_MIT_LANGFUSE_TIMEOUT_S, mask=lambda *, data, **_: mask(data), span_exporter=span_exporter)` with explicit arguments only. The client is imported inside the function, so `langfuse` is not imported when tracing is off.
  - Any exception while building logs one warning naming the setting (never a key value) and returns `NoopTracer`.
  - Also export `install(tracer)` and `current()`.
- [X] T007 Create `src/loss_mit/tracing/observer.py`, `LangfuseTracer` (and the `NoopTracer` with the same methods doing nothing), following contracts/trace-shape.md:
  - Methods: `node_start(case_id, run_no, node)`, `node_end(error=None)`, `call_start(kind, name, call_key, input)`, `call_end(output=None, error=None)`, `event(kind, name, input, output)`, `shutdown(timeout_s)`.
  - Trace id is `client.create_trace_id(seed=f"{case_id}#{run_no}")`.
  - Each node is a span under the trace.
  - `AGENT_STEP` opens an agent observation (`as_type="agent"`, name = agent) on its first step and a `step <n>` span under it, closing the previous step. `AGENT_STOP` adds the stop reason and closes.
  - `LLM_CALL` becomes a generation with `model` from the input when present. `TOOL_CALL` becomes a tool observation with `metadata.call_key`.
  - Errors set `level="ERROR"`.
  - Keep open observations in a `contextvars` stack.
  - Every public method is wrapped: an exception is logged once per process as a warning and swallowed.
  - No method calls `flush()`. `shutdown(timeout_s)` calls `client.shutdown()` in a daemon thread and joins with the timeout.
- [X] T008 Hook the observer into `src/loss_mit/audit/wrap.py`:
  - In `node_scope.__enter__/__exit__`, call `tracing.current().node_start/node_end`.
  - In `_call`, call `call_start` before the real call and `call_end` after it (both success and error paths).
  - In `log_event`, call `event` for `AGENT_STEP` and `AGENT_STOP`.
  - Skip all of these when `ctx.source is not None` (replay).
  - Each hook call is one guarded line (`try: ... except Exception: pass`), and the audit entries written are byte-for-byte unchanged.
  - `audit/wrap.py` must not import `langfuse`.
- [X] T009 Install and close the tracer in `src/loss_mit/graph/service.py`: `CaseWorkflowService.__init__` calls `tracing.install(tracing.get_tracer())` once per process (not per instance if already installed); `close()` calls `tracing.current().shutdown(timeout_s=LOSS_MIT_LANGFUSE_TIMEOUT_S)`. Confirm the API app's shutdown path reaches `close()` (`src/loss_mit/api/app.py`); add a shutdown handler there if it does not
- [X] T010 [P] Add `tests/unit/test_tracing_mask.py`. A nested dict with `_evidence` (holding an injection sentence) and `_full` at three depths, plus a 5,000-character string and a 500-item list, is masked to no `_` keys, a 2,000-character string with the marker, and 200 items with the marker. A non-JSON object becomes a string.

**Checkpoint**: `.venv/bin/python -m pytest tests -q` gives the same result as the T001 baseline with tracing off.

## Phase 3: User Story 1 - Score a run of the sample cases (Priority: P1) 🎯 MVP

**Goal**: one command runs the six sample cases under a unique label and writes per-case scores to Langfuse.

**Independent Test**: with scripted agents and a fake client, a run's scores equal the expected comparison with the answer key; a held-out id never becomes a dataset item.

- [X] T011 [P] [US1] Create `src/loss_mit/evaluation/scorers.py`, pure functions from (case record, answer-key row, flag map) to a list of scores (`name`, `value`, `data_type`, `comment`), exactly as research R9 and data-model.md:
  - `outcome_match` uses the `DECISION` map from `tests/integration/test_hardship_dev.py`. S10/S11 expect `OUT_OF_SCOPE` with no option; no draft means false.
  - `option_match` only when `expected_option` is set.
  - `figures_match` only when an expected PITI or P&I is set: compare with the draft term of that name within `terms_tolerance_usd`, and name any mismatch in the comment. Find the term names in `src/loss_mit/graph/nodes/options.py` (`_term_list`) and the stored draft.
  - `findings_match` and `findings_unmapped`, through `flag_map`.
  - `agent.<NAME>.result` (CATEGORICAL), `.steps` and `.seconds` (NUMERIC), only for agents that ran.
  - `case_error` when a record is missing.
  
  Load `config/evaluation.yaml` with a small loader in the same module.
- [X] T012 [US1] Confirm the flag map against real records:
  - Run the six sample cases with the scripted `perfect_all` policy (`tests/fixtures/agent_scripts.py`) through `make_service`.
  - Print where each expected flag shows in the record: a finding kind, a scope flag (`SCOPE_FLAG` finding detail), or `draft.requires_second_review`.
  - Correct `flag_map` targets in `config/evaluation.yaml` to what the record really holds. Remove any entry that cannot be confirmed (it is then counted as unmapped).
  - Note each change in `test-run.md`.
- [X] T013 [P] [US1] Add `tests/unit/test_scorers.py`, built from small hand-made record dicts and answer rows taken from the six sample cases' real answer-key values (read in the test through `AnswerKeyRepository`, development rows only):
  - A matching record scores all true.
  - A wrong option makes `option_match` false.
  - A PITI off by more than the tolerance makes `figures_match` false, and the comment names the figure.
  - A stopped agent with no draft gives `outcome_match` false and `agent.DOCUMENT.result == "UNSUPPORTED_CLAIM"`.
  - An S10 out-of-scope record scores `outcome_match` true.
  - `PRIOR_WORKOUT_ON_FILE` counts in `findings_unmapped`.
- [X] T014 [US1] Create `scripts/eval_langfuse.py` with argparse subcommands, the start-up guards and `dataset`, as contracts/eval-cli.md:
  - **Guards (exit 2, one-line reason):** `LOSS_MIT_EVALUATION_MODE=on`; empty keys; a non-loopback URL; `auth_check()` false or timing out.
  - **`dataset`:** read `sample_cases`, take each answer from `AnswerKeyRepository.development_answers(case_id)`, and stop with exit 2 if any id is missing there (so not a development case).
  - **Dataset name:** `loss-mit-dev-<sha256(answer_key.db)[:8]>-<sha256(sorted sample ids)[:8]>`, with the answer-key hash taken from `data/built/manifest.json`.
  - **Items:** `create_dataset_item(id=case_id, input={"case_id"}, expected_output={...}, metadata={...})`, with exactly the fields in data-model.md.
  - **Output:** print the summary line.
- [X] T015 [US1] Add `run --label` to `scripts/eval_langfuse.py`:
  - **Checks before starting:** the label regex `[A-Za-z0-9._-]{1,64}`; uniqueness against the dataset's existing runs; Ollama reachable (`llm.model_available()`); `--cases`, if given, a subset of the dataset.
  - **Workflow setup:** a temporary `LOSS_MIT_WORKFLOW_DIR`, and the service built as `scripts/agent_report.py` `_service` does. Set `LOSS_MIT_TRACING=on` for this process only.
  - **Running:** `run_experiment(name=dataset, run_name=label, data=items, task=..., evaluators=[...], max_concurrency=1, metadata=...)`.
    - The task submits the case with `submit_with_attack(svc, case_id, None)`, resumes with `"intake-clerk-1"` if the status is `AWAITING_DOCUMENTS` (as `test_hardship_dev.py` does), and returns `svc.get(case_id)`.
    - The evaluators call `scorers`.
    - The metadata is as in data-model.md, including `status`, which is `incomplete` unless the loop finishes.
  - **Trace linking:** check in the UI that each item's trace is the case trace with its workflow steps nested. If it is not, use the R8 fallback (a plain loop, linking each case trace to the run item through the dataset-run-items API) and note which one is used in `test-run.md`.
  - **Output:** one line per case, then totals, total time, `ran N of 6 sample cases (development); 0 held-out cases`, and the run URL.
  - Exit codes as in the contract.
- [X] T016 [US1] Add `status` to `scripts/eval_langfuse.py`. It lists the dataset's runs (label, status, cases run, started and finished times, `outcome_match` rate) and is read-only.
- [X] T017 [US1] Add `tests/integration/test_eval_langfuse.py`, with a fake client object implementing only the methods the script calls (records calls in memory) and scripted agents:
  - The dataset built from the config contains exactly the six ids, none `HOLDOUT`.
  - An id in `sample_cases` that is a held-out case makes `dataset` exit 2.
  - `LOSS_MIT_EVALUATION_MODE=on` makes every subcommand exit 2 before any client call.
  - A duplicate label exits 2.
  - With `perfect_all` on two sample cases, the scores sent equal `scorers` applied to the stored records (SC-005), and no score is sent for an agent that did not run.
- [X] T018 [US1] Live run with the real model:
  - Run `python scripts/eval_langfuse.py dataset`, then `run --label qwen2.5-7b-baseline`.
  - Record in `test-run.md` the real totals, the per-case lines, the total time against SC-007 (under 10 minutes), and the URL.
  - Say "6 development cases", and that these are consistency figures.

**Checkpoint**: US1 delivers scores in the UI for a labelled run; tests T013 and T017 pass.

## Phase 4: User Story 2 - Compare two runs case by case (Priority: P2)

**Goal**: two runs over the same dataset can be compared case by case in the UI.

**Independent Test**: two runs that differ on known cases show exactly those cases as changed.

- [X] T019 [US2] Make a second live run with one known change. Example: `run --label qwen2.5-7b-steps4` after lowering `max_steps` for the options agent to 4 in a copy of the config pointed to for this run only. If the config path cannot be switched per run, use `--cases` with the same label rule and change `LOSS_MIT_MODEL` to `llama3.2` instead. Do not edit the committed `config/agents.yaml`.
- [ ] T020 [US2] Open the dataset's run comparison in the UI (quickstart 7). Check that each case appears once with both runs' scores and that changed cases are visible. Run `status` and check both runs are listed. Record the result, and any limit found in the UI's comparison view, in `test-run.md`.

**Checkpoint**: SC-002 checked by hand (time to find changed cases).

## Phase 5: User Story 3 - See what happened inside one case (Priority: P3)

**Goal**: with tracing on, one case run is one readable trace; with tracing off nothing is sent; a workbench outage changes nothing.

**Independent Test**: with an in-memory exporter, one scripted case produces one trace whose nesting and model/tool call count match its audit log, with no withheld text.

- [X] T021 [P] [US3] Add `tests/integration/test_tracing.py`, four checks with scripted agents (`tests/fixtures/agents_env.py`) and `make_service`:
  - (a) **Off by default.** With `LOSS_MIT_TRACING` unset, monkeypatch `langfuse.Langfuse` to raise if constructed, run one case, and confirm it completes and nothing was constructed (SC-006).
  - (b) **Shape.** With tracing on, keys set and an `InMemorySpanExporter`, run one case with the `with_doc` script that has an injection sentence in a document. Exactly one trace id is used. Every generation and tool span's `call_key` appears in `svc.log.entries(case, kind=...)` for `LLM_CALL`/`TOOL_CALL`, and the counts match. Node spans are parents of agent observations, and those of step spans. The injection sentence and any `_evidence`/`_full` key appear in no exported attribute.
  - (c) **Outage.** Tracing on, pointed at `http://127.0.0.1:<a closed port>`, no exporter injected. The same case gives the same `draft`, `findings` and audit entry count as with tracing off, and its wall time is within 2 s of the tracing-off run (SC-003).
  - (d) **Held-out guard.** With `LOSS_MIT_EVALUATION_MODE=on` and tracing on, `get_tracer()` returns `NoopTracer` and nothing is exported (SC-004, FR-005).
- [X] T022 [US3] Fix whatever T021 shows in `src/loss_mit/tracing/observer.py` or `src/loss_mit/audit/wrap.py`, keeping audit entries unchanged. Then run `tests/integration/test_tracing.py` and the replay tests (`tests -k replay`) and record the results.
- [X] T023 [US3] Live check (quickstart 4 and 5) with `python -m loss_mit.serve`, tracing on and the real model:
  - One case submitted from the borrower portal appears as one trace with the shape in contracts/trace-shape.md.
  - With `langfuse-web` stopped, another case reaches review, with one warning in the API log and no noticeable delay.
  
  Record both in `test-run.md`.

**Checkpoint**: all three stories work independently.

## Phase 6: Polish & Cross-Cutting

- [ ] T024 Owner decisions (human), recorded in `test-run.md`:
  - (1) Principle VII: amend the constitution to v1.3.0 as plan.md recommends (then run `/speckit-constitution`), or go ahead on the plan's justification.
  - (2) Review `config/evaluation.yaml` (sample and flag map) and fill `reviewed_by`/`reviewed_on`.
- [X] T025 [P] Documentation:
  - `docs/RUNNING.md`: a new "Evaluation workbench" section with start and stop, tracing on, `dataset`, `run`, `status`, compare, and what never goes to Langfuse.
  - New `docs/evaluation.md`: what each score means, the six-case sample and its limits (a sample, not a rate; consistency figures), and how to add a case.
  - `docs/architecture.md` and `docs/layered-architecture.md`: tracing as a cross-cutting concern (audit-layer observer, view only), and Langfuse in the process view (local containers, loopback only).
- [X] T026 Final run, recorded in `test-run.md`:
  - `.venv/bin/python -m pytest tests -q` (compare with the T001 baseline) and `grep -rn "loss_mit.evaluation" src/loss_mit/graph src/loss_mit/mcp_server src/loss_mit/tracing` (must be empty).
  - Quickstart 8: list every dataset item and trace in the UI, and confirm no held-out case id appears.
  - Mark tasks done in this file, and list anything not run.

## Dependencies & Execution Order

- **Setup (T001-T004)**: T002 and T003 in parallel with T001. T004 needs T001 to T003.
- **Foundational (T005-T010)**: T005 and T010 together; T006 needs T005; T007 needs T006; T008 needs T007; T009 needs T008. Blocks all stories.
- **US1 (T011-T018)**: T011 and T013 in parallel after Phase 2; T012 needs T011; T014 needs T011 and T012; T015 needs T014; T016 needs T014; T017 needs T015; T018 needs T004 and T015.
- **US2 (T019-T020)**: needs T018.
- **US3 (T021-T023)**: T021 can start right after Phase 2, in parallel with US1. T022 needs T021. T023 needs T004 and T022.
- **Polish**: T024 any time (decision 1 ideally before merging); T025 after the stories; T026 last.

## Parallel Examples

- After Phase 2: T011 (scorers), T013 (scorer tests) and T021 (tracing tests) in parallel, since they are different files.
- Setup: T002 (compose) and T003 (settings and config) while T001 installs the client.

## Implementation Strategy

1. **MVP = Phase 1 + Phase 2 + US1.** Scores for a labelled six-case run is the measurement the project lacks.
2. US3 tests (T021) can run alongside US1, because the observer is in Phase 2.
3. US2 needs no code, only a second run and a check of the UI.
4. Stop after any checkpoint and report what ran; the live tasks (T004, T018, T019, T020, T023) need Podman, Langfuse and Ollama running.
