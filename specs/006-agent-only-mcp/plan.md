# Implementation Plan: Agent-Only Processing with MCP Tools

**Branch**: `feature/ysk/agent-only` (spec directory `006-agent-only-mcp`) | **Date**: 2026-11-12 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-agent-only-mcp/spec.md`

## Summary

Make the document, hardship/income and options agents the only path for their steps, and serve their tools from a local MCP server. A result is built from the **evidence ledger** (the full results of the agent's own tool calls), and an answer is accepted only when every claim is supported by it. An agent that cannot finish moves the case to a visible `AGENT_STOPPED` state that pauses the graph (interrupt) and can be re-run from the stopped step. The detector and rules code stays as the implementation behind the tools. The audit wrapper, replay, allow-lists, limits and human gates are kept. Settings come from `.env`; `python -m loss_mit.serve` starts the MCP server and the API. Testing is kept light by giving the shared test fixture a scripted agent model and an in-memory MCP session.

## Technical Context

**Language/Version**: Python 3.14 (existing `.venv`); TypeScript/React 19 for the web app

**Primary Dependencies**: existing (FastAPI, LangGraph, langchain-ollama, pydantic, SQLite via SQLAlchemy, uvicorn, httpx) plus `mcp==1.30.0` (official SDK; research R1). Not yet installed: a dry run resolved cleanly with the current pins.

**Storage**: SQLite files as today (`workflow.db`, `audit.db`, `checkpoints.db`; read-only `case_inputs.db`). The MCP server opens them read-only.

**Testing**: pytest, Vitest. Lite (R10): scripted agent model + in-memory MCP session in the shared fixture; delete tests of the removed path; add a few focused ones.

**Target Platform**: local macOS/Linux developer machine; loopback only.

**Project Type**: web application (Python backend + React frontend) with one added local service (the MCP server).

**Performance Goals**: no new target. A case with agents on already takes tens of seconds; each tool call adds a local HTTP round trip, expected to be small next to model time. Not measured yet.

**Constraints**: the server holds no write handle; models never compute figures; raw document text never reaches the document agent or the assistant; every tool call is logged and replayable; no agents-off mode.

**Scale/Scope**: prototype, 200+ synthetic cases, one process per service.

## Constitution Check

*Constitution v1.2.0 (amended 2026-11-12 for this feature). Gate before research and re-checked after design.*

| Principle | Status | How it is met |
|---|---|---|
| I. Human decides | Pass | No tool writes or decides (contract: server is read-only; test lists tools). Stopped cases show no decision controls. Second reviewer unchanged. |
| II. Rules are data, code does the math | Pass | Figures and outcomes are copied from `evaluate_eligibility` and `compute_terms` results in the ledger. The model supplies no number (R6). |
| III. Documents are data | Pass | `scan_instructions` and `read_hardship_letter` withhold or label text; the document agent and assistant never get raw text; evidence is fetched by the system-only `get_flag_evidence`. |
| IV. Synthetic data, fair treatment | Pass | Unchanged. Held-out cases return `not_found` from the server. |
| V. Auditable | Pass | Tool calls remain `TOOL_CALL` entries through the audit wrapper; replay serves them from the log with the server stopped (R8). |
| VI. Test against the answer key | Pass with a stated gap | No agent-vs-standard comparison remains. A measured agent-only evaluation is out of scope (spec Assumptions). Nothing unrun will be claimed. |
| VII. Keep it simple | Pass, justified | A separate server process is new. The amended text permits a local MCP server because the owner requires MCP tool calls. The agent-first design matches the amended second bullet. |
| Technical constraints (MCP, env file) | Pass | URL and timeout from `.env`; local loopback server. |

**Re-check after design**: unchanged. One cost to record: a new process and 15 transitive packages (R1).

## Complexity Tracking

| Addition | Why needed | Simpler alternative rejected because |
|---|---|---|
| Separate MCP server process | The owner requires MCP tool calls; a separate process makes "replay without the server" and the read-only boundary real | In-process mounting (R2) would blur the boundary and the failure domain |
| Background event-loop thread in the client | The SDK is async; nodes and the agent loop are sync | Rewriting nodes as async touches every node and test (R3) |
| Evidence ledger and claim checks | Keep II and III true without a standard path | Trusting the answer breaks II and III; the owner chose the check |

## Project Structure

### Documentation (this feature)

```text
specs/006-agent-only-mcp/
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── mcp-tools.md     # tool list, allow-lists, binding, errors
│   └── api-changes.md   # status, re-run, start-up, UI
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks (not created here)
```

### Source Code (changes to the existing layout)

```text
src/loss_mit/
├── mcp_server/                    # NEW
│   ├── __init__.py
│   ├── __main__.py                # python -m loss_mit.mcp_server
│   ├── server.py                  # FastMCP app, read-only stores, case binding, tool registration
│   └── tools/                     # thin wrappers over the existing detector, rules and record code
│       ├── documents.py           # 7 document tools + get_flag_evidence
│       ├── hardship.py            # 5 hardship tools
│       ├── options.py             # 3 options tools
│       └── record.py              # 7 assistant tools
├── serve.py                       # CHANGED: start MCP server child, wait, refuse without a model, start API
├── workflow/
│   ├── record.py                  # NEW: record building moved out of service.get() (shared by API and server)
│   ├── store.py                   # CHANGED: run stop fields, agent_run.attempt, new reconciliation shape
│   └── models.py                  # CHANGED: AGENT_STOPPED
├── graph/
│   ├── env.py                     # CHANGED: tools client replaces agents-enabled logic; no `enabled`
│   ├── build.py, routing.py       # CHANGED: agent_stopped node + route back to the stopped step
│   ├── nodes/
│   │   ├── documents.py           # CHANGED: agent-only; findings built from the ledger
│   │   ├── hardship_income.py     # CHANGED: agent-only; assessment built from the ledger
│   │   ├── options.py             # CHANGED: agent-only; draft built from the ledger
│   │   └── agent_stopped.py       # NEW: interrupt node
│   ├── agents/
│   │   ├── mcp_client.py          # NEW: McpToolClient, ReplayTools, ToolsUnavailable
│   │   ├── registry.py            # CHANGED: Toolbox over the client (inline tool closures removed)
│   │   ├── loop.py                # CHANGED: keeps the ledger; stop reasons; one retry on unsupported claims
│   │   ├── claims.py              # NEW (from validators.py): claim checks per agent, required tools
│   │   ├── document_agent.py, hardship_agent.py, options_agent.py   # CHANGED: no closures; goals unchanged
│   │   └── assistant.py           # CHANGED: tools via the client; verify() unchanged
│   ├── tools/                     # KEPT: detector, rules and record functions called by the server tools
│   └── service.py                 # CHANGED: AGENT_STOPPED handling, re-run from the stopped step
├── audit/replay.py                # CHANGED: ReplayTools, no `ran` filtering needed
└── api/                           # CHANGED: status/stopped in schemas, re-run guard, no agents-off

