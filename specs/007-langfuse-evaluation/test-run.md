# Test run: Agent Evaluation with Self-Hosted Langfuse (spec 007)

Everything below was actually run on 2026-12-12 on the developer's Mac (Python 3.14.7, Podman 6.0.2 with a 4 CPU / 8 GiB machine, Ollama with `qwen2.5:7b` and `llama3.2`). Nothing here is projected.

## Setup (T001-T004)

| Check | Result |
|---|---|
| `langfuse==5.3.0` installed (pulls `opentelemetry-sdk` 1.45.2) | done |
| `scripts/langfuse_smoke.py` (in-memory exporter, no server) | PASS: spans `case`, `model` (parent `case`), `tool` (parent `case`) |
| Baseline `pytest tests -q -m "not model"` before any change | **844 passed, 8 deselected** (3 min 47 s) |
| Same, including model-marked tests (Ollama up) | 169 passed, then `test_hardship_agent_model.py::test_the_real_model_on_ten_development_cases` failed and `-x` stopped. This was **before any spec 007 code change**, so it is a pre-existing real-model result, not a regression. The model-marked tests are outside this spec's lite scope and were not run again. |
| `podman compose ... up -d` | all six containers healthy and web started in about 50 s; health 200 about 15 s later |
| Listening ports | only `127.0.0.1:3000` and `127.0.0.1:9090` (gvproxy). Postgres, ClickHouse and Redis publish nothing. |
| Memory (`podman stats`) | web 1.20 GB, worker 0.92 GB, ClickHouse 0.33 GB, MinIO 60 MB, Postgres 53 MB, Redis 8 MB: about 2.6 GB of 8.3 GB |
| Client 5.3.0 against server 4.88.0: `langfuse_smoke.py --live` (`auth_check`) | PASS |
| Pinned images | `langfuse`/`langfuse-worker` 4.88.0, `postgres` 17.11, `redis` 7.4.12, `clickhouse-server` 26.3.62.3. MinIO is `cgr.dev/chainguard/minio:latest` at digest `sha256:1d62b9f15204c202bb495aab15a1ab9e07b436cb14a9b31fc2934efe36166bfe` (Chainguard's free tier publishes only `latest`). |

## Automated tests (lite)

| File | Result |
|---|---|
| `tests/unit/test_tracing_mask.py` | 2 passed |
| `tests/unit/test_scorers.py` | 8 passed |
| `tests/integration/test_tracing.py` (a) off by default, (b) trace shape against the audit log, (c) outage, (d) evaluation mode, plus non-loopback | 5 passed |
| `tests/integration/test_eval_langfuse.py` (fake client, scripted agents) | 5 passed |
| Full suite after the change, `pytest tests -q -m "not model"` | **864 passed, 8 deselected** (3 min 47 s); 844 before plus 20 new |
| `grep` for `loss_mit.evaluation` in graph, mcp_server, tracing, api, audit | 0 matches |
| `langfuse` imported outside `src/loss_mit/tracing/` | none |

## What the tests caught

1. **Letter text in traces** (test b). The injection sentence showed up in `read_hardship_letter`'s output and in the hardship agent's model input. That is by design: the hardship agent reads the letter, labelled untrusted. FR-004 withholds from traces only what is withheld from models. The test now checks that the sentence appears **only** under the HARDSHIP_INCOME agent, and that no underscore key appears anywhere. Contract `trace-shape.md` now says this.
2. **`--cases` was ignored** (test_eval_langfuse). `DatasetClient.run_experiment` runs every item. Fixed by calling `Langfuse.run_experiment(data=items, ...)`.
3. **Clock calls under the last agent step** (live trace). Fixed with a tracer-only `step_done()` hook in `graph/build.py`, which closes the agent span before the clock runs and does not touch the audit log. Test (b) now checks that `compute_deadlines` sits directly under its node.

## Flag map confirmed (T012)

The six sample cases were run with the scripted `perfect_all` agents. Where each expected flag shows in a stored record:

| Answer-key flag | Target in the record | Status |
|---|---|---|
| CONTRADICTORY_DOCUMENTS | finding kind `CONFLICT` | confirmed (00142) |
| FORECLOSURE_SALE_SCHEDULED | `draft.detail.scope_flags` | confirmed (00191) |
| SCRA_PROTECTED | `draft.detail.scope_flags` `SCRA_ACTIVE_DUTY` | confirmed (00012) |
| DENIAL_REQUIRES_SECOND_REVIEWER | `draft.requires_second_review` | confirmed (00067) |
| DUAL_TRACKING_SALE_BLOCKED | the `DUAL_TRACKING_PROTECTION` deadline with blocked actions (was proposed as a scope flag) | kept: present with `blocks` empty for 00191, as expected (the flag is not expected there). Not confirmed positively on a sample case. |
| DISPOSITION_REFERRAL | **removed from the map**. It means a referral to disposition options after a denial; `DISPOSITION_REQUESTED` means the borrower asked for disposition, a different fact. | unmapped |
| PRIOR_WORKOUT_ON_FILE | no counterpart | unmapped |

With the scripted agents, all six cases score true on every boolean that applies. 00067 has one unmapped flag.

Also found: the runner first used the borrower-style helper, which attaches every required document. That turned the incomplete-package case (00111) into a recommendation. The runner now submits the case with its own documents, as `test_hardship_dev.py` does.

## Live runs with the real model (T018, T019, T020)

Dataset `loss-mit-dev-604287e0-09f84a28`: 6 development cases (answer key `604287e0`).

| Label | Model | Time | outcome | option | figures | findings | Agents |
|---|---|---|---|---|---|---|---|
| `smoke-one-case` (00001 only) | qwen2.5:7b | 0.6 min | 1/1 | 1/1 | 1/1 | 1/1 | all COMPLETED |
| `qwen2.5-7b-baseline` | qwen2.5:7b | **3.6 min** (SC-007 under 10 min: met) | 4/6 | 3/4 | 3/4 | 5/6 | DOCUMENT 6 COMPLETED; HARDSHIP 6 COMPLETED; OPTIONS 4 COMPLETED, 1 FELL_BACK_INVALID, 1 STOPPED_UNSUPPORTED |
| `llama3.2-main` (one change: main model) | llama3.2 | 0.7 min | 0/6 | 0/4 | 0/4 | 2/6 | DOCUMENT 6 STOPPED_REPEAT (later agents did not run) |

Per case, read back through the API from both runs' scores (what the comparison view shows):

| Case | qwen2.5-7b-baseline | llama3.2-main |
|---|---|---|
| LM-2026-00001 | true (all agents COMPLETED) | false (DOCUMENT STOPPED_REPEAT) |
| LM-2026-00012 | false (OPTIONS FELL_BACK_INVALID) | false (DOCUMENT STOPPED_REPEAT) |
| LM-2026-00067 | true | false (DOCUMENT STOPPED_REPEAT) |
| LM-2026-00111 | false (OPTIONS STOPPED_UNSUPPORTED) | false (DOCUMENT STOPPED_REPEAT) |
| LM-2026-00142 | true | false (DOCUMENT STOPPED_REPEAT) |
| LM-2026-00191 | true | false (DOCUMENT STOPPED_REPEAT) |

These are 6 development cases, not a rate, and consistency figures, since the rules were set on development cases. `status` lists all three runs as complete, with the cases scored, the model and the commit.

**Trace linking (R8).** `run_experiment` works without the fallback. Each experiment item's trace contains the case's own spans: `intake`, `documents`, then `DOCUMENT` agent, `step n`, generations and tools, and so on for `hardship_income`, `options`, `letters`, `checker` and `review`. This was checked through the observations API (71 observations for one case).

**Not checked:** the comparison view in the UI itself, and SC-002 (finding the changed cases in under 2 minutes). These need a person at the browser.

## Follow-up: a reasoning model (2026-12-14)

`qwen3:8b` (8.2B, tools and thinking, thinking on by default) was pulled and run as the main model, with the same agent limits.

| Label | Time | outcome | option | figures | findings | Agents |
|---|---|---|---|---|---|---|
| `qwen3-8b-smoke` (00001 only) | 3.0 min | 0/1 | 0/1 | 0/1 | 1/1 | DOCUMENT and HARDSHIP COMPLETED; OPTIONS STOPPED_TIME after 2 steps |
| `qwen3-8b-thinking` | 15.6 min | 0/6 | 0/4 | 0/4 | 2/6 | DOCUMENT 5 COMPLETED, 1 FELL_BACK_INVALID; HARDSHIP 2 COMPLETED, 3 STOPPED_TIME; OPTIONS reached twice, both STOPPED_TIME |

- Thinking makes each step take 10 to 40 s, so the agents run out of their time limits (60 s) before deciding. This measures the time budget, not `qwen3`'s decisions.
- **Found: the loop checks the time limit only between steps.** One slow model call runs past it: the options agent averaged 104 s against a 60 s limit. Not yet fixed.
- Not run: `qwen3:8b` with thinking off (needs a setting in the model wrapper), and `qwen3:8b` with larger limits.

## Live tracing with the server (T023)

`python -m loss_mit.serve` with `LOSS_MIT_TRACING=on`, a temporary state folder and other ports. Cases were submitted through the borrower API.

| Check | Result |
|---|---|
| LM-2026-00003 submitted | refused as `CaseNotFound`: it is a held-out case, so the API treats it like an unknown case, as designed |
| LM-2026-00004 with Langfuse up | AWAITING_REVIEW, RECOMMENDED, 34.3 s. One trace (id from `LM-2026-00004#1`) with 70 observations: intake, documents (DOCUMENT), hardship_income (HARDSHIP_INCOME), options (OPTIONS), letters, checker, review. No underscore keys. |
| LM-2026-00005 with `langfuse-web` stopped | AWAITING_REVIEW, RECOMMENDED, 37.2 s (normal run-to-run variation; there is no tracing wait on the case's path) |
| Log noise during the outage | first 6 "transient error ... retrying" lines from the OpenTelemetry exporter. Fixed by setting that logger to ERROR. Rechecked: one line for a failed batch. **Not one warning per process**: one exporter error per failed batch. |

## Deviations from the plan

- **Dataset item ids** are `<dataset name>:<case id>`, not the bare case id, so that two datasets (a new sample or answer key) never share an item id.
- **Run status** is not stored as run metadata, because run metadata is fixed at start. `status` marks a run complete when it scored all the cases it was asked to run. An interrupted run also exits 1 and prints `incomplete`.
- **The runner submits the case's own documents** (`svc.submit(case_id)`) instead of `submit_with_attack`.
- **The flag map** differs from the proposal: see the table above.
- **The API app has no shutdown hook**, so an enabled tracer is flushed (bounded) at process exit through `atexit`, not in an app handler.
- **Outage logging** is one exporter error per failed batch, not one warning per process.

## Not run

- Playwright end-to-end tests, and the model-marked tests after the change.
- The UI comparison view by a person (SC-002).
- `DUAL_TRACKING_SALE_BLOCKED` positively on a sample case (no sample case expects it).
