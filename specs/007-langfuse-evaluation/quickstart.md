# Quickstart: Evaluation Workbench (validation guide)

Each step has the result to check. Steps 1 and 2 are one-time set-up on this machine.

## 1. Podman memory (done)

The owner set the machine to 4 CPUs and 8 GiB (verified 2026-12-12).

Check: `podman machine list` shows 8 GiB and "Currently running". If it is stopped, run `podman machine start`.

## 2. Start Langfuse

```
cp deploy/langfuse/.env.example deploy/langfuse/.env     # fill in the secrets as the file says
podman compose -f deploy/langfuse/compose.yml --env-file deploy/langfuse/.env up -d
```

Check:
- http://127.0.0.1:3000 shows the login page, and the `LANGFUSE_INIT_USER_*` login works.
- `podman ps` lists web, worker, postgres, clickhouse, redis and minio, with no AI gateway.
- `lsof -iTCP -sTCP:LISTEN -nP | grep -E ':(3000|9090)'` shows only `127.0.0.1` bindings.

Stop it with `podman compose -f deploy/langfuse/compose.yml down`. Add `-v` to also delete its data.

## 3. Tracing off by default

With the project `.env` unchanged, run one case through the UI or the tests.

Check: nothing appears in Langfuse.

## 4. Switch tracing on and trace one case

In `.env`, set `LOSS_MIT_TRACING=on` and the two `LOSS_MIT_LANGFUSE_*_KEY` values. Then `python -m loss_mit.serve`, and submit one development case from the borrower portal.

Check:
- One trace named `case`, with workflow steps, agent steps, model calls and MCP tool calls nested as in [contracts/trace-shape.md](contracts/trace-shape.md).
- Searching the trace for a known injection sentence finds nothing.

## 5. Workbench outage does not affect a case

Stop Langfuse (`podman compose ... stop langfuse-web`) and submit another case.

Check:
- The case reaches review as before.
- The API log has one warning that the trace was not delivered.
- The case took no noticeably longer.

## 6. Load the dataset and score a run

```
python scripts/eval_langfuse.py dataset
python scripts/eval_langfuse.py run --label qwen2.5-7b-baseline
```

Check:
- The dataset `loss-mit-dev-<hash>-<hash>` has 6 items, the cases listed in `config/evaluation.yaml`.
- The run shows 6 items, each with `outcome_match`, `findings_match`, the agent results, steps and seconds, plus `option_match` and `figures_match` where expected.
- The script prints `ran 6 of 6 sample cases (development); 0 held-out cases` and the total time, which is under 10 minutes (SC-007).

## 7. Compare two runs

Make a second run with a different label (for example after changing a prompt), then open the dataset in the UI, select both runs, and compare.

Check: each case appears once with both runs' scores, and changed cases are visible.

## 8. Held-out cases never reach Langfuse

Check:
- `python scripts/eval_langfuse.py run --label x` with `LOSS_MIT_EVALUATION_MODE=on` refuses to start.
- Listing every trace and dataset item in the UI shows no held-out case id. The automated test for this is in `tests/integration/test_tracing.py`.

A run takes a few minutes with the real model. Report only the runs actually made, as "6 development cases": a sample, not a rate.
