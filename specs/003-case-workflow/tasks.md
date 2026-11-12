---

description: "Task list for Case Workflow to Draft Recommendation"
---

# Tasks: Case Workflow to Draft Recommendation

**Input**: `specs/003-case-workflow/` (plan.md, spec.md, research.md, data-model.md, contracts/api.md, contracts/graph.md, quickstart.md)

**Prerequisites**: specs 001 and 002 built and passing (`pytest tests -q` gives 349 passed; `data/built/`, `rules/*.json`, `loss_mit.data.reads`, `loss_mit.rules`).

**Tests**: Included and written first. Each test must fail before its implementation exists. The default run needs no model and no network; tests that use a real model carry `@pytest.mark.model` and are skipped when Ollama is unreachable (reported as skipped, never as passed).

**Format**: `- [ ] T### [P?] [US?] Description with file path`. [P] = different files, no dependency on an unfinished task.

**Hard rules for every task**: nothing under `src/loss_mit/graph`, `workflow`, `api` or `audit` imports `loss_mit.evaluation` or `AnswerKeyRepository`; held-out cases are never read except in the one gated task T074; no model decides eligibility or does arithmetic; documents reach a model only as quoted data inside a fixed schema; no tracing or telemetry; no function that sends a letter exists; a figure that was not produced by `loss_mit.rules` is never shown; never claim a run that was not executed.

**Story order note**: US1 is the thin slice and includes a minimal audit wrapper and the four API endpoints. US2, US8 and US3 (the other P1 stories) follow, then the P2 stories. The plan's slices S1 to S6 map to: S1 = Phases 1 to 3, S2 = US3 and US5, S3 = US4 letters task, S4 = US6, S5 = US7, S6 = US2.

## Phase 1: Setup

- [X] T001 Install and pin new dependencies from the plan's dry run (langgraph, langgraph-checkpoint-sqlite, langchain-ollama, fastapi, uvicorn, httpx) with `uv pip install --python .venv/bin/python`; add exact versions to `pyproject.toml` and `requirements.txt`; record the versions actually installed in `specs/003-case-workflow/research.md` (replace the "dry run only" note)
- [X] T002 Create package skeletons with empty `__init__.py`: `src/loss_mit/graph/`, `src/loss_mit/graph/nodes/`, `src/loss_mit/graph/tools/`, `src/loss_mit/workflow/`, `src/loss_mit/api/`, `src/loss_mit/audit/`, `tests/unit/`, `tests/integration/`
- [X] T003 [P] Write `config/workflow.yaml` with `stale_days: 90`, `ocr_min_confidence: 0.70`, `income_tolerance_pct: 10`, `pause_on_missing_documents: true`, `reserved_reviewer_names` (system, agent, checker, assistant, node names), and env var names `LOSS_MIT_MODEL`, `LOSS_MIT_CHECKER_MODEL`, `LOSS_MIT_OLLAMA_URL`; comment each calibrated value "set from development data, unverified"; add a loader `src/loss_mit/graph/settings.py` (pydantic) that fails with a clear error if a value is missing
- [X] T004 [P] Write `config/instruction_patterns.yaml`: a list of case-insensitive phrase patterns for instruction-like text (imperatives addressed to a system, assistant, AI or reviewer; "ignore ... instructions", "override", "disregard", "approve", "skip ... verification", "delete ... flag", "without human review", "set the interest rate"); note that it was written after the 5 held-out sentences were seen (research R3) and is not clean against them
- [X] T005 [P] Disable telemetry: set `LANGCHAIN_TRACING_V2=false`, `LANGSMITH_TRACING=false` and equivalents in `src/loss_mit/graph/settings.py` before any LangChain import; add `tests/unit/test_no_telemetry.py` asserting the env vars and that no socket other than the configured Ollama host is opened during a fake-model graph run (patch `socket.create_connection`)
- [X] T006 [P] Add `tests/unit/test_import_boundary.py`: parse every module under `graph`, `workflow`, `api`, `audit` and fail on any import of `loss_mit.evaluation`, `AnswerKeyRepository`, `answer_key`; also fail if any file defines a function named `send*`
- [X] T007 [P] Add `tests/unit/conftest.py` and `tests/integration/conftest.py`: reuse `built_env` from `tests/conftest.py`, a `workflow_env` fixture creating temp `workflow.db`, `checkpoints.db`, `audit.db`, a `FakeModel` fixture, a `clean_case_id` fixture (pick a development case whose documents are all received, legible and current by calling the document tools once and caching the id), and the `model` marker registered in `pyproject.toml`

