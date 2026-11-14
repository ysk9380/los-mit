# Quickstart: validating spec 006

Run these after implementation. Nothing here has been run yet.

## Prerequisites
- `.env` has `LOSS_MIT_MODEL`, `LOSS_MIT_OLLAMA_URL` and `LOSS_MIT_MCP_URL` (see `.env.example`).
- Ollama is running with the agent model pulled.
- `mcp==1.30.0` installed in `.venv` (`uv pip install --python .venv/bin/python -r requirements.txt`).
- `data/built/` has been built (see `docs/RUNNING.md` step 1).

## 1. One command starts everything
`.venv/bin/python -m loss_mit.serve` → the log shows the MCP server ready, then the API. Expected: the API answers on port 8000.
Without a model in `.env`: it refuses to start and names the missing setting.

## 2. Agent-only happy path
Submit the demo case with one document missing (borrower portal or `scripts/demo_case.py`).
Expected: status `NEEDS_MORE` with the right request; after the upload, the case reaches `AWAITING_REVIEW`. In the audit log (`GET /cases/{id}/log`) every finding traces to a `TOOL_CALL`. The activity view shows the steps as tables.

## 3. Failure stops the case
Stop Ollama (or set a wrong model name), submit a case.
Expected: status `AGENT_STOPPED`, reason `MODEL_UNAVAILABLE` shown to the reviewer; no findings or draft from that step; no decision controls; the borrower sees "being processed".
Start Ollama, press Re-run. Expected: the case resumes at the stopped step and reaches review; both attempts are in the history.

## 4. Tool boundary
- `tools/list` on the server shows only the documented tools; none writes or decides.
- An agent asking for a tool outside its list is refused and a `REFUSAL` entry is logged (covered by a test with a scripted model).
- A model that passes a different `case_id` still reads only its own case (test).

## 5. Replay without the server
Stop the MCP server, call `GET /cases/{id}/replay` for a completed case. Expected: `matches: true`, no tool or model call.

## 6. Injection still handled
Run `scripts/inject_demo.py` (or the injection test) with the model on. Expected: a flag with document and page, no tool returns raw text to the document agent, same recommendation as the clean case.

## 7. Light automated checks
`.venv/bin/python -m pytest tests -q` (the model-dependent tests are skipped unless Ollama is reachable) and `cd web && npx vitest run`. Report only what ran. Playwright and the long model tests are optional and run only when asked.
