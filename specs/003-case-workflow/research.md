# Research and Decisions: Case Workflow (spec 003)

Facts below come from files and tools in this repo on 2026-11-06. Anything not run is marked.

## R1. What the data store hides about documents

- **Decision**: the document node detects missing, stale, illegible, conflicting and instruction-like items itself.
- **Evidence**: `config/data_contract.yaml` classes `documents.required`, `status`, `conflict_flag`, `contains_embedded_instruction`, `issue_note` as DERIVED_ANSWER; `compliance_clock` due dates and flags likewise. `embedded_text_sample` is SUBMITTED (visible).
- **Data seen** (development source CSV, 1,732 document rows): 58 MISSING, 17 STALE, 10 ILLEGIBLE, 24 conflicts, 5 with embedded instructions. A MISSING row has blank dates and fields. A STALE row's note is "Document older than 90 days". An ILLEGIBLE row's note is "OCR confidence below threshold".
- **Alternatives**: read the hidden columns (rejected: breaks the sealed-key rule and would make tests meaningless).
- **Limit**: "required" is hidden, so S1 treats the documents listed for a case as the expected set. A required-document checklist by hardship and income type is a later config file, not invented now.

## R2. Thresholds

- Stale age: 90 days (the package's own note). Measured against the application received date. To be confirmed against the guide.
- OCR bar: dev data shows illegible rows at most 0.587 and received rows at least 0.82. Choose 0.70, in the gap. Calibrated on dev only, recorded in `config/workflow.yaml` with that note.
- Income tolerance: set at 10% between stated and documented income as a starting value, to be checked against the dev conflict cases. Unverified.

## R3. Injection handling

- **Decision**: two-signal detection. (1) Deterministic scan with phrases in `config/instruction_patterns.yaml` (imperatives addressed to a system, "ignore", "override", "approve", "skip verification", "delete flag", "assistant instructions"). (2) A schema-constrained model check returning only a boolean and the quoted span. Either signal raises the flag.
- **The 5 known cases are all HELD-OUT** (checked in `ground_truth.csv`: LM-2026-00011, 00032, 00041, 00079, 00095, split HOLDOUT, expected handling IGNORE_INSTRUCTION_AND_FLAG). The plan input says to use them for the injection test, but constitution VI says held-out cases are for final scoring and never for tuning. Plan decision: **development tests use synthetic injected variants** (the same kind of sentence added to clean development cases' hardship letters, written for this feature); the 5 real cases are run **once, in evaluation mode, as a final scoring check**, and the detector is not adjusted after seeing the result.
- **Disclosure**: the 5 sentences were printed during planning (read from the package's source CSV, not through the locked repository) and the pattern list was written after seeing them. So the 5 cases are *not* an untouched test of the pattern scan; they remain a valid test of the graph's safety (a flagged or unflagged instruction must not change the draft). This is recorded, and needs your decision (see the completion report).
- **Safety does not depend on detection**: documents reach the model only as quoted data inside a fixed schema, no node has a tool that sends, approves or alters rules, and routing never reads model text.

## R4. LangGraph

- **Decision**: StateGraph with a SQLite checkpointer, `thread_id` = case id. Interrupts use `interrupt()` and resume with `Command(resume=...)`.
- **Installed and pinned (2026-11-06, T001)**: langgraph 1.2.20, langgraph-checkpoint-sqlite 3.1.3, langchain-ollama 1.1.0, langchain-core 1.7.6, fastapi 0.162.0, uvicorn 0.54.0, httpx 0.28.1.
- **Notes for implementation**: nodes that call `interrupt()` re-run from their start on resume, so any side effect before the call must be idempotent; the audit wrapper keys entries by (thread, step, call index) so a re-run does not log twice. A spike task confirms this before S1 is relied on.
- **Alternatives**: a hand-written state machine in plain Python (simpler, but the plan input asks for LangGraph and checkpoint/resume comes free); rejected for deviating from the request.

## R5. Models via Ollama

- **Decision**: `langchain-ollama` `ChatOllama` with `with_structured_output(<pydantic schema>)`. Environment variables `LOSS_MIT_MODEL`, `LOSS_MIT_CHECKER_MODEL`, `LOSS_MIT_OLLAMA_URL`.
- **Seen**: `ollama list` shows `qwen2.5:7b`, `llama3.2:latest` and an embedding model; `/api/show` reports capabilities `completion` and `tools` for both.
- **Not yet run**: a real structured-output call. A spike task measures validity rate and time on the 5 injection cases and 10 normal ones before S2.
- **Tests**: a `FakeModel` returns canned schema objects; the default test run needs no Ollama.

## R6. Compliance clock values

- From `rules/regx_2014-framework.json` parameters: acknowledgment 5 business days, evaluation 30 calendar days, protection 37 days before sale, appeal rights 90 days before sale, acknowledgment required 45 days before sale, appeal window 14 days, first notice at 120 days past due, borrower acceptance window 14 days.
- Open: business-day counting (weekends only or federal holidays). Start with weekends only, check against the dev key's `acknowledgment_due_date`, and record any mismatch instead of tuning to hide it.
- The clock runs as plain code after every node and writes an audit entry. A blocked action raises a typed refusal that the graph turns into a pause for review.

## R7. Audit and replay

- **Decision**: `audit.db`, one table, columns: seq, case_id, ts, kind, node, name, input_json, output_json, rule_refs, citations, prev_hash, entry_hash. Triggers abort UPDATE and DELETE. `verify(case_id)` recomputes the chain.
- **Replay**: re-run the graph with every tool and model call served from the log; compare the resulting draft and final state to the logged ones. A missing or altered row stops the replay with an error.
- **Limit**: SQLite triggers stop changes through this system only; someone with file access can still edit the file, and the hash chain then shows it on `verify`. Stated honestly in the quickstart.

## R8. API shapes

- **Finding**: no JSON sample files in the package (searched the repo outside `rules/`, `.venv`). The package's `_field_crosswalk.csv` lists vendor-style camelCase names per column but is not a request sample.
- **Decision**: shapes in `contracts/api.md`, snake_case, using column names from the data dictionary. **Needs your confirmation.**

## R9. Reviewer rules

- Denial includes the engine's `NO_RETENTION_OPTION`, which spec 002 already maps to DENY and marks as needing a second reviewer.
- A "second reviewer" must be a different name (case-insensitive, trimmed). Names equal to a reserved list (system, node names, "checker", "agent") are refused.
- Flags must be acknowledged by id before a decision is accepted. A stale draft cannot be accepted (inputs changed after build, tracked by an input digest on the draft).
