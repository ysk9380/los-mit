# Layered architecture

This is the same system as [architecture.md](architecture.md), cut by layer instead of by spec. It describes what is built after spec 006. It does not describe future work. Where a rule is a convention and not enforced, it says so.

## 1. The layers

```mermaid
flowchart TB
  subgraph L1[1. Presentation - web/]
    BP[Borrower portal]
    RW[Reviewer workbench]
  end
  subgraph L2[2. API - src/loss_mit/api]
    BR[borrower router]
    RR[reviewer and case router]
  end
  subgraph L3[3. Application - graph/service.py, workflow/]
    SVC[Case service]
    ST[Workflow store and case record]
  end
  subgraph L4[4. Orchestration - graph/]
    G[LangGraph state machine and routing]
    N[Nodes: intake, documents, hardship_income, options, letters, checker, review, finalize, agent_stopped]
  end
  subgraph L5[5. Agent - graph/agents]
    LOOP[Agent loop, limits, allow-lists, repeat guard]
    CL[Claims ledger]
    MCC[MCP client]
  end
  subgraph L6[6. Tool - mcp_server/]
    MS[MCP tool server: 22 read-only tools]
  end
  subgraph L7[7. Domain - rules/, graph/tools/, data/]
    RE[Rules engine and calculators]
    DT[Detectors: dates, OCR, conflicts, patterns, income]
    CR[Case repository]
  end
  subgraph L8[8. Data - SQLite files and config]
    DB[(case_inputs, workflow, audit, checkpoints, access_log)]
    CF[config/ and rules/]
  end
  M[(Ollama models)]

  L1 --> L2 --> L3 --> L4 --> L5
  LOOP --> M
  MCC -->|streamable HTTP, loopback| MS --> L7 --> L8
  L4 --> L3
  L3 --> L8
```

The layers are numbered from the user down. A layer calls the one below it. The exceptions are in section 4.

| # | Layer | What it is for | Main code | Calls | Must not |
|---|---|---|---|---|---|
| 1 | Presentation | Screens for the borrower and the reviewer. Shows state; holds no business rule. | `web/src/borrower`, `web/src/reviewer`, generated client in `web/src/api` | The API only | Hold a rule, a threshold or a decision. Show agent words to a borrower. |
| 2 | API | HTTP routes, request and response shapes, errors. Maps a case to a borrower-safe view. | `api/app.py`, `api/borrower.py`, `api/reviewer.py`, `api/schemas.py` | The case service | Open a database or call a model. |
| 3 | Application | Use cases: open a case, read a case, record a review, re-run a stopped case, ask the assistant. Owns the case record. | `graph/service.py`, `workflow/store.py`, `workflow/record.py` | Orchestration, the workflow store | Decide a case. Hold a rule. |
| 4 | Orchestration | The order of work and where it pauses. Builds findings, the assessment and the draft from verified results. | `graph/build.py`, `graph/routing.py`, `graph/state.py`, `graph/nodes/*` | Agents (for three steps), domain code (for the plain-code steps), the audit wrapper | Take a model's word for a fact. Approve, deny, finalize or send without a reviewer decision. |
| 5 | Agent | Judgement and sequencing: which tool to call next, then an answer. Enforces limits and the evidence check. | `graph/agents/loop.py`, `registry.py`, `claims.py`, `answers.py`, `mcp_client.py`, the four agent files | Models, the MCP client | Reach a fact except through a tool. Write anything. Name a case. |
| 6 | Tool | The only way an agent gets a fact. Binds every call to one case and returns JSON. | `mcp_server/server.py`, `mcp_server/tools/*` | Domain code, read-only stores | Write, decide, send, or return untrusted text to a model. |
| 7 | Domain | The real work: date and OCR checks, conflict detection, pattern scan, income reconciliation, eligibility, terms. Plain code. | `rules/*`, `rules/calculators/*`, `graph/tools/*`, `data/*` | Config, stores | Call a model. Know about HTTP, MCP or agents. |
| 8 | Data and config | Persistent state and editable data. | `*.db` files under the state folder, `config/`, `rules/*.json` | None | Be reached by a model directly. |

## 2. What each layer contains

### 1. Presentation

React 19 and Vite. The borrower portal looks up a loan, takes a statement, attaches sample documents (pre-extracted synthetic fields; there is no real upload or OCR), and shows a status. The reviewer workbench lists cases and shows one case: findings, the recommendation, letters, checker report, deadlines, agent activity as tables, the assistant, and the decision panel. A stopped agent shows as a banner with a re-run control. The client in `web/src/api` is generated from the OpenAPI file, so a route change that is not regenerated breaks type checking.

### 2. API

Two routers on one FastAPI app. Borrower routes return a reduced view: agent words never appear in it, and a stopped case reads as "RECEIVED". Reviewer routes return the full case record, agent runs (with each attempt), the stop reason, and accept review decisions and re-run requests. Held-out cases are not served.

