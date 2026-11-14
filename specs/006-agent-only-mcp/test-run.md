# Test run log (spec 006)

Only what was actually run is recorded here.

## T001: MCP SDK smoke (2026-11-12)
`.venv/bin/python scripts/mcp_smoke.py` with Python 3.14.7 and `mcp` 1.30.0 (installed with `uv pip install -r requirements.txt`):
- in-memory client/server session: tools listed `['add']`, call result `5`: pass
- streamable HTTP on loopback: call result `9`: pass
- Noise at shutdown: an `anyio.ClosedResourceError` traceback from the SDK's SSE writer when the server stops. It did not affect the results.

## Starting baseline (before any code change in this feature)
`.venv/bin/python -m pytest tests -q -m "not model"`: **841 passed, 9 deselected, 13 warnings in 372.60 s**.
Web tests were not re-run for the baseline.

## Final lite run (2026-11-13)
- `.venv/bin/python -m pytest tests -q -m "not model"`: **844 passed, 8 deselected (need Ollama), 0 failed** in 223.86 s. Run after the last code change.
- `cd web && npx tsc --noEmit`: clean. `npx vitest run`: **14 files, 103 tests passed** (98 before; 5 new for the stopped banner and the new-style activity).
- Not run: Playwright e2e (its config now needs Ollama and the tool server; changed but never executed), the 8 `model`-marked tests, the 160-case real-model report (`scripts/agent_report.py`).

## Real-model check by hand (qwen2.5:7b, llama3.2, `python -m loss_mit.serve`, fresh state folder)
- First attempt: LM-2026-00001 stopped at the document step with INVALID_ANSWER. The model had written `case_id` into its answer, which the strict answer shape rejected twice. Fixed: bound keys are dropped from an answer (unit test added).
- After the fix: LM-2026-00001 reached AWAITING_REVIEW in about 35 s, recommending FHA_STANDALONE_PARTIAL_CLAIM; all three agents COMPLETED (6, 5 and 3 steps). One case only: not a rate.
- Tool server killed, LM-2026-00004 submitted: AGENT_STOPPED with TOOLS_UNAVAILABLE after about 12 s. Tool server restarted by hand, `POST /cases/LM-2026-00004/rerun`: reached AWAITING_REVIEW in about 35 s; both attempts in the history.
- First start-up failed: the tool server opened a database file the API had not created yet. Fixed: `serve` creates it first.
- Replay with the tool server stopped failed ("no logged TOOL_CALL ... checker") when the original run used the checker model. Fixed: replay now replays the checker's model call; a test reproduces the failure without the fix. After the fix, replay returned `matches: true` with the tool server down.

## T020: tests removed or changed
Deleted (they only proved the removed standard path or the removed single-call checks): `tests/unit/test_document_agent.py`, `test_hardship_agent.py`, `test_options_agent.py`, `test_model_instruction_check.py`, `tests/integration/test_hardship_model.py`, `test_recommendation_identical.py`.
Rewritten for the new behaviour: `test_agents_fallback.py` (stopped state), `test_document_agent_flow.py`, `test_options_agent_flow.py`, `test_hardship_agent_flow.py`, `test_agent_injection.py`, `test_agents_safety_gate.py`, `test_agent_activity_api.py`, `test_ask_api.py`, `test_agent_replay_case.py`, `test_node_hardship_income.py`, `test_assistant.py`, `test_agent_loop.py`, `test_agent_registry.py`, `test_agent_replay.py`, `test_agent_report.py`, `test_document_agent_context.py` (moved to integration).
Added: `test_claims.py`, `test_mcp_tools.py`, `test_mcp_no_write_tools.py`, `test_serve_refusal.py`, `test_record.py`, `test_mcp_boundary.py`, `test_rerun_from_stop.py`, `test_agent_only_flow.py`, and cases in `test_case_list.py`, `test_replay.py`.
Safety tests kept and passing: second reviewer, no route to FINAL, untrusted text, audit hash chain, held-out isolation.