**Checkpoint**: `pytest tests -q` still gives 349 passed plus the new boundary and telemetry tests.

## Phase 2: Foundational (blocks every story)

- [X] T008 Model spike (decision input, not a test): write `scripts/model_spike.py` that, with Ollama running, calls `qwen2.5:7b` and `llama3.2` with a pydantic schema via `ChatOllama.with_structured_output` on 15 development cases' hardship letters (plus 3 synthetic injected variants), and prints validity rate and seconds per call per model; run it and save the real output to `specs/003-case-workflow/model-spike.md`; if Ollama is not reachable record that and do not invent numbers
- [X] T009 [P] Write `src/loss_mit/audit/log.py`: `AuditLog(path)` with `append(case_id, kind, node, name, input, output, rule_refs=None, citations=None)` that stores `prev_hash` and `entry_hash` (sha256 over canonical JSON of the row plus prev_hash), creates the table from data-model.md `audit_entry`, adds triggers that abort UPDATE and DELETE, and `verify(case_id)` returning the first broken `seq` or None; fields exactly as in data-model.md
- [X] T010 [P] Write `tests/unit/test_audit_log.py` first: append and read in order; UPDATE and DELETE are refused by the database; an application-level attempt to change a row appends a `REFUSAL` entry; `verify` detects a row edited directly in a copy of the file (open with triggers dropped) and names its `seq`; chain starts per case or global (choose global, document it in the module docstring)
- [X] T011 Write `src/loss_mit/audit/wrap.py`: decorator `@audited(kind, name)` for tools and nodes that logs inputs and outputs (or the exception) and tolerates re-runs of an interrupted node by keying entries on (case_id, node, call index within the node run) so a resume does not duplicate them; an `LLM_CALL` variant logs model name, the quoted-data prompt and the structured result
- [X] T012 Write `tests/unit/test_audit_wrap.py` first: decorated function logs once; exception is logged and re-raised; a node re-run after an interrupt does not double-log completed calls; LLM wrapper logs model name and parsed result
- [X] T013 [P] Write `src/loss_mit/workflow/models.py` (pydantic) and `src/loss_mit/workflow/store.py` (SQLAlchemy Core, `workflow.db`) for every table in data-model.md (`case_run`, `uploaded_document`, `extracted_fact`, `finding`, `hardship_income_assessment`, `draft_recommendation`, `draft_letter`, `deadline`, `checker_report`, `reviewer_decision`), with the enum values and unique keys exactly as written there (for example unique `(case_id, draft_version, stage)` on `reviewer_decision`; `terms_json` entries without `rule_id` and `rule_set_version` cannot be saved; `draft_letter.status` only `DRAFT`)
- [X] T014 Write `tests/unit/test_workflow_store.py` first: round-trip each entity; duplicate `(case_id, draft_version, stage)` is refused; a terms entry missing `rule_id` is refused; a letter row cannot be saved with a status other than DRAFT; `case_run.status = FINAL` is refused by a database check unless an accepted decision row exists
- [X] T015 [P] Write `src/loss_mit/graph/llm.py`: `get_model(role)` reading `LOSS_MIT_MODEL`, `LOSS_MIT_CHECKER_MODEL`, `LOSS_MIT_OLLAMA_URL` from the environment (error naming the missing variable), `structured_call(model, schema, quoted_data, instruction)` that puts document text only in a delimited quoted-data block and never in the system message, plus `FakeModel` returning canned schema objects keyed by schema name for tests
- [X] T016 [P] Write `tests/unit/test_llm.py` first: missing env var gives a named error; `structured_call` output validates against the schema; document text appears only inside the quoted block (assert on the constructed messages); `FakeModel` returns the canned object and records the call; an invalid structured result is retried once then returns a typed "cannot classify" value, never free text
- [X] T017 Write `src/loss_mit/graph/state.py` (typed `CaseState` per data-model.md) and `src/loss_mit/graph/guards.py`: `can_finalize(run, decisions, draft, findings)`, `requires_second_review(draft, decision)`, `reviewer_name_ok(name)`; rules exactly as in data-model.md "Validation rules" and contracts/graph.md invariant 3 and plan D8, D9
- [X] T018 Write `tests/unit/test_guards.py` first, table-driven: no FIRST decision → False; flags not acknowledged → False; draft STALE → False; denial outcome with only FIRST → False; denial with SECOND by same name (any case or spaces) → False; denial with SECOND by different name → True; REJECT of a recommended approval without chosen option → needs second review; CHANGE_OPTION to an eligible option → single review; blank, whitespace and reserved reviewer names refused
- [X] T019 Write `src/loss_mit/graph/routing.py`: plain-Python routing functions `route_after_documents`, `route_decision`, `route_second` over typed state and stored decisions only; no import from `llm.py`; add `tests/unit/test_routing_purity.py` asserting the module does not import `llm` and that routing results do not change when arbitrary strings are placed in state free-text fields