config/agents.yaml                 # CHANGED: no `enabled`; `required_tools` added
config/workflow.yaml               # CHANGED: use_model_instruction_check removed
.env.example                       # CHANGED: LOSS_MIT_MCP_URL, LOSS_MIT_MCP_TIMEOUT_S; LOSS_MIT_AGENTS removed
requirements.txt, pyproject.toml   # CHANGED: mcp==1.30.0

web/src/reviewer/                  # CHANGED: stopped banner + Re-run; activity shows attempts and stop reason; old shapes still render
web/src/borrower/CaseStatus.tsx    # CHANGED: stopped reads as "still being processed"
web/openapi.json, src/api/schema.d.ts   # regenerated

tests/                             # see Testing below
docs/                              # architecture.md, agents-and-prompts.md, conversation-flow.md, RUNNING.md updated
```

**Structure Decision**: keep the existing backend + frontend layout; add one package (`mcp_server`) and one client module. Detector, rules and record code is not rewritten; it moves behind tool wrappers.

## Testing (lite, per the spec)

- **Fixture**: `make_service` attaches a scripted agent model (a policy that calls each agent's required tools, then submits a correct answer) and an in-memory MCP session over the same server code. Existing workflow, API, replay and UI-contract tests then run unchanged.
- **Delete** tests that only prove the removed path: agent-vs-standard reconciliation (confirm/add/discard), "agents off equals before", fallback-to-standard in `test_agents_fallback.py`, agents-off configuration, and the single-call instruction-check and hardship-classification tests.
- **Keep** safety tests: no approve/send path, untrusted text, second reviewer, audit hash chain, replay, held-out isolation, the assistant refusal and verify tests.
- **Add (about eight, small)**: stopped state for each stop reason (parametrised), re-run resumes the stopped step and keeps the earlier attempt, allow-list refusal over MCP, server tool list has no writing tool, `case_id` cannot be overridden, replay with the server stopped, start-up refusal without a model, unsupported claim is rejected then fails after one retry.
- **Web**: update `AgentActivity` and case-view tests; one new test for the stopped banner and Re-run button.
- **Not run unless asked**: Playwright e2e and the long model tests. The final report states what ran.

## Risks and open points

- `mcp==1.30.0` on Python 3.14 is untested (first task confirms it, else pin the nearest working release).
- A 7B model may stop often (repeat, step limit, unsupported claims). Limits and the required-tool rules may need tuning; there is no baseline to compare against any more.
- Old `FELL_BACK_*` outcome names now mean "stopped"; the UI wording is changed accordingly. Old cases keep their old wording.
- `docs/architecture.md`, `docs/agents-and-prompts.md` and `docs/conversation-flow.md` describe the old design and must be updated in the polish phase.
