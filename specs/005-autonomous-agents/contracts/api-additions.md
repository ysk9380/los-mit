# Contract: API additions for agents (spec 005)

Extends specs 003 and 004. Same error body. The borrower endpoints are unchanged and still return exactly the eight allow-listed fields: agent activity never reaches the borrower.

## GET /cases/{id} (extended)

Adds:
```json
{ "agent_runs": [
    { "agent": "DOCUMENT", "model": "qwen2.5:7b", "outcome": "COMPLETED", "seconds": 12.4,
      "steps": [ { "n": 1, "tool": "required_documents", "args": {}, "allowed": true,
                   "result_summary": "7 required document types", "rationale": "start by listing what is required" } ],
      "reconciliation": { "confirmed": ["BANK_STATEMENT_M2"], "added": [], "discarded": [],
                          "overridden": [] } } ],
  "findings": [ { "...": "...", "source": "BOTH" } ] }
```
- `agent_runs` is empty when agents are off. `outcome` is one of `COMPLETED`, `STOPPED_STEPS`, `STOPPED_TIME`, `STOPPED_REPEAT`, `FELL_BACK_UNAVAILABLE`, `FELL_BACK_INVALID`, `DISABLED`.
- `rationale` is the agent's own words, at most 200 characters, shown escaped and labelled unverified.
- Each finding gains `source` (`CHECKS`, `AGENT`, `BOTH`). Advisory observations are findings of kind `AGENT_OBSERVATION` with `requires_ack: false`.
- `draft.detail.explanations` appears when the options agent ran (validated explanations only).

## POST /cases/{id}/ask

Request `{ "reviewer": "Dana Reviewer", "question": "Why was the second option not offered?" }`.
Response `200`:
```json
{ "answerable": true, "answer": "FHA_MOD_PARTIAL_CLAIM failed FHA-ELIG-004 ...", "verified": true,
  "citations": [ { "kind": "RULE", "ref": "FHA-ELIG-004" } ],
  "steps": [ { "n": 1, "tool": "get_rule_result", "args": {"option": "FHA_MOD_PARTIAL_CLAIM"} } ] }
```
Errors: `404 CASE_NOT_FOUND` (identical for unknown and held-out), `422 REVIEWER_REQUIRED` / `REVIEWER_RESERVED` (a typed name is needed, as for decisions), `422 INVALID_REQUEST` (empty question, over 500 characters), `503 AGENTS_UNAVAILABLE` (assistant disabled or the model unreachable; the message says so plainly).
Citation `kind` is `RULE` (a rule ID in the draft's results or a deadline's source rule), `DOCUMENT`, `FINDING` (an id or kind), `DEADLINE` (a name) or `CASE` (ref `status`, `outcome`, `reviews` or `findings`, for facts about the case itself, including that there are none). Added during implementation: the first real-model run showed that "what is the status" and "which findings are open" (none) had nothing to cite.
`verified: false` means the answer failed the checks and the text is the fixed "I could not verify that answer from the record." sentence.
The endpoint changes nothing in the case. It writes an `assistant_exchange` row and audit entries.

## GET /cases (list)
Unchanged.

## Configuration endpoint
None. Agents are switched by `config/agents.yaml` and the `LOSS_MIT_AGENTS` environment variable (`off` disables all agents).

## Replay
`GET /cases/{id}/replay` replays agent steps from the log (no model call). An assistant exchange is not part of a case's replay (it does not change the case) but is in the audit log.

## Guarantees (each has a test)
1. With agents on or off, `draft.recommended_option`, `draft.terms` and eligibility are identical for every development case.
2. No agent text appears in a letter, the borrower view, a finding's `detail`, or the draft's recommendation.
3. A tool outside an agent's list is refused and logged; the refusal appears in `agent_runs`.
4. `POST /cases/{id}/ask` leaves every stored case record unchanged.
5. Held-out cases cannot be asked about (identical 404).