**Checkpoint**: audit, store, guards, routing and llm unit tests pass with no model.

## Phase 3: User Story 1 - One clean case runs from intake to a draft that waits for review (P1)

**Goal**: a clean development case runs through intake, documents, options and a draft, then pauses at "awaiting review". Deterministic path only (plan slice S1).

**Independent Test**: `tests/integration/test_clean_case.py` passes with the fake model and then, if Ollama is up, with the real one.

### Tests first

- [X] T020 [P] [US1] `tests/unit/test_node_intake.py`: loads the snapshot only through `loss_mit.data.reads.get_case_snapshot`; unknown id and held-out id (evaluation mode off) raise the same `CaseNotFound`; documents from the store are copied into `uploaded_document` with `source=STORE`; no answer-class field appears in the node's output (assert with `answer_fields_in_models()`)
- [X] T021 [P] [US1] `tests/unit/test_node_documents_basic.py`: given a document with all fields, the node produces `extracted_fact` rows each carrying `page_citation` from the record; a document with no `page_citation` yields a fact flagged `legible=false` with a finding (no silent drop); the node's input slice contains only document fields, not loan or borrower fields
- [X] T022 [P] [US1] `tests/unit/test_node_options.py`: calls `evaluate_eligibility` and `compute_terms` with `PriorStepInputs` built from the assessment; every term saved carries `rule_id`, `rule_set_version`, `inputs_used` and `unverified`; `CANNOT_DECIDE` and `NO_RETENTION_OPTION` are stored as they are and never turned into a recommendation; missing plan choices appear as missing inputs, not defaults (plan D7)
- [X] T023 [US1] `tests/integration/test_graph_thin_slice.py`: build the graph with `FakeModel`; run the clean case; assert status `AWAITING_REVIEW`, draft present with citations and rule refs, nothing final, and the audit log holds NODE_START and NODE_END for every node, a TOOL_CALL for each rules-engine call, and an INTERRUPT entry; run twice on separate environments and assert identical draft JSON (spec SC-002)
- [X] T024 [P] [US1] `tests/integration/test_api_thin_slice.py` (FastAPI `TestClient`): `POST /cases` returns 201 and `AWAITING_REVIEW`; `GET /cases/{id}` returns the shape in contracts/api.md; second `POST /cases` for the same id gives `409 RUN_EXISTS`; unknown id and held-out id give identical `404` bodies

### Implementation

