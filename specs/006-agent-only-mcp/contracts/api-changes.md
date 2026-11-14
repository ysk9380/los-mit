# Contract: API and UI changes (spec 006)

Only the differences from specs 003, 004 and 005.

## Status
- New run status `AGENT_STOPPED` in `GET /cases/{id}`, `GET /cases` and the borrower view source. `GET /cases/{id}` adds `stopped: {agent, reason, step, at} | null`.
- Case list: a stopped case is shown as "Agent stopped" with the reason; `waits_on_person` is true (the reviewer can re-run it) and `stage_needed` is null.
- Borrower view: a stopped case reads as still being processed. No agent, model or tool wording, no reason.

## Actions
- `POST /cases/{id}/rerun`: now also accepted when the status is `AGENT_STOPPED`. It resumes at the stopped step; other statuses keep the old rule. Wrong status returns `409 WRONG_STATE`.
- `POST /cases/{id}/decision`, `/actions`, `/resume` while `AGENT_STOPPED`: `409 WRONG_STATE`.
- `POST /cases/{id}/ask` (assistant): unchanged. If the model or the tool server is unavailable: `503 AGENTS_UNAVAILABLE` (as today).
- No new endpoint.

## Start-up
- The API process starts without calling the model. `python -m loss_mit.serve` refuses to start, naming the missing setting, if `LOSS_MIT_MODEL` or `LOSS_MIT_OLLAMA_URL` is unset. It starts the MCP server and waits for it before starting the API.
- `LOSS_MIT_AGENTS=off` is ignored with a start-up message; there is no agents-off mode.

## Reviewer UI
- Agent activity: shows the stop reason for a stopped attempt, and every attempt in order. The phrases "standard checks supplied the result" and "Found by: checks" are gone for new cases. Old cases still render their old shapes.
- Case view for a stopped case: a banner (agent, reason) and a Re-run button; no decision controls.
- The activity table from the earlier change is kept.

## OpenAPI
Regenerate `web/openapi.json` and the client types; the drift test covers it.
