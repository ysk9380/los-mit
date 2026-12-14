# Data Model: Agent Evaluation with Self-Hosted Langfuse

Nothing here changes the project's own databases. These are the records kept in Langfuse, plus one config file.

## Evaluation dataset (Langfuse dataset)

- **Name**: `loss-mit-dev-<first 8 hex of the answer_key.db hash>-<first 8 hex of the sample list hash>`. A new answer key or a new sample gives a new dataset, so earlier runs keep the expected values and cases they were scored against.
- **Metadata**: answer-key hash, the sample list, number of items, created by `scripts/eval_langfuse.py dataset`.
- **Invariant**: every item is a `DEVELOPMENT` case from `config/evaluation.yaml` `sample_cases`. Built only from `AnswerKeyRepository.development_answers()`; an id in the list that is not a development case stops the load with an error.

### Dataset item (one per sample case, six today)

| Field | Content |
|---|---|
| `id` | `<dataset name>:<case id>`, so loading twice creates no duplicates and two datasets never share an item (changed in implementation; test-run.md) |
| `input` | `{"case_id": ...}` and nothing else. The case data stays in `case_inputs.db`. |
| `expected_output` | `expected_decision`, `expected_option`, `expected_post_workout_piti`, `expected_post_workout_pi`, `terms_tolerance_usd`, `expected_flags` (list), `scenario_code` |
| `metadata` | `investor`, `scenario_code`, `rule_set_version` |

Not uploaded: anything from held-out rows, hidden columns, generator details, and any answer-key field the scorers do not use.

## Evaluation run (Langfuse dataset run)

| Field | Content |
|---|---|
| `run_name` | the label: required, unique within the dataset, `[A-Za-z0-9._-]{1,64}` |
| `metadata` | `label`, `main_model`, `checker_model`, `agents_config_sha256`, `rule_versions`, `answer_key_sha256`, `git_commit`, `cases` (requested). Fixed when the run starts. |

**State**: items are scored one by one. `status` shows a run as `complete` when the items scored equal the cases requested, otherwise `incomplete`; an interrupted run also exits 1. Labels are never reused. (Run metadata cannot be changed after the start, so status is derived; test-run.md.)

## Case score set (Langfuse scores on the item's trace in the run)

| Name | Data type | Present when |
|---|---|---|
| `outcome_match` | BOOLEAN | always (false if the case did not reach a draft) |
| `option_match` | BOOLEAN | an option is expected |
| `figures_match` | BOOLEAN, comment names any mismatched figure | a figure is expected |
| `findings_match` | BOOLEAN | always (an empty expected set must match no mapped flag) |
| `findings_unmapped` | NUMERIC | always (number of expected flags with no map entry) |
| `agent.DOCUMENT.result`, `agent.HARDSHIP_INCOME.result`, `agent.OPTIONS.result` | CATEGORICAL | the agent ran (a stop earlier in the chain means later agents did not run: no score, not a false) |
| `agent.<NAME>.steps`, `agent.<NAME>.seconds` | NUMERIC | the agent ran |
| `case_error` | CATEGORICAL | the case raised an error outside an agent stop (rare); its other scores are then absent |

## Trace (one per case run, a view only)

See [contracts/trace-shape.md](contracts/trace-shape.md). The trace id is derived from `case_id#run_no`. Nesting is: case → workflow step → (agent step →) model call / tool call. The audit log stays authoritative; a trace may be missing (outage) and that is not an error.

## Config: `config/evaluation.yaml`

```yaml
reviewed_by: null      # a person fills these in
reviewed_on: null
sample_cases:          # fixed evaluation sample, development cases only (research R10)
  - LM-2026-00001
  - LM-2026-00012
  - LM-2026-00067
  - LM-2026-00111
  - LM-2026-00142
  - LM-2026-00191
flag_map:              # answer-key flag -> where it shows in the case record (confirmed in T012)
  CONTRADICTORY_DOCUMENTS: {finding_kind: CONFLICT}
  FORECLOSURE_SALE_SCHEDULED: {scope_flag: FORECLOSURE_SALE_SCHEDULED}
  DUAL_TRACKING_SALE_BLOCKED: {deadline_blocking: DUAL_TRACKING_PROTECTION}
  SCRA_PROTECTED: {scope_flag: SCRA_ACTIVE_DUTY}
  DENIAL_REQUIRES_SECOND_REVIEWER: {draft: requires_second_review}
  # unmapped: PRIOR_WORKOUT_ON_FILE, DISPOSITION_REFERRAL (see test-run.md)
```

The targets were confirmed against stored records in T012 (test-run.md). `DISPOSITION_REFERRAL` was removed because it is a different fact from `DISPOSITION_REQUESTED`.