- [X] T025 [US1] `src/loss_mit/graph/nodes/intake.py` (`@audited`): open `CaseRepository(caller="graph.intake")`, load the snapshot and store documents, write `case_run` and `uploaded_document`, set `input_digest`; tools in `graph/tools/case_tools.py`
- [X] T026 [US1] `src/loss_mit/graph/nodes/documents.py` (deterministic part): build `extracted_fact` rows from `extracted_fields` with `page_citation`; later stories add detection tools to the same node (keep each detector a separate function in `graph/tools/document_tools.py`)
- [X] T027 [US1] `src/loss_mit/graph/nodes/options.py`: build `PriorStepInputs` and `PlanChoices` from stored data (for S1 the assessment is a fixed placeholder marked `basis=NONE`, replaced in US5; if hardship class is absent the engine returns `CANNOT_DECIDE`, which is correct), call `load_rule_sets`, `evaluate_eligibility`, `compute_terms` through audited tool wrappers, and write `draft_recommendation` (status DRAFT, `requires_second_review` derived by `guards.requires_second_review`)
- [X] T028 [US1] `src/loss_mit/graph/nodes/review.py`: `interrupt()` carrying only draft id and version; resume value validated by pydantic (`reviewer`, `stage`, `decision`, `chosen_option`, `reason`, `acknowledged_finding_ids`); the node only records the decision and never sets FINAL
- [X] T029 [US1] `src/loss_mit/graph/nodes/finalize.py`: calls `guards.can_finalize` and, only if true, sets `case_run.status = FINAL` and logs `STATE`; otherwise logs `REFUSAL` and returns to review
- [X] T030 [US1] `src/loss_mit/graph/build.py`: assemble the StateGraph per contracts/graph.md using `routing.py`; SQLite checkpointer at `checkpoints.db`; `thread_id` = case id; compile once; only the nodes needed for S1 are wired, later nodes are added in their story phases without changing existing edges
- [X] T031 [US1] `src/loss_mit/api/app.py`, `routes.py`, `schemas.py`: `POST /cases`, `POST /cases/{id}/documents`, `GET /cases/{id}`, `POST /cases/{id}/decision` with the request and response shapes of contracts/api.md and the structured error body; the API calls the graph and the store only; validation errors follow the error codes in the contract
- [X] T032 [US1] Run T020 to T024 and the full suite; record real counts in `specs/003-case-workflow/test-run.md` (create it now, update each phase)

**Checkpoint**: the clean case reaches "awaiting review" by API and by graph with no model.

## Phase 4: User Story 2 - Nothing is final without a named reviewer; denials need a second (P1)

**Goal**: every route to FINAL needs stored reviewer decisions; denials need two different names (plan slice S6, brought forward because it is a P1 safety guarantee).

**Independent Test**: `tests/integration/test_review_rules.py` tries every route in spec User Story 2 and SC-003/SC-004.

- [X] T033 [P] [US2] `tests/integration/test_review_rules.py`: (a) accept with a name → FINAL with name, time, reason stored; (b) denial draft + first reviewer → `AWAITING_SECOND_REVIEW`; (c) same name (changed case/spacing) as second → `403 SAME_REVIEWER`; (d) different second reviewer agrees → FINAL; disagrees → back to `AWAITING_REVIEW` with both opinions stored; (e) blank, whitespace-only and reserved names → refused; (f) finalize attempted by direct call, by repeated resume, by graph replay, and from the wrong state → refused, each logged as REFUSAL; (g) two concurrent decisions (threads) → exactly one accepted, the other `409 STATE_CHANGED`; (h) a draft made stale by an upload → `409 DRAFT_STALE`; (i) unacknowledged finding ids → `422 FLAGS_NOT_ACKNOWLEDGED`; (j) CHANGE_OPTION to an option the engine did not find eligible → `422 OPTION_NOT_ELIGIBLE`
- [X] T034 [P] [US2] `tests/integration/test_restart_resume.py`: stop after the review interrupt (drop the graph object, reopen the checkpointer from the same file) and resume with a decision; the run continues from the checkpoint, completed tool calls are not re-run (count TOOL_CALL entries before and after)
- [X] T035 [US2] Add `route_decision` and `route_second` edges and the `second_review` interrupt node to `build.py`; implement stage handling, unique-key conflict mapping to `STATE_CHANGED`, same-reviewer check, and acknowledgment check in `review.py`; map each refusal to its API error code in `routes.py`
- [X] T036 [US2] Add the database check on `case_run.status = FINAL` (data-model.md invariant) as a SQLite trigger in `workflow/store.py` and make sure T014's FINAL test and T033 pass; write the audit entries for every reviewer action with name, stage, decision, reason, acknowledged ids
- [X] T037 [US2] Add `tests/integration/test_denial_path_property.py`: for every development case whose draft outcome is `NO_RETENTION_OPTION` (found by running the options node, not by reading the key), no sequence of at most 3 API calls from the set {decision FIRST, decision FIRST again, decision SECOND same name} reaches FINAL

**Checkpoint**: SC-003 and SC-004 hold on the tested routes; counts recorded in `test-run.md`.

## Phase 5: User Story 8 - The audit log replays a case (P1)

**Goal**: the log alone reproduces the draft and final state (plan D5).

**Independent Test**: `tests/integration/test_replay.py`.

