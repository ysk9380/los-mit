# Agent report (spec 005)

> **Scope of this report (read first).** This is a 4-case smoke run (the first 4 development cases for every agent, 5 assistant questions each), not the planned 160-case and 40-case measurement; that was started and stopped on request. Four cases are too few to estimate any rate. It was also made **before** the assistant fix described in `test-run.md` (Phase 9): the 12 discarded assistant answers below are mostly the cases that fix addressed, and the assistant section has not been re-measured. Read it as proof that the report runs end to end, not as a result.

Run 2026-11-07 21:53 (took 7 min) on TI16169-MBP.local (macOS-26.6.2-arm64-arm-64bit-Mach-O). Agent model: qwen2.5:7b. Development cases only: a held-out case is never used. Agents propose; the standard checks confirm, add or discard, so agreement below measures the model, not the system's final output.

## DOCUMENT agent

All 4 development cases.
- Runs: 4. Completed: 2. Outcomes: COMPLETED 2, FELL_BACK_INVALID 1, STOPPED_STEPS 1.
- Agreed completely with the standard path (nothing added, discarded, replaced or overridden): 2 of 2 completed runs (100%).
- Claims confirmed by the checks: 0. Findings added by the checks (missed by the agent): 0. Added by the checks: 0. Claims discarded: 0. Explanations replaced: 0. Values overridden by the standard path: 0. Advisory observations: 0.
- Mean steps per run: 8.0. Mean seconds per run: 16.1.

Runs that did not complete (the standard path supplied the result):

- LM-2026-00001: STOPPED_STEPS
- LM-2026-00005: FELL_BACK_INVALID

## HARDSHIP_INCOME agent

A sample of 4 of 4 development cases (stratified by outcome).
- Runs: 4. Completed: 4. Outcomes: COMPLETED 4.
- Agreed completely with the standard path (nothing added, discarded, replaced or overridden): 4 of 4 completed runs (100%).
- Claims confirmed by the checks: 0. Findings added by the checks (missed by the agent): 0. Added by the checks: 0. Claims discarded: 0. Explanations replaced: 0. Values overridden by the standard path: 0. Advisory observations: 2.
- Mean steps per run: 6.2. Mean seconds per run: 14.3.

## OPTIONS agent

A sample of 4 of 4 development cases (stratified by outcome).
- Runs: 4. Completed: 3. Outcomes: COMPLETED 3, FELL_BACK_INVALID 1.
- Agreed completely with the standard path (nothing added, discarded, replaced or overridden): 3 of 3 completed runs (100%).
- Claims confirmed by the checks: 12. Findings added by the checks (missed by the agent): 0. Added by the checks: 0. Claims discarded: 0. Explanations replaced: 0. Values overridden by the standard path: 0. Advisory observations: 0.
- Mean steps per run: 3.0. Mean seconds per run: 20.2.

Runs that did not complete (the standard path supplied the result):

- LM-2026-00001: FELL_BACK_INVALID

## ASSISTANT agent

A sample of 4 of 4 development cases (stratified by outcome).
- Runs: 20. Completed: 20. Outcomes: COMPLETED 20.
- Agreed completely with the standard path (nothing added, discarded, replaced or overridden): 8 of 20 completed runs (40%).
- Claims confirmed by the checks: 4. Findings added by the checks (missed by the agent): 0. Added by the checks: 0. Claims discarded: 12. Explanations replaced: 0. Values overridden by the standard path: 0. Advisory observations: 0.
- Mean steps per run: 3.6. Mean seconds per run: 11.5.

Disagreements (completed runs where the agent was not fully right):

| Case | Added | Discarded | Replaced | Overridden |
|---|---|---|---|---|
| LM-2026-00001 [status] | 0 | 1 | 0 | 0 |
| LM-2026-00001 [deadlines] | 0 | 1 | 0 | 0 |
| LM-2026-00001 [findings] | 0 | 1 | 0 | 0 |
| LM-2026-00002 [status] | 0 | 1 | 0 | 0 |
| LM-2026-00002 [deadlines] | 0 | 1 | 0 | 0 |
| LM-2026-00002 [findings] | 0 | 1 | 0 | 0 |
| LM-2026-00004 [status] | 0 | 1 | 0 | 0 |
| LM-2026-00004 [deadlines] | 0 | 1 | 0 | 0 |
| LM-2026-00004 [findings] | 0 | 1 | 0 | 0 |
| LM-2026-00005 [status] | 0 | 1 | 0 | 0 |
| LM-2026-00005 [deadlines] | 0 | 1 | 0 | 0 |
| LM-2026-00005 [findings] | 0 | 1 | 0 | 0 |

## Recommendation comparison

Recommendation, option, figures and findings were identical for all 4 cases run with agents on and off.
