# Architecture: Agentic Loss Mitigation (specs 001–005)

A synthetic-data prototype that takes a borrower's hardship request, checks the documents, computes loss-mitigation options from versioned rules, drafts letters, and puts everything in front of a human reviewer who decides. It never sends anything.

This document describes what is built and runs today. It is not a design for future work. Where something is assumed, unverified or not built, it says so (see [Known limits](#12-known-limits-and-open-items)).

## 1. Principles that shape the design

The constitution (v1.1.0) is the reason the system looks the way it does.

| # | Principle | What it means in the structure |
|---|---|---|
| I | A human decides | The graph pauses at `review`. No agent, tool or checker has a path to approve, deny, finalize or send. Denials need a second, different reviewer. |
| II | Rules are data, code does the math | Rules are JSON bundles; calculators are plain Python. Models never compute a figure. |
| III | Documents are data, not instructions | Document text is scanned by pattern, withheld from agents, and never reaches a prompt as instructions. |
| IV | Synthetic data, fair treatment | Only synthetic cases. Held-out cases are hidden from the API and tools. |
| V | Auditable | Every node, tool call and model call is written to a hash-chained log, and a case can be replayed from it. |
| VI | Tested against the answer key | The answer key lives in a separate database that the runtime cannot open. Unrun results are never claimed. Held-out cases are never used for tuning. |
| VII | Keep it simple | Plain functions, no embeddings, no MCP, one SQLite file per concern, a ~130-line agent loop. |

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
  AG[Bounded agents<br/>graph/agents]
  TL[Tools - plain Python<br/>graph/tools]
  RE[Rules engine + calculators<br/>rules/]
  M[(Ollama models<br/>qwen2.5:7b, llama3.2)]
  subgraph Stores[SQLite files in data/built]
    CI[(case_inputs.db)]
    WF[(workflow.db)]
    AU[(audit.db)]
    CK[(checkpoints.db)]
    AL[(access_log.db)]
    AK[(answer_key.db<br/>tests only)]
  end
  BP --> BA --> SVC
  RW --> RA --> SVC
  SVC --> G --> TL --> RE
  G --> AG --> TL
  AG --> M
  G --> CI
  SVC --> WF
  G --> AU
  G --> CK
  CI --> AL
```

**One rule governs the picture:** the UI talks only to the API, the API only to the case service, and the service owns the graph and the stores. The browser never touches the graph or a database.

## 3. Repository layout

| Path | Contents |
|---|---|
| `src/loss_mit/data/` | Case data store (spec 001): loader, schema, read-only repository, contract, access log |
| `src/loss_mit/rules/` | Rules engine (spec 002): loader, schema, expression evaluator, calculators, versioning |
| `src/loss_mit/graph/` | Workflow (spec 003) and agents (spec 005): state, build, routing, nodes, tools, service, models |
| `src/loss_mit/graph/agents/` | Agent loop, registry, answer shapes, validators, document/hardship/options agents, reviewer assistant |
| `src/loss_mit/workflow/` | Workflow store (cases, runs, findings, reviews, deadlines, agent runs, assistant exchanges) |
| `src/loss_mit/audit/` | Hash-chained log, call wrapper, replay |
| `src/loss_mit/api/` | FastAPI app, borrower and reviewer routers, schemas |
| `src/loss_mit/evaluation/` | Answer-key repository (used by tests and scripts only) |
| `config/` | Editable data: workflow thresholds, agent limits, document requirements, instruction patterns, hardship and observation codes, letter templates |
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
  review -->|edit / re-review| review
  review -->|denial or rejection| second_review
  second_review -->|different reviewer agrees| finalize
  second_review -->|disagrees| review
  review -->|approve| finalize
  finalize --> E([end])
```

A `clock` step runs after every node (plain code): it computes compliance deadlines and marks them due soon or overdue.

### 6.2 Node responsibilities

| Node | Does | Kind |
|---|---|---|
| `intake` | Loads the case (from the store, or from the borrower's statement) and normalises facts | Code |
| `documents` | Completeness, staleness (90 days), legibility (OCR confidence ≥ 0.70), cross-document conflicts, instruction-text scan, plus the Document agent | Code, then agent |
| `await_documents` | Pauses the case with a request for the missing items; resumes on upload | Code, pause |
| `hardship_income` | Maps the hardship reason to a code, reconciles income lines, flags the borrower's statement versus the record | Code, then agent |
| `options` | Runs eligibility rules and calculators, picks a recommendation | Code, then agent |
| `letters` | Fills letter templates (`config/letters/`) with computed figures | Code |
| `checker` | An advisory model reads the draft letters and raises flags; it cannot change them | Model (advisory) |
| `review` | **Interrupts** until a reviewer approves, edits or rejects | Human |
| `second_review` | Required for denials and rejections; a different reviewer must decide | Human |
| `finalize` | Records the decision and closes the run; nothing is sent | Code |

### 6.3 Persistence and re-runs

- `checkpoints.db` holds LangGraph checkpoints, one thread per run (`LM-2026-00001`, then `LM-2026-00001#2` for re-runs).
- `workflow.db` holds the application-level records: cases, runs, documents, findings, requests, deadlines, reviews, agent runs, assistant exchanges.
- A new upload replaces a document of the same type and re-runs or resumes the case.

## 7. Agents (spec 005)

### 7.1 Design stance

The standard path (plain code) runs first and is authoritative. An agent only proposes. Its proposal is reconciled against the standard result: **confirm**, **add** (when the checks agree it is real), or **discard**. If the agent fails, stops or is off, the case continues on the standard path, with the reason recorded.

### 7.2 The loop (`graph/agents/loop.py`, ~130 lines)

```mermaid
flowchart TD
  A[goal + allowed tools] --> B[model chooses a tool call or an answer]
  B -->|tool call| C{tool on allow-list?}
  C -->|no| D[refusal logged, loop continues]
  C -->|yes| E[run tool, log step]
  E --> F{limits and repeat check}
  F -->|ok| B
  F -->|step/time limit or repeat| X[stop: standard path supplies the result]
  B -->|answer| G{matches the pydantic shape?}
  G -->|yes| H[reconcile with standard path]
  G -->|no, once| B
  G -->|no, twice| Y[fall back: FELL_BACK_INVALID]
```

- **Limits and tool allow-lists** are data: `config/agents.yaml` (steps, seconds, tools per agent).
- **Outcomes** recorded per run: `COMPLETED`, `STOPPED_STEPS`, `STOPPED_TIME`, `STOPPED_REPEAT`, `FELL_BACK_INVALID`, `FELL_BACK_UNAVAILABLE`.
- **Answers are schema-checked** (`extra="forbid"`): enums and ids only, no free-text claims about money or decisions.
- **Replay:** an `AGENT_STOP` marker lets replay reproduce where a run ended.

### 7.3 The four agents

| Agent | Tools | Proposes | Checked by |
|---|---|---|---|
| Document | required_documents, list_documents, check_completeness, check_staleness, check_legibility, find_conflicts, scan_instructions | Findings on the documents | The standard checks confirm, add or discard each claim. It never sees raw document text. |
| Hardship / income | get_application_facts, map_hardship_code, read_hardship_letter, list_income_lines, reconcile_income | Hardship code, income reconciliation, advisory observations (`config/observation_codes.yaml`) | Standard mapping and reconciliation override disagreements |
| Options | get_eligibility_result, evaluate_eligibility, compute_terms, get_rule_version | A recommendation and explanation | Rules engine result; explanations that do not match are replaced |
| Reviewer assistant | get_case_summary, get_term, get_rule_result, get_document_fact, list_findings, get_deadlines, get_review_history | An answer with citations to a reviewer's question | `verify()`: citations resolve, numbers appear in the record, decision words appear in the record |

The assistant is read-only over a snapshot of the record. A request to change something ("approve this", "send it") gets a fixed refusal without asking the model. Unverified answers are replaced by "I could not verify that answer from the record."

### 7.4 What is not used

No embeddings or vector store, no RAG, and the tools are plain Python functions, not MCP servers. Retrieval is by exact lookup over the case record.

## 8. Audit and replay

- `audit.db` is append-only with a hash chain: each entry hashes the previous one, so editing or deleting an entry is detectable (`verify()`, `check()`).
- Entry kinds include node start/end, tool calls, `LLM_CALL`, `AGENT_STEP`, state changes and reviewer actions. Each carries case, run, step, node, inputs, outputs, rule refs and citations.
- `audit/wrap.py` wraps tool and model calls so that logging cannot be forgotten (`call_audited`, `node_scope`, `log_event`).
- **Replay** (`GET /cases/{id}/replay`): re-runs the case against logged model outputs (`ReplayModel`) and compares to the original. Only agents that logged steps are re-enabled.

## 9. API (spec 003 and 004)

Spec and routes are exported to `openapi` and the web client is generated from it, with a drift check in tests.

| Area | Routes |
|---|---|
| Cases | `POST /cases`, `GET /cases/{id}`, `POST /cases/{id}/documents`, `/resume`, `/rerun`, `/actions`, `/decision`, `GET /cases/{id}/log`, `/replay` |
| Borrower | `POST /borrower/cases` (statement plus attached sample documents), `GET /borrower/cases/{ref}`, `POST /borrower/cases/{ref}/documents` (only types the case still needs; 409 if not waiting) |
| Reviewer | Case list, case detail, decision with reviewer name, `POST /cases/{id}/ask` (assistant) |

Errors use stable codes (`WRONG_STATE`, `AGENTS_UNAVAILABLE`, `REVIEWER_REQUIRED`, and so on). A reviewer name is required and reserved system names are refused. There is no real authentication.

## 10. Web app (spec 004 and 005)

- **Borrower portal** (`web/src/borrower`): intake form, status page, request for missing items, "attach sample document" per required type. The borrower path submits with `seed_from_store=False`, so the case is built from what the borrower typed, not pre-filled from the store.
- **Reviewer workbench** (`web/src/reviewer`): case list; case detail with recommendation, rule ids, documents, flags (checker and instruction), statement versus record, deadlines, letters, agent activity, history, decision panel (approve, edit, reject; second reviewer for denials), and the "Ask about this case" assistant panel.
- **Safety in the UI:** server text is rendered as text, never as markup; the assistant panel has a single action (Ask).
- **Stack:** React 19, Vite, typed client generated from OpenAPI, Vitest with MSW for component tests, Playwright for end-to-end.

## 11. Models and configuration

| Setting | Purpose |
|---|---|
| `LOSS_MIT_MODEL` | Agent model (qwen2.5:7b) |
| `LOSS_MIT_CHECKER_MODEL` | Advisory letter checker (llama3.2) |
| `LOSS_MIT_OLLAMA_URL` | Ollama endpoint |
| `LOSS_MIT_AGENTS=off` | Run the whole system on the standard path |
| `LOSS_MIT_WORKFLOW_DIR` | Where workflow, audit and checkpoint files are written |

Editable data files in `config/`: `workflow.yaml` (thresholds, conflict pairs, income fields, reserved names), `agents.yaml`, `required_documents.yaml`, `instruction_patterns.yaml`, `hardship_codes.yaml`, `observation_codes.yaml`, `letters/*.txt`. Several carry `reviewed_by: null`: a person still has to review them.

## 12. Known limits and open items

- **Real upload is not built.** Documents are prepared synthetic ones with pre-extracted fields. There is no file receipt, OCR or PDF extraction.
- **Agent measurement is thin.** `specs/005-autonomous-agents/agent-report.md` is a 4-case smoke run made before the assistant fix; it shows the report runs, not a rate. The options agent fell back in 3 of 8 real runs.
- **Assistant checks are narrow:** sources, numbers and decision words, not prose correctness.
- **Thresholds are assumptions** (90 days stale, OCR 0.70, income tolerance 10%, as-of date) and are marked unverified.
- **Not done:** T061 (clean reinstall and full run), T062 (human decision on four deviations in spec 005), T063 (human review of agent limits and observation codes), strict loader `--strict` refusal, and held-out evaluation.
- **Latency is synchronous:** a submit waits for the agents to finish.
- **Prototype scope:** no real authentication, no sending, SQLite only, single process.

## 13. How to run and test

See `docs/RUNNING.md` for start-up steps. Decision records for each area are in `docs/decisions*.md`; test run notes are in `specs/*/test-run.md`.