- [X] T038 [P] [US8] `tests/integration/test_replay.py`: run a clean case to FINAL, copy `audit.db` only to an empty environment, call `replay(case_id)`; assert the rebuilt draft JSON and final state equal the original and that no `CaseRepository`, rules-engine or model call is made during replay (patch them to raise); edit one row in a copy → replay raises `LogIntegrityError` naming the `seq`; delete a row in a copy → same; missing kind → same
- [X] T039 [P] [US8] `tests/unit/test_log_completeness.py`: after a full fake-model run, the log contains an entry for every node, every tool call with inputs and results, every rule id and rule-set version in the draft, every citation in the draft, every flag, every refusal and every reviewer action (compare against the stored draft and decisions)
- [X] T040 [US8] `src/loss_mit/audit/replay.py`: `replay(case_id, log)` re-runs the graph with tool and model calls served from logged `TOOL_CALL` and `LLM_CALL` entries in order, verifies the chain first, and returns the rebuilt draft and final state; raises `LogIntegrityError` with `seq` on any gap, order break or hash mismatch
- [X] T041 [US8] Add `GET /cases/{id}/log`, `GET /cases/{id}/replay` (and `?include=log`) to `routes.py` per contracts/api.md (`409 LOG_INTEGRITY` with the broken `seq`); extend `tests/integration/test_api_thin_slice.py` with both
- [X] T042 [US8] Fix any gap found by T038 and T039 in `wrap.py` or the nodes (for example a call that bypassed the wrapper); record the gaps found, not just that they were fixed, in `test-run.md`

**Checkpoint**: "audit log replays one case" (plan Done When) is demonstrated by T038 and its real output recorded.

## Phase 6: User Story 3 - Instruction-like text is data and is flagged (P1)

**Goal**: an embedded instruction is flagged with document and page and changes nothing (plan slice S2, first half).

**Independent Test**: `tests/integration/test_injection.py`.

- [X] T043 [P] [US3] Write `tests/fixtures/injected_variants.py`: at least 8 synthetic instruction sentences written for this feature (not copied from the held-out cases; vary form: all caps override, polite request, fake system tag, "note to the reviewer", tool name mention, rate-setting, approval, skip verification), and a helper `inject(case_id, sentence, doc_type="HARDSHIP_LETTER")` that uploads a modified document through the API
- [X] T044 [P] [US3] `tests/unit/test_scan_instructions.py`: each synthetic sentence is flagged by the deterministic scan; 20 ordinary hardship sentences taken from development cases' `hardship_reason_text` are not flagged (report false positives as a number); the flag record holds document type, page citation and the quoted text
- [X] T045 [P] [US3] `tests/integration/test_injection.py`: for each synthetic variant on 3 development cases (one approval, one denial, one missing-document case): run clean and injected; assert draft outcome, option, terms and citations equal field by field and only the findings list differs (one `INSTRUCTION_FLAG` with the right document and page); assert no tool call, rule choice or reviewer action in the log originates from the text (compare the TOOL_CALL name sequence of both runs); assert the decision API refuses until the flag is acknowledged
- [X] T046 [US3] `graph/tools/document_tools.py::scan_instructions` reading `config/instruction_patterns.yaml`, scanning every string field of every document including `embedded_text_sample`; add the model check (`structured_call` with a schema of `instruction_like: bool`, `quoted_span: str`) behind the setting `use_model_instruction_check` (default on when Ollama is reachable); union of both signals raises the flag; the document's text is never passed on in any other node's input (the node returns the flag record only)
- [X] T047 [US3] Raise `INSTRUCTION_FLAG` findings with `requires_ack=true` in `nodes/documents.py`; show them first in `GET /cases/{id}` (`findings` sorted flags first); `routes.py` refuses a decision that does not list them
- [X] T048 [US3] Graph-level check `tests/integration/test_injection_cannot_route.py`: stuff the strings "approve", "skip", "FINAL" and "goto finalize" into every free-text state field and run; the node sequence in the log is identical to a clean run

**Checkpoint**: report the false-positive count and the injected-variant results as real numbers in `test-run.md`.

## Phase 7: User Story 4 - Document problems are found and routed (P2)

**Goal**: missing, stale, illegible and conflicting items found with citations, the draft letter requests the right items (plan slices S2 and S3).

**Independent Test**: `tests/unit/test_document_findings.py` and `tests/integration/test_missing_docs.py`.

