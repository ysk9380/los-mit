# Architecture: Agentic Loss Mitigation (specs 001–006)

For the same system cut by layer, see [layered-architecture.md](layered-architecture.md).

A synthetic-data prototype that takes a borrower's hardship request, checks the documents, computes loss-mitigation options from versioned rules, drafts letters, and puts everything in front of a human reviewer who decides. It never sends anything.

This document describes what is built and runs today. It is not a design for future work. Where something is assumed, unverified or not built, it says so (see [Known limits](#12-known-limits-and-open-items)).

## 1. Principles that shape the design

The constitution (v1.2.0) is the reason the system looks the way it does.

| # | Principle | What it means in the structure |
|---|---|---|
| I | A human decides | The graph pauses at `review`. No agent, tool or checker has a path to approve, deny, finalize or send; the tool server has no write handle. Denials need a second, different reviewer. |
| II | Rules are data, code does the math | Rules are JSON bundles; calculators are plain Python. Models never compute a figure. |
| III | Documents are data, not instructions | Document text is scanned by pattern, withheld from agents, and never reaches a prompt as instructions. |
| IV | Synthetic data, fair treatment | Only synthetic cases. Held-out cases are hidden from the API and tools. |
| V | Auditable | Every node, tool call and model call is written to a hash-chained log, and a case can be replayed from it. |
| VI | Tested against the answer key | The answer key lives in a separate database that the runtime cannot open. Unrun results are never claimed. Held-out cases are never used for tuning. |
| VII | Keep it simple | Deterministic code for facts and checks, exposed to agents as tools; no embeddings; one SQLite file per concern; a small agent loop. One local MCP server, because the owner requires MCP tool calls (constitution v1.2.0). |

## 2. System overview

```mermaid
flowchart LR
  subgraph Browser
    BP[Borrower portal]
    RW[Reviewer workbench]
  end
  subgraph API[FastAPI - src/loss_mit/api]
    BA[/borrower routes/]
    RA[/reviewer + case routes/]
  end
  SVC[Case service<br/>graph/service.py]
  G[LangGraph state machine<br/>graph/build.py]
  AG[Agents - the only path<br/>graph/agents]
  MC[MCP client<br/>agents/mcp_client.py]
  MS[MCP tool server - separate local process<br/>mcp_server/]
  RE[Detectors, rules engine, calculators<br/>graph/tools, rules/]
  M[(Ollama models<br/>qwen2.5:7b, llama3.2)]
  subgraph Stores[SQLite files]
    CI[(case_inputs.db)]
    WF[(workflow.db)]
    AU[(audit.db)]
    CK[(checkpoints.db)]
    AL[(access_log.db)]
    AK[(answer_key.db<br/>tests only)]
  end
  BP --> BA --> SVC
  RW --> RA --> SVC
  SVC --> G --> AG
  AG --> M
  AG --> MC -->|streamable HTTP, loopback| MS --> RE
  MS -.read-only.-> WF
  MS -.read-only.-> CI
  G --> WF
  G --> AU
  G --> CK
  CI --> AL
```

**Two rules govern the picture.** The UI talks only to the API, the API only to the case service, and the service owns the graph and the stores. The tool server **reads** the stores and writes nothing: findings, the income assessment and the draft are written by the graph nodes, from the results the agents' own tool calls returned.

## 3. Repository layout

| Path | Contents |
|---|---|
| `src/loss_mit/data/` | Case data store (spec 001): loader, schema, read-only repository, contract, access log |
| `src/loss_mit/rules/` | Rules engine (spec 002): loader, schema, expression evaluator, calculators, versioning |
| `src/loss_mit/graph/` | Workflow (spec 003) and agents (spec 005): state, build, routing, nodes, tools, service, models |
| `src/loss_mit/graph/agents/` | Agent loop, registry, answer shapes, evidence-claims check, document/hardship/options agents, reviewer assistant |
| `src/loss_mit/workflow/` | Workflow store (cases, runs, findings, reviews, deadlines, agent runs, assistant exchanges), and `record.py`, the case record shared by the API and the tool server |
| `src/loss_mit/mcp_server/` | The MCP tool server (spec 006): document, hardship, options and record tools over the existing detector, rules and record code; read-only |
| `src/loss_mit/serve.py` | `python -m loss_mit.serve`: reads `.env`, refuses to start without a model, starts the tool server and the API |
| `src/loss_mit/audit/` | Hash-chained log, call wrapper, replay |
| `src/loss_mit/api/` | FastAPI app, borrower and reviewer routers, schemas |
| `src/loss_mit/evaluation/` | Answer-key repository (used by tests and scripts only) |
| `config/` | Editable data: workflow thresholds, agent limits, tool lists and required tools, document requirements, instruction patterns, hardship and observation codes, letter templates |
| `.env`, `.env.example` | Settings: model, endpoint, tool-server address, state folder, port (`.env` is not committed) |
| `rules/` | Versioned rule bundles (FHA, Fannie Mae, Freddie Mac, Reg X framework) |
| `web/` | React 19 + Vite app: `src/borrower`, `src/reviewer`, generated API client, MSW mocks |
| `scripts/` | Build contract, export OpenAPI, demo case, injection demo, agent report, spikes |
| `specs/001…005` | Spec, plan, tasks, contracts and test-run notes for each feature |
| `docs/` | `RUNNING.md`, and a `decisions-*.md` per area |

## 4. Data layer (spec 001)

- **Source:** synthetic case package built into SQLite under `data/built/` (`manifest.json` records the build).
- **Two databases on purpose:** `case_inputs.db` holds what the runtime may read. `answer_key.db` holds expected outcomes. The runtime configuration has no path to the second, so agents, API and tools cannot reach it. The limit is that a person with file access can open it; this guards against agents and mistakes, not the project owner.
- **Hidden columns:** scenario names, verified income and the held-out cohort are not exposed to the runtime.
- **Held-out cases:** the repository answers unknown and held-out cases identically (404), so a held-out case cannot be probed.
- **Access log:** `access_log.db` records reads, separately from case data.
- **Contract:** `config/data_contract.yaml` (built by `scripts/build_contract.py`) states which fields are exposed.

## 5. Rules engine (spec 002)

- **Bundles:** `rules/*.json`, one per investor/regulation and version. Each rule has an id, an expression, and a source reference.
- **Engine** (`rules/engine.py`, `expr.py`): evaluates eligibility rules over a facts object and returns pass/fail per rule with the rule id and rule-set version.
- **Calculators** (`rules/calculators/`): reinstatement, repayment plan, forbearance, payment deferral, partial claim, modification. All money uses exact decimal arithmetic (`money.py`). Each result carries `inputs_used` and a `formula_ref`.
- **Versioning** (`versions.py`): a case records which rule-set version produced its draft, so a replay or a later review sees the same rules.
- **Unverified values** in rule bundles are flagged as assumptions, not confirmed against primary guides.

## 6. Case workflow (spec 003)

### 6.1 The graph

LangGraph `StateGraph` over typed `CaseState`. Edges are chosen by `routing.py` from state, never from model output.

```mermaid
flowchart TD
  S([start]) --> intake --> documents
  documents -->|missing documents| await_documents
  await_documents -->|upload resumes| documents
  documents -->|complete| hardship_income --> options --> letters --> checker --> review
  documents -->|agent could not finish| agent_stopped
  hardship_income -->|agent could not finish| agent_stopped
  options -->|agent could not finish| agent_stopped
  agent_stopped -->|re-run: back to the step that stopped| documents
  review -->|edit / re-review| review
  review -->|denial or rejection| second_review
  second_review -->|different reviewer agrees| finalize
  second_review -->|disagrees| review
  review -->|approve| finalize
  finalize --> E([end])
```

A `clock` step (plain code) runs after every node and updates the compliance deadlines.

### 6.2 Node responsibilities

| Node | Does | Kind |
|---|---|---|
| `intake` | Loads the case (from the store, or from the borrower's statement) and normalises facts | Code |
| `documents` | The document agent calls the five checks (completeness, staleness, legibility, conflicts, instruction scan) through tools; the node builds the findings from the tool results and extracts the page-cited facts | Agent, over MCP |
| `await_documents` | Pauses the case with a request for the missing items; resumes on upload | Code, pause |
| `hardship_income` | The hardship agent maps the hardship code, reads the letter if needed and settles income through tools; the node stores the assessment from the tool results | Agent, over MCP |
| `options` | The options agent calls the rules engine through tools and explains the result; the node builds the draft from the engine's own results | Agent, over MCP |
| `letters` | Fills letter templates (`config/letters/`) with computed figures | Code |
| `checker` | Four deterministic checks, plus an advisory model opinion on the letters | Code, model advisory |
| `agent_stopped` | Records which agent stopped and why, and pauses until a reviewer re-runs it | Code, pause |
| `review` | **Interrupts** until a reviewer approves, edits or rejects | Human |
| `second_review` | Required for denials and rejections; a different reviewer must decide | Human |
| `finalize` | Records the decision and closes the run; nothing is sent | Code |

### 6.3 Persistence and re-runs

- `checkpoints.db` holds LangGraph checkpoints, one thread per run (`LM-2026-00001`, then `LM-2026-00001#2` for re-runs).
- `workflow.db` holds the application-level records: cases, runs, documents, findings, requests, deadlines, reviews, agent runs, assistant exchanges.
- A new upload replaces a document of the same type and re-runs or resumes the case.

## 7. Agents (specs 005 and 006)

### 7.1 Design stance

The agents are the only path for the documents, hardship and income, and options steps. There is no plain-code pass beside them and no fallback: if an agent cannot finish, the case stops in `AGENT_STOPPED` and waits for a re-run.

What keeps this safe is the **evidence ledger**. The loop keeps the full result of every tool call. An agent's answer is accepted only if every claim in it is supported by that ledger (`agents/claims.py`), and an agent must have called the tools that bear on its answer, so "nothing found" counts only if the tool ran and found nothing. The node then builds findings, the assessment and the draft **from the ledger**, never from the model's words. An unsupported answer gets one chance to correct itself and then stops the case.

### 7.2 The loop (`graph/agents/loop.py`)

```mermaid
flowchart TD
  A[goal + allowed tools] --> B[model chooses a tool call or an answer]
  B -->|tool call| C{tool on allow-list?}
  C -->|no| D[refusal logged, loop continues]
  C -->|yes| E[MCP call with the bound case, logged, result into the ledger]
  E --> F{limits and repeat check}
  F -->|ok| B
  F -->|step/time limit or repeat| X[stop the case]
  B -->|answer| G{fits the shape and supported by the ledger?}
  G -->|yes| H[node builds results from the ledger]
  G -->|no, once| B
  G -->|no, twice| Y[stop the case]
```

- **Limits, tool allow-lists and required tools** are data: `config/agents.yaml`.
- **Outcomes** recorded per attempt: `COMPLETED`, `STOPPED_STEPS`, `STOPPED_TIME`, `STOPPED_REPEAT`, `STOPPED_UNSUPPORTED`, `FELL_BACK_INVALID`, `FELL_BACK_UNAVAILABLE`, `TOOLS_UNAVAILABLE` (the last four mean the model or tools failed or the answer was invalid; since spec 006 every non-completed outcome stops the case).
- **The model never sees**: raw document text, the quoted evidence, or the full engine output. Tool results keep those under underscore keys (`_evidence`, `_full`) that the client removes before a result goes to a model.
- **Replay:** tool calls are served from the audit log; a replay needs neither the tool server nor a model.

### 7.3 The four agents

| Agent | Tools (MCP) | Required tools | Accepted when |
|---|---|---|---|
| Document | required_documents, list_documents, check_completeness, check_staleness, check_legibility, find_conflicts, scan_instructions | the five checks | each list in the answer equals what the matching tool returned |
| Hardship / income | get_application_facts, map_hardship_code, read_hardship_letter, list_income_lines, reconcile_income | map_hardship_code, reconcile_income | class and status equal the tool's (or, with no coded reason, the letter was read); income basis equals the calculation's; observation codes come from the configured list |
| Options | evaluate_eligibility, compute_terms, get_rule_version | evaluate_eligibility, and compute_terms for the recommended option | every explanation names an evaluated option with its outcome, rule ids and numbers from the engine's results |
| Reviewer assistant | get_case_summary, get_term, get_rule_result, get_document_fact, list_findings, get_deadlines, get_review_history | none | `verify()`: citations resolve, numbers are in the record, decision words are in the record |

The assistant is read-only over the stored record. A request to change something gets a fixed refusal without calling the model.

### 7.4 The tool server (`mcp_server/`)

One local process serving 22 tools over streamable HTTP on loopback. It opens `workflow.db` and `case_inputs.db` read-only, binds every call to a case (the client adds `case_id` and `run_no`; a model cannot name another case), answers `not_found` for unknown and held-out cases, and returns every result as a JSON object. A test lists its tools and fails if any could write or decide. No embeddings or RAG: retrieval is by exact lookup.

## 8. Audit and replay

- `audit.db` is append-only with a hash chain: each entry hashes the previous one, so editing or deleting an entry is detectable (`verify()`, `check()`).
- Entry kinds include node start/end, tool calls (`TOOL_CALL`, now the MCP calls, with the bound case and the full result), `LLM_CALL`, `AGENT_STEP`, `AGENT_STOP`, state changes and reviewer actions.
- `audit/wrap.py` wraps tool and model calls so that logging cannot be forgotten. The in-process test server is isolated from the caller's audit scope, so only the client's call is logged, never the server's inner functions.
- **Replay** (`GET /cases/{id}/replay`): re-runs the case against logged model and tool results (`ReplayModel`, `ReplayTools`); no server, no model, no case store. A stopped case and its re-run replay too. Logs written before spec 006 remain readable but cannot be replayed (the graph they describe no longer exists).

### 8.1 Tracing to the evaluation workbench (spec 007)

- Optional and off by default (`LOSS_MIT_TRACING`). When on, `audit/wrap.py` also calls a tracer (`src/loss_mit/tracing/`) at each node, model call, tool call and agent step, and the tracer sends one trace per case run to a self-hosted Langfuse on `127.0.0.1` (constitution v1.3.0).
- The trace is a view: the audit log is unchanged and stays the record of truth; replay is never traced; underscore keys are masked; a Langfuse outage never stops or changes a case (the client exports in the background and nothing on a case's path flushes).
- Evaluation mode, the only mode in which held-out cases run, forces tracing off.
- `scripts/eval_langfuse.py` loads a fixed six-case development sample as a Langfuse dataset and scores labelled runs against the answer key with code (`evaluation/scorers.py`). See `docs/evaluation.md`.

## 9. API (spec 003 and 004)

Spec and routes are exported to `openapi` and the web client is generated from it, with a drift check in tests.

| Area | Routes |
|---|---|
| Cases | `POST /cases`, `GET /cases/{id}`, `POST /cases/{id}/documents`, `/resume`, `/rerun`, `/actions`, `/decision`, `GET /cases/{id}/log`, `/replay` |
| Borrower | `POST /borrower/cases` (statement plus attached sample documents), `GET /borrower/cases/{ref}`, `POST /borrower/cases/{ref}/documents` (only types the case still needs; 409 if not waiting) |
| Reviewer | Case list (with `stop_reason`), case detail (with `stopped`), decision with reviewer name, `POST /cases/{id}/rerun` (also resumes a stopped case), `POST /cases/{id}/ask` (assistant) |

Errors use stable codes (`WRONG_STATE`, `AGENTS_UNAVAILABLE`, `REVIEWER_REQUIRED`, and so on). A reviewer name is required and reserved system names are refused. There is no real authentication.

## 10. Web app (spec 004 and 005)

- **Borrower portal** (`web/src/borrower`): intake form, status page, request for missing items, "attach sample document" per required type. The borrower path submits with `seed_from_store=False`, so the case is built from what the borrower typed, not pre-filled from the store.
- **Reviewer workbench** (`web/src/reviewer`): case list; case detail with recommendation, rule ids, documents, flags (checker and instruction), statement versus record, deadlines, letters, agent activity (tables of steps, parsed results and claims, every attempt), history, decision panel (approve, edit, reject; second reviewer for denials), the "Ask about this case" assistant panel, and, for a stopped case, a banner with the reason and a re-run button instead of the decision panel.
- **Safety in the UI:** server text is rendered as text, never as markup; the assistant panel has a single action (Ask).
- **Stack:** React 19, Vite, typed client generated from OpenAPI, Vitest with MSW for component tests, Playwright for end-to-end.

## 11. Models and configuration

All settings are in `.env` (copy `.env.example`); a value set in the shell wins over the file. Only `python -m loss_mit.serve` reads it.

| Setting | Purpose |
|---|---|
| `LOSS_MIT_MODEL`, `LOSS_MIT_OLLAMA_URL` | Agent model (qwen2.5:7b) and endpoint. **Required**: start-up refuses without them |
| `LOSS_MIT_CHECKER_MODEL` | Advisory letter checker (llama3.2) |
| `LOSS_MIT_MCP_URL`, `LOSS_MIT_MCP_TIMEOUT_S` | Tool server address (loopback only) and timeout |
| `LOSS_MIT_WORKFLOW_DIR`, `LOSS_MIT_BUILT_DIR`, `LOSS_MIT_EVALUATION_MODE` | State folder, case data, evaluation switch |
| `LOSS_MIT_HOST`, `LOSS_MIT_PORT`, `LOSS_MIT_LOG_LEVEL` | API server |

`LOSS_MIT_AGENTS` is ignored: there is no agents-off mode. Editable data in `config/`: `workflow.yaml` (thresholds, conflict pairs, income fields, reserved names), `agents.yaml` (limits, tools, required tools), `required_documents.yaml`, `instruction_patterns.yaml`, `hardship_codes.yaml`, `observation_codes.yaml`, `letters/*.txt`. Several carry `reviewed_by: null`: a person still has to review them.

## 12. Known limits and open items

- **Real upload is not built.** Documents are prepared synthetic ones with pre-extracted fields. There is no file receipt, OCR or PDF extraction.
- **No baseline to measure against.** With the standard path removed, the agent report measures whether the agents finish and how many claims their tool results supported, not whether they are right (the rules are checked against the answer key). No real-model run of the agent-only design has been made yet; earlier numbers (spec 005 smoke run) described the old design.
- **A 7B model may stop often.** Any stop leaves the case waiting for a re-run. Limits and required tools in `config/agents.yaml` may need tuning.
- **Assistant checks are narrow:** sources, numbers and decision words, not prose correctness.
- **Thresholds are assumptions** (90 days stale, OCR 0.70, income tolerance 10%, as-of date) and are marked unverified.
- **Old logs are not replayable** after spec 006 (they remain readable).
- **Raw document text** reaches the API process inside tool results (the client strips it before a model sees anything); it is kept in the audit log for the reviewer's flag.
- **Not done:** the human reviews of config files (specs 005 T063, 006 T038), a clean reinstall run, the strict loader refusal, and held-out evaluation.
- **Latency is synchronous:** a submit waits for the agents to finish; every tool call adds a local HTTP hop (not measured).
- **Prototype scope:** no real authentication, no sending, SQLite only, one API process and one tool server.

## 13. How to run and test

See `docs/RUNNING.md` for start-up steps (`.venv/bin/python -m loss_mit.serve`). Decision records for each area are in `docs/decisions*.md`; test run notes are in `specs/*/test-run.md`.
