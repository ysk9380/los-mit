# Data Model: Autonomous Agents (spec 005)

New tables are in `workflow.db`. Existing workflow databases from earlier runs must be deleted (development state).

## agent_run
One execution of one agent on one case run.

| Field | Notes |
|---|---|
| id (PK) | |
| case_id, run_no | the case run it belongs to |
| agent | `DOCUMENT`, `HARDSHIP_INCOME`, `OPTIONS` |
| model | the model name actually used |
| outcome | `COMPLETED`, `STOPPED_STEPS`, `STOPPED_TIME`, `STOPPED_REPEAT`, `FELL_BACK_UNAVAILABLE`, `FELL_BACK_INVALID`, `DISABLED` |
| steps_json | list of steps: `n`, `tool`, `args`, `allowed` (bool), `result_summary`, `rationale` (the agent's own words, max 200 characters, escaped when shown) |
| answer_json | the agent's validated answer (enums and ids only), or null |
| reconciliation_json | confirmed, added, discarded lists, and any value the standard path overrode |
| seconds | elapsed time |
| started_at, ended_at | |

A run that fell back still has a row, so the activity view can say why the standard path produced the result.

## finding.source (new column)
`CHECKS`, `AGENT` or `BOTH`, default `CHECKS` (every existing finding came from the detectors). `AGENT` rows exist only as discarded or advisory entries in `agent_run.reconciliation_json`, not in `finding`, except for advisory observations (below).

## Advisory observations
Stored as `finding` rows with `kind = AGENT_OBSERVATION`, `source = AGENT`, `requires_ack = false`, `detail` = a fixed sentence per code from `config/observation_codes.yaml` (never the agent's own prose). They are shown labelled "agent observation, unconfirmed" and never affect a recommendation, a figure, or the review gate.

## assistant_exchange
| Field | Notes |
|---|---|
| id (PK), case_id, run_no | |
| reviewer | the typed name (unauthenticated) |
| question | the reviewer's text |
| answerable | bool |
| answer | the validated answer text, or the fixed "could not verify" or "not in the record" sentence |
| citations_json | `[{kind, ref}]`, each checked against the record |
| steps_json | tools used |
| verified | bool: did the answer pass the validators |
| asked_at | |

## Audit log
Two new entry kinds: `AGENT_STEP` (one per decision and tool call, carrying the agent name and step number) and `AGENT_STOP` (a stop for time, so a replay stops at the same step). Model and tool calls inside an agent use the existing `LLM_CALL` and `TOOL_CALL` kinds with the existing call keys.

## Configuration
`config/agents.yaml`:
```
agents:
  document:        {enabled: true, model_role: main, max_steps: 10, time_limit_s: 60, tools: [...]}
  hardship_income: {enabled: true, model_role: main, max_steps: 8,  time_limit_s: 60, tools: [...]}
  options:         {enabled: true, model_role: main, max_steps: 6,  time_limit_s: 60, tools: [...]}
  assistant:       {enabled: true, model_role: main, max_steps: 6,  time_limit_s: 45, tools: [...]}
```
A global switch (`LOSS_MIT_AGENTS=off` or `enabled: false`) turns every agent off and the workflow behaves exactly as before. Values are starting points, set from the spike and to be confirmed by the measured report.

## State transitions
None added. An agent step happens inside an existing node and ends before the node returns, so run statuses (RUNNING, AWAITING_DOCUMENTS, AWAITING_REVIEW, and the rest) are unchanged.

## Validation rules
- An agent answer must match its schema exactly (enum values, ids that exist in the case, no extra keys). One retry, then fall back.
- A tool name must be in the agent's allow-list; otherwise refused and logged.
- A repeated identical tool call twice in a row stops the loop.
- An options explanation may cite only rule IDs and numbers present in the engine result.
- An assistant answer's citations must resolve in the case record and its numbers must appear in it.
- Free text from an agent is stored only in `steps_json.rationale` (max 200 characters) and `assistant_exchange.answer`, and is never copied into a letter, the draft, the borrower view or a finding's `detail`.