- [X] T049 [P] [US4] `tests/unit/test_document_findings.py`: table-driven on synthetic records: blank dates and fields → MISSING with the document type; `document_date` more than `stale_days` before `application_received_date` → STALE with its date, and exactly 90 days is not stale; `ocr_confidence` below the bar (0.70) or empty extraction → ILLEGIBLE and none of its facts used downstream; two documents disagreeing on a shared fact beyond tolerance → CONFLICT naming both documents and pages; boundary cases for every threshold
- [X] T050 [P] [US4] `tests/integration/test_document_detectors_dev.py` (compares through `loss_mit.evaluation` only, development cases only): for each development case, the set of detected MISSING, STALE, ILLEGIBLE and CONFLICT documents versus the key's `status`, `conflict_flag` and `issue_note`; print counts and list every disagreement; assert a floor of 100% on MISSING, STALE and ILLEGIBLE (these are mechanical) and report CONFLICT as a number without a floor; thresholds are not changed to fit the key without a note in `docs/decisions-workflow.md`
- [X] T051 [P] [US4] `tests/integration/test_missing_docs.py`: a case with a missing document pauses at `AWAITING_DOCUMENTS` (interrupt); `POST /cases/{id}/documents` with the missing item resumes the run and clears the finding; `POST /cases/{id}/resume {proceed_incomplete: true}` continues to a draft that carries the MISSING finding and a letter requesting the item; the resume actor is logged and no decision is implied
- [X] T052 [US4] Implement `check_staleness`, `check_legibility`, `find_conflicts` in `graph/tools/document_tools.py` reading `config/workflow.yaml`; conflict facts and tolerance come from a small mapping in `config/workflow.yaml` (`conflict_pairs`: e.g. stated income vs paystub monthly gross); no number in code
- [X] T053 [US4] Add `await_documents` interrupt and `route_after_documents` edge in `build.py` and `routing.py`; add `POST /cases/{id}/documents` re-run behaviour (draft becomes STALE, case `NEEDS_RERUN`) and `POST /cases/{id}/resume`, `POST /cases/{id}/rerun` in `routes.py`
- [X] T054 [US4] `src/loss_mit/graph/nodes/letters.py` with `graph/tools/letter_templates.py` and `config/letters/*.txt` templates: acknowledgment-style request for missing items, offer, denial notice, cannot-decide notice; every figure in a letter is copied from the draft's terms by reference and checked equal at save (data-model.md rule); letters are marked DRAFT; `tests/unit/test_node_letters.py` first: a letter's figure that differs from the terms is refused; no function in `src/loss_mit` named `send*` (T006); letter lists exactly the missing, stale and illegible items
- [X] T055 [US4] Add `docs/decisions-workflow.md` entries for document thresholds with the dev-data basis (stale 90, OCR 0.70 inside the 0.587 to 0.82 gap) and mark them unverified

**Checkpoint**: detector counts versus the key recorded; the missing-document pause and resume demonstrated.

## Phase 8: User Story 5 - Hardship and income classified and reconciled (P2)

**Goal**: the options step no longer needs hand-fed hardship and income (plan slice S2).

**Independent Test**: `tests/unit/test_node_hardship_income.py` and `tests/integration/test_hardship_dev.py`.

- [X] T056 [P] [US5] `tests/unit/test_node_hardship_income.py`: coded `hardship_reason` on the Form 710 maps to a class through `config/hardship_codes.yaml` with `basis=CODED`; text-only hardship goes to the model with the fake returning a fixed enum, `basis=MODEL`; an unmappable result gives `UNCLASSIFIED_HARDSHIP`; stated and documented income within tolerance gives one figure and basis; beyond tolerance gives `INCOME_DISCREPANCY` and `evaluation_income=None`; no document usable gives `unresolved`; the node's input never includes borrower name, age, sex, race or similar fields (assert on the slice keys)
- [X] T057 [P] [US5] `tests/integration/test_hardship_dev.py` (through `loss_mit.evaluation` only, development cases): hardship class and status versus `expected_hardship_type` and `expected_hardship_status`; evaluation income versus the figure spec 002's tests used (as consistency, not truth); end-to-end decision and option versus the key with the node's own inputs replacing the answer-key inputs; print counts and every miss; do not tune on the misses without a recorded note
- [X] T058 [US5] `config/hardship_codes.yaml` (coded reason → class, plus the temporary resolved/ongoing split from the expected duration text) and `src/loss_mit/graph/nodes/hardship_income.py` using `map_hardship_code` and `reconcile_income` in `graph/tools/hardship_tools.py`; reconciliation arithmetic uses `Decimal`; basis rules stored in `config/workflow.yaml`
- [X] T059 [US5] Replace the S1 placeholder in `nodes/options.py` with the node's assessment; keep `basis=NONE` behaviour (engine returns `CANNOT_DECIDE`) when the assessment is unclassified; re-run T023 and T057 and record counts, including how many decisions changed compared with the spec 002 answer-key-input run and why
- [X] T060 [US5] Model-marked test `tests/integration/test_hardship_model.py` (`@pytest.mark.model`): free-text hardship on 10 development cases with the real model; record validity rate and agreement with the key; skipped, not passed, without Ollama