### 3. Application

`CaseService` is the one entry point the API uses. It starts runs, resumes them after a review or a re-run, and asks the assistant. `WorkflowStore` holds cases, runs, documents, findings, requests, deadlines, reviews, agent runs (with an `attempt` number) and assistant exchanges. `record.py` builds the case record in one place, and both the API and the tool server use it, so a reviewer and an agent read the same record.

### 4. Orchestration

A LangGraph state machine, checkpointed per run. After every node a plain-code clock step runs. The route is:

```mermaid
flowchart LR
  I[intake] --> D[documents]
  D -->|missing items| A[await_documents] --> D
  D --> H[hardship_income] --> O[options] --> LT[letters] --> CK[checker] --> R[review]
  D -.agent failed.-> S[agent_stopped]
  H -.agent failed.-> S
  O -.agent failed.-> S
  S -->|rerun| D
  S -->|rerun| H
  S -->|rerun| O
  R -->|denial| R2[second_review] --> F[finalize]
  R -->|approval| F
```

The document, hardship and options nodes call an agent and nothing else. If the agent's answer is accepted, the node writes findings, the assessment or the draft **from the agent's own tool results**, not from the model's text. If it is not accepted, the node sets the run status to `AGENT_STOPPED` and the graph interrupts at `agent_stopped`. A reviewer re-run resumes at the stopped step.

The graph pauses at `review`. A denial needs a second, different reviewer.

### 5. Agent

Four agents share one loop (`loop.py`): a system prompt, a goal, the tools the agent is allowed, and a `submit_answer` tool. The loop enforces the step and time limits from `config/agents.yaml`, the allow-list, a repeat detector, and a shape check on the answer. Then `claims.py` checks the answer against the evidence ledger, which is the record of what this agent's own tool calls returned. A claim with no support is rejected once, and the second rejection stops the case. The reviewer assistant uses the same loop, read-only, and has a fixed refusal for requests to change anything. The advisory letter checker is not an agent: it is one model call with no tools.

Stop reasons: `MODEL_UNAVAILABLE`, `INVALID_ANSWER`, `UNSUPPORTED_CLAIM`, `STEP_LIMIT`, `TIME_LIMIT`, `REPEAT`, `TOOLS_UNAVAILABLE`.

### 6. Tool

A separate local process (`python -m loss_mit.mcp_server`, started by `serve.py`). It exposes 22 tools over streamable HTTP on loopback (default `http://127.0.0.1:8765/mcp`), opens the stores read-only, and answers `not_found` for an unknown or held-out case. The MCP client adds `case_id` and `run_no`; a model cannot supply them. Results are JSON objects. Keys that start with an underscore (`_evidence`, `_full`) carry untrusted text and bulky engine output; they stay with the system and are removed before a model sees the result. A test lists the tools and fails if any could write or decide.

### 7. Domain

Plain Python with no knowledge of agents.

- **Rules engine and calculators** (`rules/`): versioned JSON bundles for FHA, Fannie Mae, Freddie Mac and a Reg X framework; an expression evaluator; one calculator per option (reinstatement, repayment plan, forbearance, payment deferral, partial claim, modification). Models never compute a figure.
- **Detectors** (`graph/tools/`): completeness, staleness, legibility, conflicts, the instruction-pattern scan (patterns are in `config/instruction_patterns.yaml`), hardship code mapping, income reconciliation, letter templates, the clock.
- **Case repository** (`data/`): the read-only view of the synthetic cases, a contract, and an access log.

### 8. Data and config

| Store | Holds | Written by |
|---|---|---|
| `case_inputs.db` | Synthetic case data | Loader, once |
| `workflow.db` | Cases, runs, findings, reviews, agent runs | Orchestration and application layers |
| `audit.db` | Hash-chained log of nodes, tool calls, model calls | The audit wrapper |
| `checkpoints.db` | LangGraph checkpoints | LangGraph |
| `access_log.db` | Reads of case data | The repository |
| `answer_key.db` | Expected outcomes | Loader; **tests and scripts only**, not in runtime settings |

Editable data is in `config/` (workflow thresholds, agent limits, tool lists, required documents, instruction patterns, hardship and observation codes, letter templates), `rules/` (rule bundles) and `.env` (model, endpoint, tool-server address, state folder, port).

## 3. Cross-cutting concerns

These cut through the layers instead of sitting in one.

