# Data Model: Agent-Only Processing with MCP Tools (spec 006)

Changes to the workflow store (`workflow.db`). Nothing changes in `case_inputs.db` or `answer_key.db`. As with spec 005, a new state folder is needed for new databases (old ones are not migrated; old cases and logs stay readable in their own folder, FR-019).

## Run (existing table `run`) — changed
| Field | Change |
|---|---|
| `status` | New value `AGENT_STOPPED`. Existing values keep their meaning (`FAILED` is now only for an unexpected program error). |
| `stopped_agent` | New, text, null unless stopped: `DOCUMENT`, `HARDSHIP_INCOME`, `OPTIONS`. |
| `stop_reason` | New, text, null unless stopped: `MODEL_UNAVAILABLE`, `INVALID_ANSWER`, `UNSUPPORTED_CLAIM`, `STEP_LIMIT`, `TIME_LIMIT`, `REPEAT`, `TOOLS_UNAVAILABLE`. |
| `stopped_step` | New, text: the graph step to resume (`documents`, `hardship_income`, `options`). |
| `stopped_at` | New, ISO time. Cleared on resume. |

**State transitions** (new ones in bold):
`RUNNING → AGENT_STOPPED` (an agent cannot finish) → `RUNNING` (re-run) → … → `AWAITING_REVIEW`.
`AGENT_STOPPED` accepts only: re-run; read. Approve, edit, reject, resume-documents are refused (`WRONG_STATE`).

## Agent run (existing table `agent_run`) — changed
| Field | Change |
|---|---|
| `attempt` | New integer, starts at 1, part of the key (case, run_no, agent, attempt). A re-run of a stopped step adds a row; earlier rows are never overwritten. |
| `outcome` | Unchanged values (`COMPLETED`, `STOPPED_STEPS`, `STOPPED_TIME`, `STOPPED_REPEAT`, `FELL_BACK_INVALID`, `FELL_BACK_UNAVAILABLE`) plus `STOPPED_UNSUPPORTED` (answer rejected twice because claims had no support) and `TOOLS_UNAVAILABLE`. `FELL_BACK_*` keep their names for old rows; in new rows they mean "stopped", never "standard path supplied". `DISABLED` is no longer written. |
| `reconciliation` | New shape `{accepted: [Claim], rejected: [Claim]}` where Claim = `{category, item, support?, reason?}`. Old rows keep the old shape (`confirmed/added/discarded/replaced/overridden`); the UI shows both. |
| `steps` | Unchanged. Each step's `result_summary` stays shortened; the full result is in the audit log. |

## Finding (existing table `finding`) — changed meaning only
`source` is now `AGENT` for every new finding (the value `CHECKS`/`BOTH` appears only in old rows). Every finding's `detail`, `document_type` and `page_citation` are copied from a tool result in the evidence ledger, not from the agent's words. Findings of kind `AGENT_OBSERVATION` are unchanged (codes from `config/observation_codes.yaml`).

## Evidence ledger (not stored as its own table)
The ordered list of `{n, tool, args, result}` for one agent attempt, with full results. It exists in memory for validation and is already in the audit log (`TOOL_CALL` entries). It is the basis for findings, the assessment and the draft.

## Tool call (audit log) — unchanged shape
Entries of kind `TOOL_CALL` as today: tool name, inputs (including the bound `case_id`, `run_no`), full result, call key. A refused call is a `REFUSAL` entry. A stop is an `AGENT_STOP` entry with the reason.

## Configuration (files)
| File | Change |
|---|---|
| `.env` / `.env.example` | New: `LOSS_MIT_MCP_URL`, `LOSS_MIT_MCP_TIMEOUT_S`. Removed: `LOSS_MIT_AGENTS`. `LOSS_MIT_MODEL` and `LOSS_MIT_OLLAMA_URL` are required. |
| `config/agents.yaml` | `enabled` removed (always on). Per-agent `tools`, `max_steps`, `time_limit_s` stay. Adds `required_tools` per agent (used by the claim checks, R6). |
| `config/workflow.yaml` | `use_model_instruction_check` removed (the separate instruction-check call goes; the pattern scan stays as the `scan_instructions` tool). |

## Removed
- The standalone standard-path code in the `documents`, `hardship_income` and `options` nodes (the detectors stay as tool implementations).
- The single-call instruction check and the single-call hardship classification (the agents do their job; the letter checker call stays).
- `reconcile_*` as "confirm, add, discard" logic; replaced by claim checks that reject.