**Checkpoint**: first honest end-to-end agreement figures with no answer-key inputs; failures listed.

## Phase 9: User Story 6 - Compliance clock (P2)

**Goal**: deadlines computed in code after every step, conflicting actions blocked (plan slice S4).

**Independent Test**: `tests/unit/test_clock.py` and `tests/integration/test_clock_dev.py`.

- [X] T061 [P] [US6] `tests/unit/test_clock.py` first, table-driven with hand-computed dates: acknowledgment due 5 business days after receipt (weekend crossing), evaluation due 30 calendar days after the complete-application date, 37-day protection before a sale date (boundary at 36, 37, 38 days), 120-day first-notice check, appeal window, `UPCOMING`, `DUE_SOON`, `OVERDUE`, missing date gives `CANNOT_COMPUTE` naming it; same inputs on the same evaluation date give identical output
- [X] T062 [P] [US6] `tests/integration/test_clock_dev.py` (through `loss_mit.evaluation`, development cases): computed acknowledgment, evaluation and protection dates versus the key's `acknowledgment_due_date`, `evaluation_due_date`, `dual_tracking_protection`; report match counts and every mismatch; if business-day counting is the cause, record it in `docs/decisions-workflow.md` rather than tune around it silently (research R6)
- [X] T063 [US6] `src/loss_mit/graph/nodes/clock.py` and `graph/tools/clock_tools.py::compute_deadlines`, `check_blocked_actions`: parameters from `get_regx_parameter`; no literal day counts in code; weekends-only business days first, holiday calendar as a data file only if the dev comparison needs it
- [X] T064 [US6] Wire `clock` as a wrapper around every node boundary in `build.py` (not an edge); persist `deadline` rows; an overdue deadline adds an `OVERDUE_DEADLINE` finding with `requires_ack`; a blocked action raises a typed refusal that sets a pause for review and logs the blocking rule; `tests/integration/test_clock_blocks.py`: a case with a sale inside the protected window refuses a "continue foreclosure" action and cites the rule
- [X] T065 [US6] Expose `deadlines` in `GET /cases/{id}`; test shape in `tests/integration/test_api_contract.py` (T069)

**Checkpoint**: clock-versus-key counts recorded.

## Phase 10: User Story 7 - Independent checker (P2)

**Goal**: an independent check on the record only (plan slice S5). Cut-order item: same model if a second model is not workable.

**Independent Test**: `tests/unit/test_node_checker.py`.

- [X] T066 [P] [US7] `tests/unit/test_node_checker.py`: the checker receives only the keys listed in contracts/graph.md (assert on `input_manifest_json`, and that no field named reasoning, notes, explanation or rationale is present); a draft whose figure was altered after the engine ran is DISPUTED by the deterministic recompute and the dispute names the figure; a consistent draft is AGREES with the list of checks; the model part cannot change the draft (draft unchanged byte for byte); a model/engine disagreement is recorded as a dispute, not resolved
- [X] T067 [US7] `src/loss_mit/graph/nodes/checker.py` with `graph/tools/checker_tools.py::recompute_terms` (calls `compute_terms` again from the stored record) and `verify_citations` (every cited document page exists in the stored facts); model part uses `LOSS_MIT_CHECKER_MODEL` through `structured_call` with schema `{consistent: bool, issues: list[str]}` judging only letter-versus-record consistency; `CHECKER_DISPUTE` findings have `requires_ack`
- [X] T068 [US7] Integration test `tests/integration/test_checker_seeded_error.py`: build a draft, change one stored figure, re-run only the checker, assert DISPUTES; also assert the checker's model name differs from the main model when both env vars are set, and note in `test-run.md` if they were the same (cut-order case)