| Concern | Where it lives | How it applies |
|---|---|---|
| Audit and replay | `audit/log.py`, `wrap.py`, `replay.py` | Nodes, tool calls and model calls go through the wrapper into a hash chain. Replay serves model answers from the log (`ReplayModel`) and tool results from the log (`ReplayTools`), so a case replays with the tool server down. Logs from before spec 006 can be read but not replayed. |
| Untrusted text | Layers 5, 6 and 7 | Borrower-written text is data. Detectors scan it by pattern; the tool layer strips it before a model sees it; the one model call that receives quoted data wraps it in `QUOTED_DATA` markers. |
| Access control | Layers 3 and 6 | Held-out cases are hidden from the API and the tools. The tool server has no write handle. There is no real authentication; reviewer names are recorded, not verified. |
| Configuration | `config/`, `.env` | Limits, allow-lists, thresholds and addresses are data. Wording of prompts is in code. |
| Human decision | Layers 3 and 4 | Only the review endpoint records a decision. No agent, tool or checker has a path to approve, deny, finalize or send. |
| Tracing and evaluation (spec 007) | `tracing/`, hooked from `audit/wrap.py` | Off by default. When on, the audit wrapper also tells a tracer about each node, model call and tool call, and the tracer sends one trace per case run to a local Langfuse. A view only: it never changes what is logged, never raises into a case, never flushes on a case's path, masks underscore keys, and is forced off in evaluation mode, so held-out cases never reach it. Scoring against the answer key happens only in `scripts/eval_langfuse.py`. |

## 4. Dependency rules, and where the picture is not strict

The intended rule is that a layer depends only on the layer below it. These are the places that do not follow it:

- **Layer 3 and layer 4 call each other.** The service starts the graph, and the graph's nodes read and write the workflow store. The store is a layer 3 module, so the arrow `L4 --> L3` in the diagram is real.
- **Plain-code steps in layer 4 call layer 7 directly.** The intake, clock, letters and finalize steps use domain code without an agent or a tool call. Only the document, hardship and options steps go through layers 5 and 6.
- **Layer 4 writes what layer 6 only reads.** Findings, the assessment and the draft are written by the nodes. That is the point: a model's answer never becomes a stored fact except through verified tool results.
- **Raw document text reaches the API process.** It travels inside tool results as underscore keys and is stripped before the model sees it. A reviewer's view of the evidence relies on that. This was reported as a deviation in spec 006.
- **Layer boundaries are conventions, not import checks.** No test fails because a layer imports one it should not. The boundaries that are tested are the narrower ones: the tool list cannot write or decide, the allow-list refuses other tools, a model cannot name a case, and the answer key is not in runtime settings.

## 5. Process and deployment view

One machine, three local processes, no remote. A fourth group, the evaluation workbench, is optional.

| Process | Started by | Listens on | Opens |
|---|---|---|---|
| API (FastAPI, with the graph and the agents in process) | `python -m loss_mit.serve` | The port from `.env` | All stores except `answer_key.db` |
| MCP tool server | `serve.py`, as a child | `127.0.0.1:8765` (default) | `workflow.db` and `case_inputs.db`, read-only |
| Ollama | The user | The URL in `LOSS_MIT_OLLAMA_URL` | Models `qwen2.5:7b` and `llama3.2` |
| Langfuse (optional; spec 007) | The developer, `podman compose -f deploy/langfuse/compose.yml` | `127.0.0.1:3000` (UI and API), `127.0.0.1:9090` (MinIO); nothing else is published | Its own Postgres, ClickHouse, Redis and MinIO volumes; telemetry off |

`serve.py` refuses to start without `LOSS_MIT_MODEL` and `LOSS_MIT_OLLAMA_URL`, and names the setting that is missing. If the tool server is down while a case runs, the case stops with `TOOLS_UNAVAILABLE` and can be re-run.

## 6. A request through the layers

A borrower submits a case:

1. **Presentation:** the intake form posts the statement and the attached sample documents.
2. **API:** the borrower router validates the shape and calls the service.
3. **Application:** the service creates the case and run in `workflow.db` and starts the graph.
4. **Orchestration:** `intake`, then `documents`.
5. **Agent:** the document agent loops. Each step is one model call (Ollama) and one tool call.
6. **Tool:** the MCP client sends `check_completeness` with the bound case; the server runs the detector.
7. **Domain:** the detector reads the case from the repository and returns the missing types.
8. **Agent:** the answer is checked against the ledger and accepted.
9. **Orchestration:** the node writes the findings from the ledger. The graph continues through hardship, options, letters and the checker, and pauses at `review`.
10. **Presentation:** the reviewer sees the case, decides, and the review endpoint records it. The borrower sees a status, never agent text.

Every node, tool call and model call in steps 4 to 9 is in `audit.db`.

## 7. What is not covered

- No measured rate for how often a 7B model completes an agent step. One real-model case was checked by hand in spec 006.
- The Playwright end-to-end tests, the model-marked tests, and the 160-case report were not run.
- `config/agents.yaml` and `config/observation_codes.yaml` are not yet reviewed by a person (`reviewed_by` is empty; spec 006 T038).
- No real file upload, OCR, authentication or sending of letters.
