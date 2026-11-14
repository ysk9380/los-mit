# Research: Agent-Only Processing with MCP Tools (spec 006)

Each item: Decision, Rationale, Alternatives. Nothing here was run except where it says so.

## R1. Which MCP library
**Decision:** use the official `mcp` Python SDK, pinned `mcp==1.30.0` (the latest 1.x; `langchain-mcp-adapters` 0.3.2 requires `mcp<2`). Use its `FastMCP` server and its client `ClientSession`.
**Check done:** `uv pip install --dry-run` into the project venv resolved with the existing pins and no conflicts; it would add 15 small packages (httpx-sse, sse-starlette, jsonschema, pydantic-settings, python-dotenv, cryptography and others). It was **not installed and not run**, so Python 3.14 behaviour is unverified until task T001.
**Rationale:** the agent loop already owns tool selection, limits, refusals and audit. It only needs "list tools" and "call tool". The SDK gives exactly that.
**Alternatives:** `langchain-mcp-adapters` converts MCP tools to LangChain tools and would hide the calls from our audit wrapper and allow-list, for an extra dependency. Writing our own JSON-RPC client is more code than the SDK and is not what the owner asked for. MCP 2.x exists but `langchain-core` pairing and our need for stability favour 1.30.

## R2. Transport and where the server runs
**Decision:** streamable HTTP on loopback, `http://127.0.0.1:8765/mcp` by default, address in `LOSS_MIT_MCP_URL`. The server is a separate local process (`python -m loss_mit.mcp_server`). `python -m loss_mit.serve` starts it as a child and waits for it to answer before starting the API, so there is still one command.
**Rationale:** the constitution amendment says the address comes from the environment file, which fits a URL and does not fit stdio (a command line). Loopback keeps it local (spec FR-009). A separate process makes "replay with the server not running" a real, testable property.
**Alternatives:** stdio child per API process (no address to configure, but each worker would spawn its own and the amendment's wording would not fit); mounting the MCP app inside the FastAPI process (one process, but "tool server" and "API" would share a failure and a thread pool, and the boundary would be soft).

## R3. Bridging a sync agent loop to an async SDK
**Decision:** a small `McpToolClient` that owns one background event-loop thread and one long-lived session, and exposes sync `list_tools(names)` and `call(name, args)` using `run_coroutine_threadsafe`. Lazy connect with a short timeout; a failed connect raises `ToolsUnavailable`.
**Rationale:** LangGraph nodes and the agent loop are synchronous and run in FastAPI worker threads. Making them async would touch every node and test.
**Alternatives:** `asyncio.run` per call (a new connection per call; slow and noisy); rewriting the loop as async (large change, no benefit).

## R4. Which case a tool call is about (isolation)
**Decision:** the client binds `case_id` and `run_no` into every call and removes those two parameters from the tool schemas the model sees. The model cannot name another case. The server checks that the case exists and is visible (held-out cases answer "not found", same as the API).
**Rationale:** the old closures gave this for free. This keeps it, and keeps one tool server serving many cases.
**Alternatives:** model passes `case_id` (a model could ask for another case); one server per case (heavy).

## R5. Where facts and data come from on the server side
**Decision:** the server reads the same SQLite files through read-only connections (`workflow.db` for the run's snapshot, documents, summary, assessment; `case_inputs.db` through the existing repository). It writes nothing. All writes (findings, assessment, draft, agent run, stopped state) happen in the API process, in the nodes, after an answer has been validated.
**Rationale:** "no tool can approve, send or change anything" (FR-016) becomes structural, not a convention: the server has no write handle. SQLite allows several readers with one writer.
**Alternatives:** server holds the data in memory (stale and heavy); server writes results (a tool that writes is a tool that can be misused).
**Consequence:** `service.get()`'s record building moves to a shared function (`workflow/record.py`) so the assistant tools read the same record as the API.

## R6. How an agent-only result becomes a stored result without trusting prose
**Decision:** an **evidence ledger**. The agent loop keeps the full result of every tool call (the log has them too). When the agent submits its answer, a validator checks each claim against the ledger and rejects unsupported ones. The node then builds findings, the assessment and the draft **from the ledger's tool results**, never from the model's words. The model's contribution is which tools to call, in what order, the classification choices and the option explanations.
Required evidence (an answer is unsupported if a needed tool was never called):
- Document agent: `check_completeness`, `check_staleness`, `check_legibility`, `find_conflicts`, `scan_instructions` each called at least once. A claim "X is missing/stale/illegible/in conflict/instruction-like" needs X in that tool's result. "Nothing found" is supported only if the tool ran and returned nothing.
- Hardship agent: `map_hardship_code` and `reconcile_income` called. The income figure and basis come from `reconcile_income`; the answer's `evaluation_income_source` must equal its basis. The class and status must equal `map_hardship_code`'s, or, when that returns none, the letter was read through `read_hardship_letter` and the class is stored with basis MODEL (as the old single call did). Observations must be codes from `config/observation_codes.yaml`.
- Options agent: `evaluate_eligibility` called; `compute_terms` called for the recommended option when one is recommended. Outcome, recommended option, rule ids and figures come from those results. Each explanation must name an option from the result with the matching outcome and only rule ids and numbers the tools returned.
**Rationale:** it reuses the existing reconcile and check logic (`validators.py`), changed from "discard and fall back" to "reject and retry once, else fail". It keeps constitution II and III true.
**Alternatives:** trust the answer (rejected by the owner's choice of check; breaks II); re-run the standard path to compare (is the removed path).

## R7. Failed state and re-run
**Decision:** a node whose agent cannot finish writes `stopped = {agent, reason, step}` into the graph state and the run record, writes nothing else for that step, and routes to a new `agent_stopped` node that **interrupts** (the same mechanism as `await_documents`). The run status is a new `AGENT_STOPPED`. The existing re-run action, now also accepted in that status, resumes the graph, which routes back to the step that stopped. Earlier steps' stored results are kept. The failed agent run stays in the history; a new row with the next `attempt` number records the retry.
**Rationale:** it matches the spec (restart the stopped step only, keep history), reuses the interrupt/resume pattern and the audit wrapper, and a case never reaches review with a hole in it. Decision controls are already refused unless the status is awaiting review.
**Alternatives:** raise an exception and use the existing `FAILED` status (loses the reason and the resume point); start a whole new run (re-does earlier steps and loses the "kept" property).

## R8. Replay without the MCP server or the model
**Decision:** tool calls stay wrapped by the existing audit wrapper, so a replay serves them from the log. Replay builds its `Env` with a `ReplayTools` object whose `call` raises if ever reached and whose `specs` returns the allow-listed names with empty schemas (the replay model does not read them; log entries are matched by call key, not by input). A replay therefore needs no server.
**Rationale:** it keeps the audit property (constitution V) and is simple to test: stop the server, replay.
**Alternatives:** record the server's tool schemas in the log (more data, no benefit).

## R9. Startup without agents
**Decision:** `serve` refuses to start, with a clear message, if `LOSS_MIT_MODEL` or `LOSS_MIT_OLLAMA_URL` is not set. `LOSS_MIT_AGENTS=off` is removed. A model that is set but unreachable is not a startup error: the case stops with "model unavailable" (spec Story 2). The API's own start-up does not call the model.
**Rationale:** FR-007 says agents-off is not a mode; a configured-but-down model is exactly the stopped-state case.
**Alternatives:** probe the model at start-up and refuse (a model that starts later would need an API restart).

## R10. Keeping testing lite
**Decision:**
1. The shared test fixture `make_service` attaches by default a **scripted agent model** that calls the right tools in the right order (extending the existing `FakeAgentModel` "perfect" policy) and an **in-memory MCP session** (the SDK has an in-process client/server pairing). Existing workflow, API and UI tests then keep running with almost no edit.
2. Delete tests that only compare agent output to the removed standard path (agent-vs-standard reconciliation, "agents off equals before", fallback-to-standard). Rewrite `test_agents_fallback.py` into the stopped-state checks.
3. Add a few: stopped state and re-run; allow-list refusal over MCP; `tools/list` has no writing tool; `case_id` cannot be overridden by the model; replay with the server stopped; start-up refusal without a model.
4. Do not re-run the long model tests or the e2e suite unless asked; report what was and was not run.
**Rationale:** the user asked for lite testing, and the fixture trick avoids rewriting hundreds of tests.

## R11. Constitution
The amendment to VII (v1.2.0) already permits the MCP server and the agent-first design. Principles I to VI are met by FR-002, FR-011, FR-013, FR-014 and FR-016, as listed in the plan's Constitution Check.

## Unresolved (none blocking)
- Python 3.14 install and an in-memory MCP session with the pinned SDK are untested (T001 and the first MCP test settle this).
- Latency: every tool call now crosses a local HTTP hop. Expected to be small next to model time; not measured.