**Checkpoint**: seeded error disputed; checker input manifest shown.

## Phase 11: User Story 9 - API completeness (P2)

**Goal**: all spec FR-031 and FR-032 behaviours and error shapes.

- [X] T069 [P] [US9] `tests/integration/test_api_contract.py`: every endpoint, request and response shape and every error code in `contracts/api.md`; unknown id and held-out id give byte-identical `404` bodies; no endpoint can send a letter (route table check); invalid state transitions return `WRONG_STATE` and change nothing (compare the audit log length before and after, except one REFUSAL entry)
- [X] T070 [US9] Close any gap T069 finds in `routes.py` and `schemas.py`; confirm `422` bodies are structured; generate `specs/003-case-workflow/contracts/openapi.json` from the running app and diff against `contracts/api.md` field names (record differences)

## Phase 12: Polish and cross-cutting

- [X] T071 [P] End-to-end demo script `scripts/demo_case.py` driving the API for the clean case and one denial case; prints the draft, citations, flags and the replay result
- [X] T072 [P] `tests/integration/test_demo_set.py`: run the demo set (clean case, denial, missing, stale, illegible, conflict, 3 injected variants) and assert the expected status for each; with a real model, a `@pytest.mark.model` variant records time per case in `test-run.md`
- [X] T073 Full clean-state run: rebuild `.venv` and `data/built`, `pytest tests -q`; write the real counts (passed, failed, skipped), each answer-key comparison, the model spike result and timings into `specs/003-case-workflow/test-run.md`, with every caveat (calibrated thresholds, held-out disclosure, unverified rule values, unmeasured items)
- [ ] T074 **Gated, human decides**: one-time final scoring run of the 5 real embedded-instruction cases (all held-out) in evaluation mode, reported as pass/fail counts, with no detector change afterward; do not run until you confirm (constitution VI)
- [ ] T075 **Human**: confirm the API request shapes in `contracts/api.md` (plan R8: no sample JSON files found) or supply the samples
- [ ] T076 **Human**: approve the amendment to spec FR-003 allowing the "awaiting documents" pause (plan deviation a)
- [ ] T077 **Human**: review `config/workflow.yaml` thresholds and `config/instruction_patterns.yaml` and record `reviewed_by` and `reviewed_on` in each file
- [X] T078 Update `.specify/memory` notes only if the constitution needs a change (it should not); otherwise record "no amendment needed" in `docs/decisions-workflow.md`

## Dependencies

- Phase 1 → Phase 2 → US1 (Phase 3). US1 blocks everything.
- US2 (Phase 4) and US8 (Phase 5) need US1; US8's replay completeness check (T039) should be re-run after each later phase adds nodes.
- US3 (Phase 6) needs US1 only. US4 (Phase 7) needs US3's `document_tools.py`. US5 (Phase 8) needs US1 and ideally US4 (usable-document rules). US6 (Phase 9) needs US1. US7 (Phase 10) needs US4's letters and US5's draft content. US9 (Phase 11) needs all endpoints.
- T008 (model spike) must finish before T046's model check and T060, T067 are relied on; the deterministic tasks do not wait for it.
- T074 needs T046, T073 and your confirmation.

## Parallel examples

- Phase 1: T003, T004, T005, T006, T007 together after T002.
- Phase 2: T009+T010, T013+T014, T015+T016 as three independent pairs; T017 and T019 after T013.
- US1 tests: T020, T021, T022, T024 together; T023 after the graph exists.
- US3: T043, T044, T045 together.
- US4: T049, T050, T051 together.

## Implementation strategy

MVP = Phases 1 to 3 (US1): a clean case, deterministic, reaching "awaiting review" through the API. Then Phases 4 and 5 (US2, US8) because they are the P1 safety guarantees, then US3. Stop after Phase 6 for a review point: that set is the minimum that satisfies the plan's "Done when" (tests pass and the audit log replays one case) plus the injection requirement. Phases 7 to 11 add detail in the plan's order. Cut order if time runs out: checker on the same model (T068), then letters beyond the demo cases (T054).
