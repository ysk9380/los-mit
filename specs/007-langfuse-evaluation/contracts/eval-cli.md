# Contract: `scripts/eval_langfuse.py`

Run from the repository root with the project venv. Reads the project `.env`. The answer-key path is `LOSS_MIT_BUILT_DIR/answer_key.db`, opened read-only by `AnswerKeyRepository` inside this script only. The runtime still never gets the path.

Refuses to start, with a one-line reason and exit code 2, when:
- `LOSS_MIT_EVALUATION_MODE=on`
- the Langfuse keys are empty
- the Langfuse URL is not a loopback address
- the workbench does not answer an auth check within the timeout

## `dataset`

Creates the dataset (if missing) and loads or updates one item per case in `config/evaluation.yaml` `sample_cases`. It is idempotent: item ids are case ids. It stops with exit 2 if a listed id is not a development case.

Prints `dataset <name>: <n> development cases (answer key <hash8>)` and exits 0.

## `run --label <label> [--cases ID,ID,...]`

- `--label` is required. It must match `[A-Za-z0-9._-]{1,64}` and not already exist in the dataset. Otherwise the script exits 2 with the reason.
- Needs the model: refuses (exit 2) if Ollama is not reachable, as `agent_report.py` does.
- Runs the sample cases (six today) one at a time through the real workflow, in a fresh temporary workflow directory, with tracing on for these cases only. Writes the scores of each case as it finishes. There is no full-run option.
- `--cases` runs only the listed ids, which must all be in the dataset (for a quicker check of one or two cases).
- Prints one line per case as it finishes (case id, outcome match, seconds). At the end it prints totals per score, the total time, and a statement of what was run, for example `ran 6 of 6 sample cases (development); 0 held-out cases`, plus the run's URL in the workbench.
- Exit 0 when every selected case was run, including cases that stopped or errored, which are scored as such. Exit 1 when the run was interrupted; the run is then marked `incomplete`.

## `status`

Lists the dataset's runs: label, status, cases run, started and finished times, and the main headline totals (`outcome_match` rate). Read-only.

## Not provided

- **Comparison**: done in the workbench UI's dataset-run comparison view (quickstart).
- **Held-out scoring**: stays where it is: `AnswerKeyRepository.score_held_out`, called locally. This script has no held-out command.
