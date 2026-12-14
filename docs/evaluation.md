# Evaluating the agents (spec 007)

The evaluation workbench is a self-hosted Langfuse on this machine. It does two jobs:

- **Scored runs.** It runs a fixed sample of development cases through the real workflow and scores each one against the answer key. Each run has a label, so a prompt, model or limit change can be judged case by case.
- **Traces.** It shows what happened inside a case, one trace per case run.

It is a development aid. It decides nothing, and it is not the audit record: `audit.db` is. Start-up commands are in [RUNNING.md](RUNNING.md#11-evaluation-workbench-spec-007).

## What never goes to Langfuse

- **Held-out cases.** The dataset is built from development answers only. The script refuses to start in evaluation mode, and tracing is forced off in that mode, which is the only mode in which held-out cases can run.
- **Text withheld from models.** Underscore keys (`_evidence`, `_full`) are masked at any depth. The hardship letter appears only inside the hardship agent's spans, because that agent reads it on purpose, labelled untrusted.
- **Anything off the machine.** The address must be a loopback address, Langfuse's telemetry is off, and every published port is bound to `127.0.0.1`.

## The sample

The sample is six development cases, listed in `config/evaluation.yaml` and chosen by coverage, not at random:

| Case | Scenario | Investor | Expected |
|---|---|---|---|
| LM-2026-00001 | Temporary, resolved | FHA | approve, standalone partial claim |
| LM-2026-00012 | Temporary, resolved (SCRA) | Freddie Mac | approve, repayment plan |
| LM-2026-00067 | Permanent | Fannie Mae | deny (second reviewer) |
| LM-2026-00111 | Incomplete package | Fannie Mae | incomplete notice |
| LM-2026-00142 | Contradictory documents | FHA | approve, partial claim |
| LM-2026-00191 | Foreclosure sale scheduled | Fannie Mae | approve, Flex Modification |

A run takes a few minutes with the local model; the first full run took 3.6 minutes. Six cases show where a change helps or hurts on these paths. **They are not a rate.** The rules were set on the development cases, so the scores are consistency figures, not an independent measure. Report a run as "6 development cases".

To add a case, add its id to `sample_cases`. It must be a development case, or `dataset` refuses. A new list gives a new dataset, because the dataset name includes a hash of the list, so older runs stay comparable within their own dataset.

## What each score means

All scores are exact comparisons done by code (`src/loss_mit/evaluation/scorers.py`). No model scores anything.

| Score | Meaning |
|---|---|
| `outcome_match` | The draft's outcome maps to the answer key's decision (`RECOMMENDED→APPROVE_RECOMMENDED`, `NO_RETENTION_OPTION→DENY`, `CANNOT_DECIDE→INCOMPLETE_NOTICE`). It is false when the case stopped before a draft. |
| `option_match` | The recommended option equals the expected one. Present only when an option is expected. |
| `figures_match` | The post-workout P&I (`post_mod_pi`) or payment is within the answer key's tolerance. The comment names the figure. |
| `findings_match` | Every flag in the map is present in the record exactly when the answer key expects it, so a missing flag and an extra flag both count. |
| `findings_unmapped` | The number of expected flags with no confirmed counterpart in the record (today `PRIOR_WORKOUT_ON_FILE` and `DISPOSITION_REFERRAL`). These are never guessed. |
| `agent.<NAME>.result` | `COMPLETED` or the stop reason. Given only for agents that ran. |
| `agent.<NAME>.steps`, `.seconds` | From the stored agent run. |

The flag map (`config/evaluation.yaml`) says where each answer-key flag shows in a stored record: a finding kind, a scope flag on the draft, a deadline that blocks actions, or a field on the draft. A person reviews it (`reviewed_by`).

## Comparing two runs

1. Run with one label, change one thing, then run again with a new label. Labels can't be reused.
2. In the Langfuse UI, open **Datasets**, then the `loss-mit-dev-…` dataset. Select both runs and compare. Each case appears once with both runs' scores.
3. `python scripts/eval_langfuse.py status` lists the runs, how many of their cases were scored, the model and the commit.

## Limits

- Six cases, local 7B models, one machine. Times vary from run to run.
- The two expected flags that aren't mapped aren't scored.
- The comparison view is Langfuse's own. This project adds no report of its own beyond `status`.
